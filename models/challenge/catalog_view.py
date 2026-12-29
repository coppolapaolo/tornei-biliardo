"""Il catalogo che si filtra, in sola lettura. «Oggi» sta in `oggi.py`.

Stessa forma di ``models/exam/overview.py``: la route chiede, qui si interroga e
si compone, il template stampa. Niente query nel markup e niente conti nel
template — la card di prima chiamava ``get_statistics()`` a ogni giro, cioè
caricava **tutte** le prove di ogni esercizio per stampare due numeri.

Quante query, qualunque sia la lunghezza del catalogo: gli esercizi (con
categorie e varianti in ``selectin``), i preferiti, le prove di chi guarda (due,
catalogo e gara, da ``TrainingHistoryService``), e le tre di ``popularity_for``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

from models.grafici.forma import Forma, forma
from models.grafici.ventaglio import Ventaglio, ventaglio

from ..base import db
from ..status_enum import _StrEnum
from .models import Challenge, ChallengeAttempt, ChallengeFavorite
from .in_elenco import esercizi_in_elenco
from .popularity import ChallengePopularity, popularity_for
from .training_service import TrainingHistoryService
from .vocabulary import MAX_LEVEL, MIN_LEVEL, Abilita, Gesto

# Sotto questa soglia «voto alto» non vuol dire niente.
RATING_FLOORS = (4, 3)
RECENT = 3
#: Quante delle ultime prove disegna una card.
ULTIME = 5

#: Sopra questa quota, su abbastanza prove, un esercizio è saputo.
SAPUTO = 90
SAPUTO_PROVE = 3
#: Da questa quota in su un livello è superato: si può provare quello dopo.
SI_SALE = 70


class CatalogSort(_StrEnum):
    MOST_TRIED = "provati"
    TOP_RATED = "voto"
    NEWEST = "nuovi"

    @classmethod
    def parse(cls, value: object) -> "CatalogSort":
        try:
            return cls(str(value or "").strip().lower())
        except ValueError:
            return cls.MOST_TRIED


class CatalogScope(_StrEnum):
    ALL = "tutti"
    FOR_ME = "per-me"
    UNTRIED = "mai-provati"
    MINE = "miei"
    FAVORITES = "preferiti"

    @classmethod
    def parse(cls, value: object) -> "CatalogScope":
        try:
            return cls(str(value or "").strip().lower())
        except ValueError:
            return cls.ALL


@dataclass(frozen=True)
class CatalogFilter:
    """I filtri del catalogo, già ripuliti. Un valore ignoto vale «nessun filtro»."""

    abilita: Optional[Abilita] = None
    gesto: Optional[Gesto] = None
    level: Optional[int] = None
    min_rating: Optional[int] = None
    sort: CatalogSort = CatalogSort.MOST_TRIED
    scope: CatalogScope = CatalogScope.ALL

    @classmethod
    def from_args(cls, args: Any) -> "CatalogFilter":
        def _int(key: str, allowed: Iterable[int]) -> Optional[int]:
            try:
                valore = int(args.get(key) or "")
            except (TypeError, ValueError):
                return None
            return valore if valore in allowed else None

        return cls(
            abilita=Abilita.normalize(args.get("abilita")),
            gesto=Gesto.normalize(args.get("gesto")),
            level=_int("livello", range(MIN_LEVEL, MAX_LEVEL + 1)),
            min_rating=_int("voto", RATING_FLOORS),
            sort=CatalogSort.parse(args.get("ordine")),
            scope=CatalogScope.parse(args.get("vista")),
        )

    def to_args(self, **changes: Any) -> Dict[str, Any]:
        """La query string di questo filtro, con qualche voce cambiata.

        ``None`` toglie la voce: è così che una pillola accesa, ritoccata, si
        spegne. I default non si scrivono, per non sporcare gli indirizzi.
        """
        valori: Dict[str, Any] = {
            "abilita": self.abilita.value if self.abilita else None,
            "gesto": self.gesto.value if self.gesto else None,
            "livello": self.level,
            "voto": self.min_rating,
            "ordine": None if self.sort == CatalogSort.MOST_TRIED else self.sort.value,
            "vista": None if self.scope == CatalogScope.ALL else self.scope.value,
        }
        valori.update(changes)
        return {k: v for k, v in valori.items() if v not in (None, "")}

    @property
    def is_filtering(self) -> bool:
        return any(
            v is not None
            for v in (self.abilita, self.gesto, self.level, self.min_rating)
        )

    @property
    def has_details(self) -> bool:
        """Se è acceso qualcosa che sta dietro il pulsante «Filtri»."""
        return (
            any(v is not None for v in (self.gesto, self.level, self.min_rating))
            or self.sort != CatalogSort.MOST_TRIED
            or self.scope in (CatalogScope.UNTRIED, CatalogScope.MINE)
        )


@dataclass(frozen=True)
class PlayerLine:
    """Com'è andato chi guarda su un esercizio: la riga in fondo alla card."""

    attempts: int = 0
    best: Optional[int] = None
    passed_count: int = 0
    #: La media dei punti, com'è scritta sulle card: «Media 5,9 su 10».
    average: Optional[float] = None
    average_pct: Optional[int] = None
    recent_pct: Optional[int] = None
    last_attempted_at: Any = None
    #: Le ultime prove in piccolo, quando si sa rispetto a che cosa misurarle.
    forma: Optional[Forma] = None

    @property
    def tried(self) -> bool:
        return self.attempts > 0

    @property
    def quota(self) -> Optional[int]:
        """Quanto ottiene di ciò che si può, anche su «riuscito o no»."""
        if self.recent_pct is not None or self.average_pct is not None:
            return self.recent_pct if self.recent_pct is not None else self.average_pct
        if self.best is not None or not self.attempts:
            return None
        return round(self.passed_count / self.attempts * 100)


@dataclass(frozen=True)
class ExerciseCard:
    challenge: Challenge
    popularity: ChallengePopularity
    mine: PlayerLine
    is_favorite: bool = False

    @property
    def saputo(self) -> bool:
        """Se su questo esercizio non c'è più niente da prendere."""
        if self.mine.attempts < SAPUTO_PROVE:
            return False
        if self.mine.quota is not None and self.mine.quota >= SAPUTO:
            return True
        massimo = self.challenge.max_score
        return bool(
            massimo and self.mine.best is not None and self.mine.best >= massimo
        )


@dataclass(frozen=True)
class CatalogView:
    cards: Sequence[ExerciseCard]
    filter: CatalogFilter
    total: int
    #: Le abilità che nel catalogo ci sono davvero: le altre non si propongono.
    abilita_in_use: List[Abilita]
    #: Il livello di chi guarda, su cui si regge «Per me».
    livello: int
    counts: Dict[str, int] = field(default_factory=dict)


# ────────────────────────────────────────────────────────────────────────
# Comporre
# ────────────────────────────────────────────────────────────────────────
def _pct(valori: List[int], massimo: Optional[int]) -> Optional[int]:
    if not valori or not massimo:
        return None
    return round(sum(valori) / (len(valori) * massimo) * 100)


def _forma(valori: List[int], massimo: Optional[int]) -> Optional[Forma]:
    """Le ultime prove, che arrivano dalla più recente. Senza massimo, niente."""
    if not valori or not massimo:
        return None
    # Su «riuscito o no» non c'è un record: ci si riesce o no.
    record = massimo > 1 and 0 < valori[0] == max(valori)
    ultime = valori[:ULTIME][::-1]
    return forma([min(v / massimo, 1.0) for v in ultime], record=record)


def _player_lines(user_id: Optional[int]) -> Dict[int, PlayerLine]:
    """Una riga per esercizio provato, dalle stesse fonti dello storico."""
    if not user_id:
        return {}
    per_esercizio: Dict[int, List[Dict[str, Any]]] = {}
    # Le voci arrivano dalla più recente: l'ordine serve a «ultime tre».
    for entry in TrainingHistoryService.get_drill_attempts(user_id):
        per_esercizio.setdefault(entry["challenge_id"], []).append(entry)

    righe: Dict[int, PlayerLine] = {}
    for challenge_id, entries in per_esercizio.items():
        prima = entries[0]
        punteggi = [e["score"] for e in entries if e["score"] is not None]
        if prima["is_pass_fail"]:
            righe[challenge_id] = PlayerLine(
                attempts=len(entries),
                passed_count=sum(1 for e in entries if e["passed"]),
                last_attempted_at=prima["attempted_at"],
                forma=_forma([int(bool(e["passed"])) for e in entries], 1),
            )
            continue
        righe[challenge_id] = PlayerLine(
            attempts=len(entries),
            best=max(punteggi) if punteggi else None,
            average=sum(punteggi) / len(punteggi) if punteggi else None,
            average_pct=_pct(punteggi, prima["max_score"]),
            recent_pct=(
                _pct(punteggi[:RECENT], prima["max_score"])
                if len(punteggi) > RECENT
                else None
            ),
            last_attempted_at=prima["attempted_at"],
            forma=_forma(punteggi, prima["max_score"]),
        )
    return righe


def is_favorite(challenge: Challenge, user_id: int) -> bool:
    return challenge.id in _favorite_ids(user_id)


def _favorite_ids(user_id: Optional[int]) -> set[int]:
    if not user_id:
        return set()
    return {
        riga[0]
        for riga in db.session.query(ChallengeFavorite.challenge_id)
        .filter_by(user_id=user_id)
        .all()
    }


def _cards(
    challenges: Sequence[Challenge], user_id: Optional[int]
) -> List[ExerciseCard]:
    numeri = popularity_for(c.id for c in challenges)
    righe = _player_lines(user_id)
    preferiti = _favorite_ids(user_id)
    return [
        ExerciseCard(
            challenge=c,
            popularity=numeri.get(c.id, ChallengePopularity()),
            mine=righe.get(c.id, PlayerLine()),
            is_favorite=c.id in preferiti,
        )
        for c in challenges
    ]


def _sorted(cards: List[ExerciseCard], sort: CatalogSort) -> List[ExerciseCard]:
    if sort == CatalogSort.TOP_RATED:
        # Chi non ha voti va in fondo, non in cima con uno zero travestito.
        return sorted(
            cards,
            key=lambda c: (
                c.popularity.rating_average is None,
                -(c.popularity.rating_average or 0),
                -c.popularity.rating_count,
                -c.challenge.id,
            ),
        )
    if sort == CatalogSort.NEWEST:
        return sorted(cards, key=lambda c: -c.challenge.id)
    return sorted(cards, key=lambda c: (-c.popularity.players, -c.challenge.id))


def _active(user_id: Optional[int]) -> List[Challenge]:
    return esercizi_in_elenco(user_id).all()


def livello_di(cards: Iterable[ExerciseCard]) -> int:
    """Il livello più alto in cui un esercizio riesce, o il primo."""
    return max(
        (
            c.challenge.declared_level
            for c in cards
            if c.challenge.declared_level
            and c.mine.quota is not None
            and c.mine.quota >= SI_SALE
        ),
        default=MIN_LEVEL,
    )


def build_catalog(user_id: Optional[int], filtro: CatalogFilter) -> CatalogView:
    """Il catalogo attivo, filtrato e ordinato."""
    tutte = _cards(_active(user_id), user_id)
    livello = livello_di(tutte)

    def _nella_vista(card: ExerciseCard, scope: CatalogScope) -> bool:
        if scope == CatalogScope.FOR_ME:
            # Il proprio livello e quello dopo, tolto ciò che si sa già fare.
            dichiarato = card.challenge.declared_level
            return dichiarato in (livello, livello + 1) and not card.saputo
        if scope == CatalogScope.UNTRIED:
            return not card.mine.tried
        if scope == CatalogScope.MINE:
            return bool(user_id) and card.challenge.created_by_id == user_id
        if scope == CatalogScope.FAVORITES:
            return card.is_favorite
        return True

    def _passa(card: ExerciseCard) -> bool:
        c = card.challenge
        if not _nella_vista(card, filtro.scope):
            return False
        if filtro.abilita and filtro.abilita not in c.abilita:
            return False
        if filtro.gesto and filtro.gesto not in c.gesti:
            return False
        if filtro.level and c.declared_level != filtro.level:
            return False
        if (
            filtro.min_rating
            and (card.popularity.rating_average or 0) < filtro.min_rating
        ):
            return False
        return True

    return CatalogView(
        cards=_sorted([c for c in tutte if _passa(c)], filtro.sort),
        filter=filtro,
        total=len(tutte),
        abilita_in_use=[
            voce for voce in Abilita if any(voce in c.challenge.abilita for c in tutte)
        ],
        livello=livello,
        counts={
            scope.value: sum(1 for c in tutte if _nella_vista(c, scope))
            for scope in CatalogScope
        },
    )


# ────────────────────────────────────────────────────────────────────────
# La scheda di un esercizio
# ────────────────────────────────────────────────────────────────────────
def passo_dopo(challenge: Challenge, user_id: Optional[int]) -> Optional[Challenge]:
    """L'esercizio che viene dopo nella stessa famiglia, se ce n'è uno."""
    if challenge.family is None or challenge.family_step is None:
        return None
    return (
        esercizi_in_elenco(user_id)
        .filter(
            Challenge.family == challenge.family,
            Challenge.family_step > challenge.family_step,
        )
        .order_by(Challenge.family_step, Challenge.id)
        .first()
    )


@dataclass(frozen=True)
class VariantLine:
    """Com'è andato chi guarda su **una** variante: destra e sinistra separate."""

    label: str
    attempts: int = 0
    best: Optional[int] = None
    passed_count: int = 0
    average_pct: Optional[int] = None

    @property
    def quota(self) -> Optional[int]:
        """Quanto si ottiene di ciò che si poteva, anche su «riuscito o no»."""
        if self.average_pct is not None or self.best is not None or not self.attempts:
            return self.average_pct
        return round(self.passed_count / self.attempts * 100)


#: Come si riconosce un lato dal nome che gli ha dato l'autore. Serve solo a
#: disegnare la sinistra a sinistra: un'etichetta diversa resta dov'era.
_LATI = {"sin": 0, "lef": 0, "des": 2, "dx": 2, "rig": 2, "sx": 0}


def variants_fan(lines: Sequence[VariantLine]) -> Optional[Ventaglio]:
    """Il ventaglio delle varianti, quando sono due e provate entrambe."""
    provate = [(riga.label, riga.quota) for riga in lines if riga.quota is not None]
    if len(lines) != 2 or len(provate) != 2:
        return None
    sinistra, destra = sorted(provate, key=lambda voce: _lato(voce[0]))
    return ventaglio(sinistra, destra)


def _lato(etichetta: str) -> int:
    nome = etichetta.strip().lower()
    return next(
        (posto for inizio, posto in _LATI.items() if nome.startswith(inizio)), 1
    )


def variant_lines(challenge: Challenge, user_id: Optional[int]) -> List[VariantLine]:
    """Una riga per variante, nell'ordine dell'autore. Vuoto senza varianti.

    Il 9 su 10 di destra e il 4 su 10 di sinistra sono la notizia, non la loro
    media: è il motivo per cui le varianti esistono.
    """
    if not user_id or not challenge.has_variants:
        return []
    prove = (
        db.session.query(ChallengeAttempt)
        .filter(
            ChallengeAttempt.challenge_id == challenge.id,
            ChallengeAttempt.user_id == user_id,
            ChallengeAttempt.completed.is_(True),
            ChallengeAttempt.variant_id.isnot(None),
        )
        .all()
    )
    righe: List[VariantLine] = []
    for variante in challenge.variants:
        sue = [p for p in prove if p.variant_id == variante.id]
        punteggi = [p.score for p in sue if p.score is not None]
        if challenge.pass_fail_only:
            righe.append(
                VariantLine(
                    label=variante.label,
                    attempts=len(sue),
                    passed_count=sum(1 for p in sue if p.passed),
                )
            )
        else:
            righe.append(
                VariantLine(
                    label=variante.label,
                    attempts=len(sue),
                    best=max(punteggi) if punteggi else None,
                    average_pct=_pct(punteggi, challenge.max_score),
                )
            )
    return righe
