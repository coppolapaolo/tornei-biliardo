"""Ciò che discende da un risultato, rifatto a gara già conclusa (ADR-104).

La partita la corregge `MatchCorrectionService`, come a gara in corso. A gara
conclusa la chiusura ha però già tirato le somme, e vanno rifatte: classifiche
di turno, di gara e di campionato, posizioni finali, esperienza di vittoria e
di podio, traguardi. Lo fa `conti_rifatti`, nella stessa transazione della
correzione: o tutto o niente.

Gli abbinamenti dei turni dopo restano quelli giocati. L'esperienza della
**partita** resta a chi l'ha ricevuta alla prima chiusura, come per ogni
correzione. Gli inviti ai playoff già partiti non si toccano: la proposta la fa
`models/playoff/proposta_inviti.py` e decide il direttore.

**Lo spareggio.** I punteggi restano e contano solo fra chi è ancora a pari
merito. Se a quel posto arriva chi non ha tirato con loro, non decidono più
niente: si tolgono, con la loro traccia, e il pari resta finché il direttore
non registra lo spareggio nuovo (`registra_spareggio`).

**I premi si spostano, non si rifanno.** Si confronta chi li merita sulla
classifica di prima e su quella di dopo, e si muove solo la differenza: un
registro già disallineato per altre ragioni non viene toccato.

`anteprima` esegue la correzione vera e poi la annulla, così non può dire una
cosa diversa da quella che succederà.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from flask_babel import gettext as _
from flask_babel import lazy_gettext

from models.base import db
from models.exceptions import ConflictError, DomainError, NotFoundError, ValidationError
from models.status_enum import GaraStatus
from models.transaction.manager import transactional

#: Le metriche dei traguardi che una correzione può togliere a qualcuno.
METRICHE_TOCCATE: Tuple[str, ...] = (
    "match_wins",
    "win_streak",
    "tournament_podium",
    "tournament_wins",
)


class MotivoMancante(ValidationError):
    """La correzione cambia chi ha vinto la gara, e non dice perché."""


# ---------------------------------------------------------------- fotografia


@dataclass(frozen=True)
class RigaClassifica:
    posizione: int
    user_id: int
    nome: str
    vinte: int
    differenza: int
    punti: Optional[float] = None


@dataclass(frozen=True)
class Fotografia:
    """La gara come la si legge, prima o dopo una correzione."""

    classifica: Tuple[RigaClassifica, ...]
    generale: Tuple[RigaClassifica, ...]
    vincitore: Optional[int]
    podio: FrozenSet[int]
    #: Chi ha tirato insieme uno spareggio registrato.
    spareggi: Tuple[FrozenSet[int], ...]
    elo: Dict[int, Optional[int]]

    @classmethod
    def di(cls, gara) -> "Fotografia":
        from models.user.models import User

        db.session.flush()
        classifica = _classifica(gara)
        primi = [r.user_id for r in classifica if r.posizione == 1]
        vincitore = primi[0] if len(primi) == 1 else None
        return cls(
            classifica=classifica,
            generale=_generale(gara),
            vincitore=vincitore,
            podio=frozenset(
                r.user_id
                for r in classifica
                if r.posizione <= 3 and r.user_id != vincitore
            ),
            spareggi=_spareggi_registrati(gara),
            elo=dict(db.session.query(User.id, User.elo_rating).tuples()),
        )

    def posizione(self, user_id: int) -> Optional[int]:
        return next(
            (r.posizione for r in self.classifica if r.user_id == user_id), None
        )


def _classifica(gara) -> Tuple[RigaClassifica, ...]:
    from models.classification.models import GaraClassification

    righe = (
        GaraClassification.query.filter_by(gara_id=gara.id)
        .order_by(GaraClassification.position, GaraClassification.user_id)
        .all()
    )
    return tuple(
        RigaClassifica(
            posizione=r.shown_position or r.position,
            user_id=r.user_id,
            nome=_nome(r.user_id),
            vinte=r.matches_won or 0,
            differenza=r.rack_difference or 0,
        )
        for r in righe
        if r.position is not None
    )


def _generale(gara) -> Tuple[RigaClassifica, ...]:
    from models.campionato.statistics_service import TournamentStatisticsService

    if not gara.campionato_id:
        return ()
    return tuple(
        RigaClassifica(
            posizione=dati.get("shown_position", posizione),
            user_id=dati["user_id"],
            nome=_nome(dati["user_id"]),
            vinte=dati.get("total_matches_won") or 0,
            differenza=dati.get("total_rack_difference") or 0,
            punti=dati.get("total_points"),
        )
        for posizione, dati in TournamentStatisticsService().classifica_generale(
            gara.campionato_id
        )
    )


def _spareggi_registrati(gara) -> Tuple[FrozenSet[int], ...]:
    from models.competition.spareggio_service import SpareggioService

    return tuple(
        frozenset(p["user_id"] for p in gruppo["players"])
        for gruppo in SpareggioService.get_all_ssr_groups(gara.id)
        if any(p["current_ssr_score"] for p in gruppo["players"])
    )


def _nome(user_id: Optional[int]) -> str:
    from models.user.models import User

    utente = db.session.get(User, user_id) if user_id else None
    return utente.username if utente else "—"


# ---------------------------------------------------------------- i conti


@contextmanager
def conti_rifatti(
    gara, autore_id: int, note: Optional[str], giocatori: Sequence[int]
) -> Iterator[None]:
    """Dentro il blocco si corregge un risultato; all'uscita tornano i conti.

    `giocatori` sono quelli della partita corretta: le vittorie di una partita
    contano per i traguardi. Il chiamante ha già la sua transazione.

    Raises:
        MotivoMancante: se cambia chi ha vinto la gara e `note` è vuota.
    """
    prima = Fotografia.di(gara)

    yield

    _ricalcola_turni(gara)
    _togli_spareggi_superati(gara, prima.spareggi, autore_id)
    _chiudi(gara)
    dopo = Fotografia.di(gara)
    if dopo.vincitore != prima.vincitore and not (note or "").strip():
        raise MotivoMancante(
            _("Cambia chi ha vinto la gara: scrivi perché correggi il risultato.")
        )
    premiati = _sposta_premi(gara, prima, dopo)
    _riallinea_traguardi(set(giocatori) | premiati)
    _avvisa_il_podio(gara, prima, dopo, autore_id, note)


def _ricalcola_turni(gara) -> None:
    from models.classification.gara_classification import (
        StrategyBasedClassificationService,
    )
    from models.match.models import Match

    db.session.flush()
    turni = [
        numero
        for (numero,) in db.session.query(Match.round_number)
        .filter(Match.gara_id == gara.id, Match.round_number.isnot(None))
        .distinct()
        .order_by(Match.round_number)
    ]
    servizio = StrategyBasedClassificationService()
    for turno in turni:
        servizio.calculate_round_classification(gara.id, turno)
    if turni:
        servizio.calculate_gara_classification(gara.id)


def _chiudi(gara) -> None:
    """Le posizioni come le scrive la chiusura, e la copia del campionato."""
    from models.classification.models import Classification
    from models.competition.spareggio_service import SpareggioService
    from models.storia.ricalcolo import ricalcola_campionato

    SpareggioService.apply_final_positions(gara.id)
    db.session.flush()
    # Le righe del campionato sono una copia (ADR-073): si rinfrescano se ci
    # sono, e non si creano se non ci sono (ADR-048).
    if (
        gara.campionato_id
        and Classification.query.filter_by(campionato_id=gara.campionato_id).first()
    ):
        ricalcola_campionato(gara.campionato_id)
    db.session.flush()


def _togli_spareggi_superati(
    gara, registrati: Tuple[FrozenSet[int], ...], autore_id: int
) -> None:
    """Toglie i punteggi dove sono a pari giocatori che non hanno tirato insieme."""
    from models.classification.models import GaraClassification
    from models.competition.spareggio_service import SpareggioService
    from models.storia.service import StoriaModificheService
    from models.user.models import User

    db.session.flush()
    for gruppo in SpareggioService.get_all_ssr_groups(gara.id):
        punteggi = {p["user_id"]: p["current_ssr_score"] for p in gruppo["players"]}
        if not any(punteggi.values()) or _hanno_tirato_insieme(punteggi, registrati):
            continue
        GaraClassification.query.filter(
            GaraClassification.gara_id == gara.id,
            GaraClassification.user_id.in_(punteggi),
        ).update({"spot_shot_wins": 0}, synchronize_session="fetch")
        StoriaModificheService.registra_spareggio_annullato(
            gara.id,
            {chi: punti for chi, punti in punteggi.items() if punti},
            db.session.get(User, autore_id),
        )


def _hanno_tirato_insieme(
    punteggi: Dict[int, Optional[int]], registrati: Tuple[FrozenSet[int], ...]
) -> bool:
    """Se i punteggi di chi è a pari vengono dallo stesso spareggio.

    Una correzione può separare due giocatori che avevano tirato e un'altra
    rimetterli a pari: i punteggi sono ancora lì, e tornano a valere.
    """
    chi = frozenset(punteggi)
    if any(chi <= gruppo for gruppo in registrati):
        return True
    return all(punteggi.values()) and not any(chi & gruppo for gruppo in registrati)


# ---------------------------------------------------------------- i premi


def _sposta_premi(gara, prima: Fotografia, dopo: Fotografia) -> Set[int]:
    """Vittoria e podio passano a chi li merita ora. Restituisce chi è toccato.

    La riga di chi perde il premio si **cancella**: i traguardi contano le
    righe, e un movimento negativo dello stesso tipo varrebbe come un premio
    in più. La traccia della correzione è `MatchCorrection`.
    """
    from models.gamification.config_service import GamificationConfigService
    from models.gamification.level_service import LevelService
    from models.gamification.models import XPTransactionType

    if gara.is_prova:
        return set()
    toccati: Set[int] = set()
    for tipo, avevano, hanno in (
        (
            XPTransactionType.TOURNAMENT_WIN,
            {prima.vincitore} - {None},
            {dopo.vincitore} - {None},
        ),
        (XPTransactionType.TOURNAMENT_PODIUM, set(prima.podio), set(dopo.podio)),
    ):
        righe = _premi_della_gara(gara.id, tipo)
        for riga in righe:
            if riga.user_id in avevano - hanno:
                db.session.delete(riga)
                toccati.add(riga.user_id)
        db.session.flush()
        gia_premiati = {riga.user_id for riga in righe}
        for user_id in sorted(hanno - avevano - gia_premiati):
            posizione = dopo.posizione(user_id)
            LevelService.award_xp(
                user_id=user_id,
                xp_amount=GamificationConfigService.get_xp_rate(tipo),
                transaction_type=tipo,
                reason=f"Finished {posizione} in tournament {gara.id}",
                related_entities={"gara_id": gara.id, "position": posizione},
            )
            toccati.add(user_id)
    db.session.flush()
    return toccati


def _premi_della_gara(gara_id: int, tipo) -> List[Any]:
    from models.gamification.models import XPTransaction

    risultato = []
    for riga in XPTransaction.query.filter_by(transaction_type=tipo):
        try:
            legati = json.loads(riga.related_entities or "{}")
        except (ValueError, TypeError):
            continue
        if legati.get("gara_id") == gara_id:
            risultato.append(riga)
    return risultato


def _riallinea_traguardi(giocatori: Set[int]) -> None:
    """Livelli e traguardi di chi la correzione ha toccato.

    Prima la revoca, che restituisce l'esperienza del traguardo con un
    movimento, poi il livello dal registro, poi lo sblocco: è l'ordine
    dell'ADR-048.
    """
    from models.gamification.achievement_service import AchievementService
    from models.gamification.recalc_service import GamificationRecalcService
    from models.user.models import User

    for user_id in sorted(giocatori):
        utente = db.session.get(User, user_id)
        if utente is None or utente.is_admin:
            continue
        AchievementService.revoke_no_longer_earned(user_id, METRICHE_TOCCATE)
        db.session.flush()
        GamificationRecalcService._rebuild_level(user_id)
        AchievementService.reconcile_achievements(user_id)
    db.session.flush()


# ---------------------------------------------------------------- gli avvisi


def _avvisa_il_podio(
    gara,
    prima: Fotografia,
    dopo: Fotografia,
    autore_id: int,
    note: Optional[str] = None,
    spareggio: bool = False,
) -> None:
    """Una notifica a chi entra, esce o cambia posto sul podio.

    `spareggio` dice che cosa è successo: uno spareggio registrato, invece di
    un risultato corretto.
    """
    from models.notification.models import NotificationType
    from models.notification.services import NotificationService

    perche = (note or "").strip()
    for user_id in sorted({r.user_id for r in dopo.classifica}):
        era, adesso = prima.posizione(user_id), dopo.posizione(user_id)
        if era == adesso or user_id == autore_id:
            continue
        if min(p for p in (era, adesso) if p is not None) > 3:
            continue
        dati = {
            "gara": gara.display_name,
            "chi": _nome(autore_id),
            "adesso": adesso,
            "era": era,
        }
        if spareggio:
            testo = lazy_gettext(
                "%(chi)s ha registrato lo spareggio di %(gara)s: ora sei "
                "%(adesso)s°, eri %(era)s°.",
                **dati,
            )
        elif era is not None:
            testo = lazy_gettext(
                "%(chi)s ha corretto un risultato di %(gara)s: ora sei "
                "%(adesso)s°, eri %(era)s°.",
                **dati,
            )
        else:
            testo = lazy_gettext(
                "%(chi)s ha corretto un risultato di %(gara)s: ora sei %(adesso)s°.",
                **dati,
            )
        NotificationService.create_notification(
            user_id=user_id,
            notification_type=NotificationType.TOURNAMENT_RESULTS,
            title=lazy_gettext("La classifica finale è cambiata"),
            message=lambda testo=testo: f"{testo} «{perche}»" if perche else str(testo),
            related_entities={"gara_id": gara.id},
            action_url=f"/gara/{gara.id}/registro",
            action_text=lazy_gettext("Guarda che cosa è cambiato"),
        )


# ---------------------------------------------------------------- l'anteprima


@dataclass(frozen=True)
class Anteprima:
    """Cosa cambia se la correzione si fa davvero."""

    prima: Fotografia
    dopo: Fotografia
    avvisi: List[str] = field(default_factory=list)

    @property
    def cambia_vincitore(self) -> bool:
        return self.prima.vincitore != self.dopo.vincitore

    @property
    def vincitori(self) -> Tuple[str, str]:
        return _nome(self.prima.vincitore), _nome(self.dopo.vincitore)

    @property
    def classifica(self) -> List[Tuple[Optional[RigaClassifica], RigaClassifica]]:
        """La classifica nuova, ogni riga con quella che era."""
        return _accoppiate(self.prima.classifica, self.dopo.classifica)

    @property
    def generale(self) -> List[Tuple[Optional[RigaClassifica], RigaClassifica]]:
        """Le sole righe della classifica del campionato che cambiano."""
        return [
            (era, adesso)
            for era, adesso in _accoppiate(self.prima.generale, self.dopo.generale)
            if era != adesso
        ]

    @property
    def elo(self) -> List[Tuple[str, Optional[int], Optional[int]]]:
        cambiati = (
            (_nome(chi), valore, self.dopo.elo.get(chi))
            for chi, valore in self.prima.elo.items()
        )
        return sorted(c for c in cambiati if c[1] != c[2])


def _accoppiate(
    prima: Tuple[RigaClassifica, ...], dopo: Tuple[RigaClassifica, ...]
) -> List[Tuple[Optional[RigaClassifica], RigaClassifica]]:
    era = {r.user_id: r for r in prima}
    return [(era.get(r.user_id), r) for r in dopo]


class _SoloProva(DomainError):
    """Porta fuori l'anteprima annullando la transazione.

    `DomainError`, così l'annullamento voluto non finisce nel log come guasto.
    """

    def __init__(self, esito: Anteprima):
        super().__init__("anteprima")
        self.esito = esito


def anteprima(
    match_id: int,
    player1_score: int,
    player2_score: int,
    corrected_by_id: int,
    player3_score: Optional[int] = None,
    sets: Optional[Sequence[Tuple[int, int]]] = None,
) -> Anteprima:
    """Cosa succederebbe correggendo: la correzione vera, poi annullata.

    Raises:
        ValueError: se la correzione non è ammessa, con lo stesso motivo.
    """
    from models.gamification.frontend_bridge import senza_animazioni

    try:
        with senza_animazioni():
            _prova(
                match_id=match_id,
                player1_score=player1_score,
                player2_score=player2_score,
                player3_score=player3_score,
                sets=sets,
                corrected_by_id=corrected_by_id,
            )
    except _SoloProva as prova:
        return prova.esito
    raise AssertionError("l'anteprima finisce sempre annullando la transazione")


@transactional(domain="match")
def _prova(match_id: int, **punteggi: Any) -> None:
    from models.match.correction_service import MatchCorrectionService
    from models.match.models import Match

    match = db.session.get(Match, match_id)
    if match is None or match.gara is None:
        raise NotFoundError(_("Partita non trovata"))
    gara = match.gara
    prima = Fotografia.di(gara)
    avvisi = _avvisi_prima(gara)
    # Il motivo lo si chiede guardando l'anteprima: qui basta che ci sia.
    MatchCorrectionService.correct_result(match_id, note="—", **punteggi)
    dopo = Fotografia.di(gara)
    raise _SoloProva(Anteprima(prima, dopo, avvisi + _avvisi_dopo(gara, prima)))


def _avvisi_prima(gara) -> List[str]:
    """Se la classifica salvata non è quella che i risultati di oggi danno."""
    salvata = _classifica(gara)
    _ricalcola_turni(gara)
    _chiudi(gara)
    if _classifica(gara) == salvata:
        return []
    return [
        _(
            "La classifica di questa gara è stata calcolata con regole più "
            "vecchie: una parte delle differenze non dipende dalla correzione."
        )
    ]


def _avvisi_dopo(gara, prima: Fotografia) -> List[str]:
    avvisi = []
    if any(_da_registrare(gara)) and prima.spareggi != _spareggi_registrati(gara):
        avvisi.append(
            _(
                "Lo spareggio già registrato non decide più: resta un pari "
                "merito, finché non registri lo spareggio nuovo."
            )
        )
    elif any(_da_registrare(gara)):
        avvisi.append(
            _("Resta un pari merito sul podio: puoi registrare lo spareggio dopo.")
        )
    if gara.campionato_id:
        avvisi += _avvisi_del_campionato(gara)
    return avvisi


def _da_registrare(gara) -> List[Any]:
    from models.competition.spareggio_service import SpareggioService

    if not SpareggioService.tiebreakers_apply_to(gara):
        return []
    return list(SpareggioService.detect_tiebreakers(gara.id))


def _avvisi_del_campionato(gara) -> List[str]:
    from models.competition.models import Gara
    from models.playoff.models import PlayoffConfiguration
    from models.playoff.proposta_inviti import proposta_inviti

    avvisi = []
    configurazioni = PlayoffConfiguration.query.filter_by(
        campionato_id=gara.campionato_id
    )
    if any(proposta_inviti(c.id) is not None for c in configurazioni):
        avvisi.append(
            _(
                "Gli inviti ai playoff restano quelli mandati. Nella pagina del "
                "campionato trovi la proposta per aggiornarli."
            )
        )
    gia_partite = (
        Gara.query.filter(
            Gara.campionato_id == gara.campionato_id,
            Gara.number > (gara.number or 0),
            Gara.status.notin_(
                [
                    GaraStatus.SETUP.value,
                    GaraStatus.INSCRIPTION.value,
                    GaraStatus.CANCELLED.value,
                ]
            ),
        )
        .order_by(Gara.number)
        .all()
    )
    for altra in gia_partite:
        avvisi.append(
            _(
                "%(gara)s è già partita: i suoi abbinamenti restano quelli.",
                gara=altra.display_name,
            )
        )
    return avvisi


# ---------------------------------------------------------------- spareggio


@transactional(domain="competition")
def registra_spareggio(
    gara_id: int, posizione: int, punteggi: Dict[int, int], autore: Any
) -> None:
    """Registra, o corregge, lo spareggio di un pari merito a gara conclusa.

    Le regole sui punteggi sono quelle di sempre (`save_ssr_scores_for_group`).
    Nessuna partita cambia, quindi l'ELO non si muove.

    Raises:
        ConflictError: se la gara non è conclusa.
        ValidationError: se i punteggi non sciolgono quel pari merito.
    """
    from models.competition.models import Gara
    from models.competition.spareggio_service import SpareggioService
    from models.storia.service import StoriaModificheService

    gara = db.session.get(Gara, gara_id)
    if gara is None:
        raise NotFoundError(_("Gara non trovata"))
    if gara.status != GaraStatus.COMPLETED.value:
        raise ConflictError(_("La gara non è conclusa"))

    prima = Fotografia.di(gara)
    gruppi = SpareggioService.get_all_ssr_groups(gara.id)
    di_prima = {
        p["user_id"]: p["current_ssr_score"]
        for gruppo in gruppi
        if gruppo["position"] == posizione
        for p in gruppo["players"]
        if p["current_ssr_score"] is not None
    }
    if not any(di_prima.values()):
        di_prima = {}  # tutti a zero: lo spareggio non si era giocato
    salvato, messaggio = SpareggioService.save_ssr_scores_for_group(
        gara.id, posizione, punteggi
    )
    if not salvato:
        raise ValidationError(str(messaggio))
    _chiudi(gara)
    if any(
        g["position"] == posizione for g in SpareggioService.detect_tiebreakers(gara.id)
    ):
        raise ValidationError(_("Questi punteggi non sciolgono il pari merito"))

    StoriaModificheService.registra_spareggio_a_gara_conclusa(
        gara.id, di_prima, punteggi, autore
    )
    dopo = Fotografia.di(gara)
    _riallinea_traguardi(_sposta_premi(gara, prima, dopo))
    _avvisa_il_podio(gara, prima, dopo, autore.id, spareggio=True)


__all__ = [
    "Anteprima",
    "Fotografia",
    "MotivoMancante",
    "RigaClassifica",
    "anteprima",
    "conti_rifatti",
    "registra_spareggio",
]
