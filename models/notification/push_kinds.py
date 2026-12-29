"""I gruppi in cui si scelgono gli avvisi sul telefono (ADR-114).

Ogni notifica dell'app va anche sul telefono. Ogni gruppo è una voce che la
persona accende o spegne nella pagina «Avvisi sul telefono». Un tipo di notifica
che nessuno mette in un gruppo finisce in «Tutto il resto»: arriva lo stesso.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from flask_babel import lazy_gettext as _l
from flask_babel.speaklater import LazyString

from .models import NotificationType

UN_GIORNO = 24 * 3600


@dataclass(frozen=True)
class GruppoAvvisi:
    """Una voce della pagina degli avvisi, con le notifiche che comprende."""

    chiave: str
    sezione: LazyString
    titolo: LazyString
    descrizione: LazyString
    tipi: Tuple[NotificationType, ...]
    #: Per quanto il servizio di push tiene il messaggio se il telefono è
    #: spento. Oltre, l'avviso non serve più e non arriva.
    valido_per_secondi: int = UN_GIORNO


_SFIDE = _l("Sfide")
_GARE = _l("Gare")
_ALTRO = _l("Allenamento e altro")

_SCELTI: Tuple[GruppoAvvisi, ...] = (
    GruppoAvvisi(
        chiave="inviti",
        sezione=_SFIDE,
        titolo=_l("Inviti a una sfida"),
        descrizione=_l("Qualcuno vuole giocare proprio con te."),
        tipi=(NotificationType.MATCH_PROPOSAL,),
    ),
    GruppoAvvisi(
        chiave="aperte",
        sezione=_SFIDE,
        titolo=_l("Proposte aperte a tutti"),
        descrizione=_l(
            "Qualcuno cerca un avversario in una sala dove hai giocato o dove "
            "ti sei detto disponibile."
        ),
        tipi=(NotificationType.MATCH_OPEN_PROPOSAL,),
    ),
    GruppoAvvisi(
        chiave="risposte",
        sezione=_SFIDE,
        titolo=_l("Risposte e annullamenti"),
        descrizione=_l("Una proposta accettata, rifiutata o scaduta, una sfida tolta."),
        tipi=(
            NotificationType.MATCH_ACCEPTED,
            NotificationType.MATCH_DECLINED,
            NotificationType.MATCH_CANCELLED,
        ),
    ),
    GruppoAvvisi(
        chiave="promemoria",
        sezione=_SFIDE,
        titolo=_l("Promemoria"),
        descrizione=_l("Due o tre ore prima di una sfida fissata."),
        tipi=(NotificationType.MATCH_REMINDER,),
        valido_per_secondi=2 * 3600,
    ),
    GruppoAvvisi(
        chiave="risultati",
        sezione=_SFIDE,
        titolo=_l("Risultati da confermare"),
        descrizione=_l("Il tuo avversario ha firmato e aspetta te."),
        tipi=(NotificationType.MATCH_RESULT_TO_CONFIRM,),
    ),
    GruppoAvvisi(
        chiave="turni",
        sezione=_GARE,
        titolo=_l("Il tuo turno"),
        descrizione=_l("Durante la gara: contro chi giochi e a che tavolo."),
        tipi=(NotificationType.TURNO_DI_GARA,),
        # Un tavolo di due ore fa manda nel posto sbagliato.
        valido_per_secondi=3600,
    ),
    GruppoAvvisi(
        chiave="gare",
        sezione=_GARE,
        titolo=_l("Le tue gare"),
        descrizione=_l("Iscrizioni, cambi di data o di sala, risultati corretti."),
        tipi=(
            NotificationType.TOURNAMENT_INVITATION,
            NotificationType.TOURNAMENT_REGISTRATION,
            NotificationType.TOURNAMENT_STARTING,
            NotificationType.TOURNAMENT_RESULTS,
            NotificationType.GARA_MODIFICATA,
            NotificationType.GARA_CONTESTATA,
            NotificationType.TAVOLO_DA_SISTEMARE,
        ),
    ),
    GruppoAvvisi(
        chiave="playoff",
        sezione=_GARE,
        titolo=_l("Inviti ai playoff"),
        descrizione=_l("Ti sei qualificato e devi dire se ci sei."),
        tipi=(
            NotificationType.PLAYOFF_INVITATION,
            NotificationType.PLAYOFF_DEADLINE,
        ),
    ),
    GruppoAvvisi(
        chiave="giudizi",
        sezione=_GARE,
        titolo=_l("Gare da giudicare"),
        descrizione=_l("A gara conclusa, il voto a com'è andata."),
        tipi=(NotificationType.GARA_DA_GIUDICARE,),
    ),
    GruppoAvvisi(
        chiave="vicine",
        sezione=_GARE,
        titolo=_l("Gare vicino a te"),
        descrizione=_l("Le gare nella tua zona e le richieste di chi vuole giocare."),
        tipi=(
            NotificationType.DEMAND_THRESHOLD_REACHED,
            NotificationType.DEMAND_GARA_NEARBY,
            NotificationType.DEMAND_ZONE_NO_DIRECTOR,
            NotificationType.DEMAND_ZONE_ORGANIZE,
            NotificationType.DEMAND_SIGNAL_EXPIRING,
        ),
    ),
    GruppoAvvisi(
        chiave="amici",
        sezione=_ALTRO,
        titolo=_l("Amici"),
        descrizione=_l("Una richiesta di amicizia, o la risposta alla tua."),
        tipi=(
            NotificationType.AMICIZIA_CHIESTA,
            NotificationType.AMICIZIA_ACCETTATA,
        ),
    ),
    GruppoAvvisi(
        chiave="schede",
        sezione=_ALTRO,
        titolo=_l("Schede di allenamento"),
        descrizione=_l("Quello che succede fra te e i tuoi istruttori o allievi."),
        tipi=(
            NotificationType.CHALLENGE_ASSIGNED,
            NotificationType.SHEET_SHARED,
            NotificationType.SHEET_READER_LEFT,
            NotificationType.SHEET_PROPOSED,
            NotificationType.SHEET_ANSWERED,
            NotificationType.SHEET_LEVEL_PASSED,
        ),
    ),
    GruppoAvvisi(
        chiave="esami",
        sezione=_ALTRO,
        titolo=_l("Esami"),
        descrizione=_l("Richieste, appuntamenti ed esiti."),
        tipi=(
            NotificationType.EXAM_AVAILABLE,
            NotificationType.EXAM_REQUEST_RECEIVED,
            NotificationType.EXAM_TIME_PROPOSED,
            NotificationType.EXAM_REQUEST_ACCEPTED,
            NotificationType.EXAM_REQUEST_CLOSED,
            NotificationType.EXAM_SESSION_OPENED,
            NotificationType.EXAM_CERTIFIED,
        ),
    ),
)

_TIPI_SCELTI = {tipo for gruppo in _SCELTI for tipo in gruppo.tipi}

GRUPPI: Tuple[GruppoAvvisi, ...] = (
    *_SCELTI,
    GruppoAvvisi(
        chiave="resto",
        sezione=_ALTRO,
        titolo=_l("Tutto il resto"),
        descrizione=_l("Ruoli, account, segnalazioni e messaggi del sito."),
        tipi=tuple(t for t in NotificationType if t not in _TIPI_SCELTI),
    ),
)

_GRUPPO_DEL_TIPO = {tipo: gruppo for gruppo in GRUPPI for tipo in gruppo.tipi}


def gruppo_di(tipo: NotificationType) -> GruppoAvvisi:
    """Il gruppo in cui si sceglie se ricevere questo tipo di notifica."""
    return _GRUPPO_DEL_TIPO[tipo]
