"""La gara di chi organizza da sé e non è ancora un garante (ADR-093).

Chiunque organizza una gara singola (ADR-089), e la difesa contro le gare
finte non è un'approvazione ma il tempo e la contestazione. Regola decisa dal
committente il 2026-12-20, SPECIFICHE.md «Chi organizza una gara»:

* chi si è fatto direttore da sé diventa **garante** quando il suo voto è
  visibile (`GIUDIZI_PER_MOSTRARE_IL_VOTO` giudizi, ADR-091). Da lì le sue
  gare contano subito come quelle di un direttore di oggi;
* la gara di chi non lo è ancora **attende la garanzia**: lo si fissa
  all'avvio e non si rilegge dopo, nello spirito dell'ADR-075. Le sue partite
  non muovono l'ELO per `GIORNI_DI_ATTESA` giorni dalla conclusione; passati
  senza che la gara sia contestata diventa **definitiva da sola** — vale il
  silenzio, non la conferma;
* un iscritto che dice «non ho giocato» toglie le sue partite di quella gara
  dal suo profilo e dall'ELO, anche dei suoi avversari in quelle partite;
* con `CONTESTAZIONI_PER_LA_GARA` contestazioni la gara è **contestata**: non
  conta per l'ELO di nessuno e non conta fra le gare organizzate.

Classifica della gara, podio e campionato non si toccano mai: qui si decide
solo cosa entra nell'ELO, nelle statistiche e nei conti di chi organizza.

**Senza scheduled task.** «Definitiva» è una data, non un lavoro da fare:
statistiche e livelli la leggono dall'orologio. L'unica cosa da scrivere è
l'ELO, che `rendi_definitive` applica alla prima richiesta dopo la scadenza
(un `before_request`), nell'ordine in cui lo rigioca `scripts/recalc_elo`:
ogni partita della gara al suo `momento_elo`. I processi web sono tre: se lo
contendono con un `UPDATE … WHERE elo_definitivo_at IS NULL`, e lo fa uno.

Chi è garante per definizione: l'amministratore, e il direttore che ha avuto
il ruolo da un amministratore (``self_promoted_director_at`` vuoto). Per i
direttori di oggi non cambia niente.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, Iterable, Optional, Set, Tuple

from models.base import db, utc_now
from models.giudizio.regole import (
    GIUDIZI_PER_MOSTRARE_IL_VOTO,
    SEGNALAZIONI_PER_LA_CONTESA,
)

logger = logging.getLogger(__name__)

#: Per quanti giorni dalla conclusione le partite di una gara che attende la
#: garanzia non muovono l'ELO. SPECIFICHE.md, «Chi organizza una gara».
GIORNI_DI_ATTESA = 7

#: Da quanti giudizi chi organizza da sé è un garante: gli stessi da cui il
#: suo voto si vede. Una soglia sola, non due che possono divergere.
GIUDIZI_PER_ESSERE_GARANTE = GIUDIZI_PER_MOSTRARE_IL_VOTO

#: Quante contestazioni rendono la gara contestata: la soglia della contesa
#: dell'ADR-091, che da oggi non avvisa più nessuno.
CONTESTAZIONI_PER_LA_GARA = SEGNALAZIONI_PER_LA_CONTESA


class StatoGaranzia(Enum):
    """A che punto è la garanzia di una gara."""

    #: Gara di un garante, o di prima che la regola esistesse: conta subito.
    GARANTITA = "garantita"
    #: In corso, o conclusa da meno di `GIORNI_DI_ATTESA` giorni.
    IN_ATTESA = "in_attesa"
    #: Passati i giorni senza che la gara fosse contestata.
    DEFINITIVA = "definitiva"
    #: Contestata da `CONTESTAZIONI_PER_LA_GARA` iscritti: non conta più.
    CONTESTATA = "contestata"

    @property
    def conta_per_l_elo(self) -> bool:
        return self in (StatoGaranzia.GARANTITA, StatoGaranzia.DEFINITIVA)


# ── Chi è garante ───────────────────────────────────────────────────────────


def e_garante(user: Any) -> bool:
    """Se le gare di ``user`` contano subito, senza attesa.

    L'amministratore e il direttore nominato da un amministratore lo sono per
    definizione. Chi il ruolo l'ha preso da sé lo diventa quando il suo voto
    è visibile: la stessa domanda di `voto_di_chi_organizza(...).mostrabile`.
    """
    if user is None:
        return False
    if getattr(user, "is_admin", False):
        return True
    if getattr(user, "self_promoted_director_at", None) is None:
        return True
    from models.giudizio.service import voto_di_chi_organizza

    return voto_di_chi_organizza(user.id).giudizi >= GIUDIZI_PER_ESSERE_GARANTE


def attende_all_avvio(gara: Any) -> bool:
    """Se la gara, che sta partendo, attende la garanzia.

    La attende se ha chi la organizza e nessuno di loro è garante. Chi la
    organizza è il titolare (`organizzatori_della_gara`): il direttore della
    gara singola, i direttori del campionato; i co-direttori aiutano ma non
    garantiscono, e una gara diretta solo da un amministratore non attende.
    Le prove non contano mai per l'ELO, e non attendono niente.
    """
    if getattr(gara, "is_prova", False):
        return False
    from models.giudizio.service import organizzatori_della_gara

    organizzatori = organizzatori_della_gara(gara)
    return bool(organizzatori) and not any(e_garante(u) for u in organizzatori)


def fissa_all_avvio(gara: Any) -> None:
    """Scrive sulla gara se attende la garanzia. La chiama l'avvio.

    Si fissa una volta: una gara riaperta e riavviata tiene la decisione del
    primo avvio. Prima del primo turno nessuna partita ha mosso l'ELO, quindi
    la decisione non ha niente da disfare.
    """
    if gara.attende_garanzia or gara.garanzia_fino_al is not None:
        return
    gara.attende_garanzia = attende_all_avvio(gara)


def fissa_alla_conclusione(gara: Any) -> None:
    """Fissa la scadenza dell'attesa. La chiama la conclusione della gara.

    Una volta sola: una gara riaperta e richiusa non sposta la scadenza, che
    altrimenti si potrebbe rimandare a piacere.
    """
    if not gara.attende_garanzia or gara.garanzia_fino_al is not None:
        return
    conclusa = gara.completed_at or utc_now()
    gara.garanzia_fino_al = conclusa + timedelta(days=GIORNI_DI_ATTESA)


# ── I fatti: contestazioni ──────────────────────────────────────────────────


def gare_contestate(gara_ids: Iterable[int]) -> Set[int]:
    """Fra queste gare, quelle che hanno raggiunto la soglia della contesa.

    Il fatto è la riga di `GaraContesa`, scritta una volta alla soglia: il
    conto delle segnalazioni può scendere (una riassegnazione cancella un
    giudizio), e una gara contestata non torna valida perché un conto è
    sceso.
    """
    ids = {i for i in gara_ids if i is not None}
    if not ids:
        return set()
    from models.giudizio.models import GaraContesa

    return set(
        db.session.execute(
            db.select(GaraContesa.gara_id).where(GaraContesa.gara_id.in_(ids))
        ).scalars()
    )


def contestatori(gara_ids: Iterable[int]) -> Set[Tuple[int, int]]:
    """Le coppie (gara, giocatore) di chi ha detto «non ho giocato»."""
    ids = {i for i in gara_ids if i is not None}
    if not ids:
        return set()
    from models.giudizio.models import GiudizioGara

    return {
        (g, u)
        for g, u in db.session.execute(
            db.select(GiudizioGara.gara_id, GiudizioGara.user_id).where(
                GiudizioGara.gara_id.in_(ids), GiudizioGara.non_giocata.is_(True)
            )
        ).all()
    }


def condizione_non_contestata() -> Any:
    """Condizione SQL su `Gara`: non è una gara in attesa poi contestata.

    Per i conti di chi organizza — gare organizzate, prima gara, voto — una
    gara contestata non vale: non fa uscire dalla prima gara, non conta per
    il campionato e non fa diventare garanti.
    """
    from models.competition.models import Gara
    from models.giudizio.models import GaraContesa

    return db.not_(
        db.and_(
            Gara.attende_garanzia.is_(True),
            Gara.id.in_(db.select(GaraContesa.gara_id)),
        )
    )


# ── Lo stato ────────────────────────────────────────────────────────────────


@dataclass
class IndiceGaranzia:
    """Quello che serve a decidere molte partite, letto in due query.

    Per i ricalcoli e per gli storici: chiedere gara per gara costerebbe due
    query per partita.
    """

    #: Le gare che attendono la garanzia: id → (scadenza, contestata).
    gare: Dict[int, Tuple[Optional[datetime], bool]] = field(default_factory=dict)
    #: (gara, giocatore) di chi ha contestato una gara che attende.
    contestatori: Set[Tuple[int, int]] = field(default_factory=set)

    @classmethod
    def per_le_gare(cls, gara_ids: Iterable[int]) -> "IndiceGaranzia":
        from models.competition.models import Gara

        ids = {i for i in gara_ids if i is not None}
        if not ids:
            return cls()
        righe = db.session.execute(
            db.select(Gara.id, Gara.garanzia_fino_al)
            .where(Gara.id.in_(ids), Gara.attende_garanzia.is_(True))
            .execution_options(include_deleted=True)
        ).all()
        attendono = {gid: fino for gid, fino in righe}
        contestate = gare_contestate(attendono)
        return cls(
            gare={gid: (fino, gid in contestate) for gid, fino in attendono.items()},
            contestatori=contestatori(attendono),
        )

    @classmethod
    def per_le_partite(cls, partite: Iterable[Any]) -> "IndiceGaranzia":
        return cls.per_le_gare(getattr(m, "gara_id", None) for m in partite)


def _stato(
    fino_al: Optional[datetime], contestata: bool, adesso: datetime
) -> StatoGaranzia:
    if contestata:
        return StatoGaranzia.CONTESTATA
    if fino_al is None or adesso < fino_al:
        return StatoGaranzia.IN_ATTESA
    return StatoGaranzia.DEFINITIVA


def stato_della_gara(
    gara: Any,
    adesso: Optional[datetime] = None,
    indice: Optional[IndiceGaranzia] = None,
) -> StatoGaranzia:
    """A che punto è la garanzia della gara, adesso."""
    if gara is None or not getattr(gara, "attende_garanzia", False):
        return StatoGaranzia.GARANTITA
    adesso = adesso or utc_now()
    if indice is not None and gara.id in indice.gare:
        fino_al, contestata = indice.gare[gara.id]
        return _stato(fino_al, contestata, adesso)
    return _stato(gara.garanzia_fino_al, bool(gare_contestate([gara.id])), adesso)


def ha_contestato(
    gara: Any, user_id: Optional[int], indice: Optional[IndiceGaranzia] = None
) -> bool:
    """Se ``user_id`` ha detto «non ho giocato» su una gara che attende.

    Sulle gare garantite la segnalazione resta un fatto senza effetti: la
    regola vale solo per le gare di chi non è ancora garante.
    """
    if gara is None or user_id is None or not getattr(gara, "attende_garanzia", False):
        return False
    if indice is not None and gara.id in indice.gare:
        return (gara.id, user_id) in indice.contestatori
    return (gara.id, user_id) in contestatori([gara.id])


def _giocatori(partita: Any) -> list:
    from models.rating.eligibility import RatingEligibility

    return [p for p in RatingEligibility.player_ids(partita) if p is not None]


def motivo_fuori_dall_elo(
    partita: Any,
    adesso: Optional[datetime] = None,
    indice: Optional[IndiceGaranzia] = None,
) -> Optional[str]:
    """Perché la garanzia tiene la partita fuori dall'ELO, o None.

    ``"in_attesa"``, ``"contestata"`` (la gara) o ``"non_giocata"`` (uno dei
    giocatori ha contestato: la partita non muove l'ELO di nessuno dei due).
    La legge `RatingEligibility`, l'unica fonte su cosa entra nell'ELO.
    """
    gara = getattr(partita, "gara", None)
    if gara is None or not getattr(gara, "attende_garanzia", False):
        return None
    stato = stato_della_gara(gara, adesso, indice)
    if stato is StatoGaranzia.CONTESTATA:
        return "contestata"
    if stato is StatoGaranzia.IN_ATTESA:
        return "in_attesa"
    if any(ha_contestato(gara, pid, indice) for pid in _giocatori(partita)):
        return "non_giocata"
    return None


def momento_elo(
    partita: Any, predefinito: Optional[datetime], indice: IndiceGaranzia
) -> Optional[datetime]:
    """Quando la partita entra nell'ELO, per ordinare i ricalcoli.

    Per le partite di una gara che attendeva, la scadenza dell'attesa: è il
    momento in cui `rendi_definitive` le applica, e il ricalcolo deve
    rigiocarle lì perché l'ELO dipende dall'ordine. Una partita chiusa dopo
    la scadenza — una gara riaperta — entra quando si chiude, come dal vivo.
    """
    gara_id = getattr(partita, "gara_id", None)
    if gara_id is None or gara_id not in indice.gare:
        return predefinito
    fino_al, _contestata = indice.gare[gara_id]
    if fino_al is None:
        return predefinito
    if predefinito is None or predefinito < fino_al:
        return fino_al
    return predefinito


# ── Quando la gara diventa definitiva ───────────────────────────────────────


def _da_rendere_definitive(adesso: datetime):
    from models.competition.models import Gara

    return db.and_(
        Gara.attende_garanzia.is_(True),
        Gara.garanzia_fino_al.isnot(None),
        Gara.garanzia_fino_al <= adesso,
        Gara.elo_definitivo_at.is_(None),
    )


def ci_sono_gare_da_rendere_definitive(adesso: Optional[datetime] = None) -> bool:
    """Una lettura sola, per il `before_request`: c'è qualcosa da fare?"""
    from models.competition.models import Gara

    adesso = adesso or utc_now()
    return (
        db.session.execute(
            db.select(Gara.id).where(_da_rendere_definitive(adesso)).limit(1)
        ).first()
        is not None
    )


def _applica_l_elo(gara: Any, adesso: datetime) -> int:
    """Le partite della gara entrano nei tre pool, nell'ordine del ricalcolo."""
    from models.match.models import Match
    from models.rating.calculation_service import RatingCalculationService
    from models.rating.eligibility import RatingEligibility
    from models.status_enum import MatchStatus

    partite = (
        Match.query.filter(
            Match.gara_id == gara.id,
            Match.status.in_(MatchStatus.finished_values()),
        )
        .order_by(Match.id.asc())
        .all()
    )
    categorie = RatingEligibility.build_index(partite)
    indice = IndiceGaranzia.per_le_partite(partite)
    # Stesso ordine di `momento_elo` nei ricalcoli: le partite chiuse entro la
    # scadenza entrano tutte lì, per id; una chiusa dopo è già entrata.
    applicate = 0
    for partita in sorted(
        partite,
        key=lambda m: (momento_elo(m, m.ended_at, indice) or adesso, m.id),
    ):
        if RatingEligibility.exclusion_reason(
            partita, categorie, adesso=adesso, garanzia=indice
        ):
            continue
        RatingCalculationService.process_match_result(partita)
        applicate += 1
    return applicate


def rendi_definitive(adesso: Optional[datetime] = None) -> int:
    """Applica l'ELO delle gare la cui attesa è scaduta. Torna quante gare.

    Le gare in ordine di scadenza, come le rigioca il ricalcolo. Ognuna si
    prende con un `UPDATE` condizionato: se un altro processo l'ha già presa
    l'aggiornamento non tocca righe, e qui si passa oltre. Una gara contestata
    si prende lo stesso, senza applicare niente: resta fuori per sempre.
    """
    from models.competition.models import Gara
    from models.transaction.manager import transactional

    adesso = adesso or utc_now()

    @transactional(domain="competition")
    def _lavora() -> int:
        gare = (
            db.session.execute(
                db.select(Gara)
                .where(_da_rendere_definitive(adesso))
                .order_by(Gara.garanzia_fino_al.asc(), Gara.id.asc())
            )
            .scalars()
            .all()
        )
        fatte = 0
        for gara in gare:
            presa = db.session.execute(
                db.update(Gara)
                .where(Gara.id == gara.id, Gara.elo_definitivo_at.is_(None))
                .values(elo_definitivo_at=adesso)
                .execution_options(synchronize_session=False)
            )
            if getattr(presa, "rowcount", 0) != 1:
                continue
            _applica_l_elo(gara, adesso)
            fatte += 1
        return fatte

    return _lavora()


def rendi_definitive_se_serve(
    adesso: Optional[datetime] = None, *, annulla_la_sessione: bool = True
) -> int:
    """La forma per il `before_request`: prima legge, scrive solo se serve.

    Un errore non deve rompere la pagina di chi l'ha aperta: si scrive nel
    log e ci pensa la richiesta successiva, perché la gara resta da prendere.
    Dentro una transazione altrui — l'handler dell'ELO fuori da una richiesta
    — ``annulla_la_sessione=False``: il savepoint di `rendi_definitive` si è
    già annullato da sé, e la transazione di chi chiama resta sua.
    """
    try:
        if not ci_sono_gare_da_rendere_definitive(adesso):
            return 0
        return rendi_definitive(adesso)
    except Exception:  # pragma: no cover - difesa, provata dai log
        if annulla_la_sessione:
            db.session.rollback()
        logger.exception("Garanzia: ELO delle gare definitive non applicato")
        return 0


def dopo_una_contestazione(gara: Any, adesso: Optional[datetime] = None) -> bool:
    """Riallinea l'ELO dopo una contestazione, se c'è qualcosa da disfare.

    Durante l'attesa le partite non sono entrate nell'ELO, e non c'è niente da
    togliere: lo stato nuovo vale da solo. Dopo la scadenza sì, e l'ELO non si
    sottrae — dipende dall'ordine — si rigioca da capo nei tre pool, come fa
    `scripts/recalc_elo`. Torna True se ha ricalcolato.
    """
    adesso = adesso or utc_now()
    if not getattr(gara, "attende_garanzia", False):
        return False
    if gara.garanzia_fino_al is None or adesso < gara.garanzia_fino_al:
        return False
    from models.rating.calculation_service import RatingCalculationService

    RatingCalculationService.recalculate_all_pools()
    return True


# ── Chi può contestare ──────────────────────────────────────────────────────


def puo_contestare(gara: Any, user: Any) -> bool:
    """Se ``user`` può dire «non ho giocato» su questa gara che attende.

    Chi è iscritto alla gara, in qualunque momento dopo la conclusione: anche
    passata l'attesa, anche senza aver giocato una partita. Non chi la
    organizza o la dirige, non un amministratore, non un giocatore non
    registrato — che non ha un account con cui dirlo.
    """
    from models.competition.models import Inscription
    from models.status_enum import GaraStatus

    if user is None or not getattr(user, "is_authenticated", True):
        return False
    if gara is None or not getattr(gara, "attende_garanzia", False):
        return False
    if gara.status != GaraStatus.COMPLETED.value or gara.is_prova:
        return False
    if getattr(user, "is_placeholder", False) or user.is_admin:
        return False
    iscritto = (
        db.session.execute(
            db.select(Inscription.id)
            .where(Inscription.gara_id == gara.id, Inscription.user_id == user.id)
            .limit(1)
        ).first()
        is not None
    )
    if not iscritto:
        return False
    from models.user.permissions import PermissionChecker

    return not PermissionChecker.can_manage_competition(user, gara.id)


__all__ = [
    "CONTESTAZIONI_PER_LA_GARA",
    "GIORNI_DI_ATTESA",
    "GIUDIZI_PER_ESSERE_GARANTE",
    "IndiceGaranzia",
    "StatoGaranzia",
    "attende_all_avvio",
    "ci_sono_gare_da_rendere_definitive",
    "condizione_non_contestata",
    "contestatori",
    "dopo_una_contestazione",
    "e_garante",
    "fissa_all_avvio",
    "fissa_alla_conclusione",
    "gare_contestate",
    "ha_contestato",
    "momento_elo",
    "motivo_fuori_dall_elo",
    "puo_contestare",
    "rendi_definitive",
    "rendi_definitive_se_serve",
    "stato_della_gara",
]
