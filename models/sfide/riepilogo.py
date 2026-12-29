"""La pagina «Sfide»: prima quello che aspetta te, poi quello che è fissato."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, List, Optional, Union

from flask_babel import format_date
from flask_babel import gettext as _

from models.individual_match.match_models import IndividualMatch
from models.individual_match.proposal_models import MatchProposal
from models.individual_match.quick_match_service import QuickMatchService
from models.individual_match.scored_match_service import ScoredMatchService
from models.individual_match.statistics_service import (
    IndividualMatchStatisticsService,
)
from models.partite.conteggio import Esiti
from models.partite.lettura import partite_di
from models.sfide.elenco import RigaSfida, riga_di
from models.sfide.rivali import MappaRivali, mappa_dei_rivali
from models.statistiche.domanda import Domanda
from models.user.models import User

#: Con quanti avversari si parte con un tocco solo.
ABITUALI = 4
#: Quante sfide finite si ricordano in fondo alla pagina.
ULTIME = 3


@dataclass(frozen=True)
class Appuntamento:
    """Una sfida fissata, o una proposta che aspetta una risposta."""

    con: str
    quando: datetime
    giorno: date
    voce: Union[IndividualMatch, MatchProposal]

    @property
    def confermato(self) -> bool:
        return isinstance(self.voce, IndividualMatch)

    @property
    def numero(self) -> int:
        return self.giorno.day

    @property
    def settimana(self) -> str:
        """Il giorno della settimana, abbreviato: «gio»."""
        return format_date(self.giorno, "EEE")


@dataclass(frozen=True)
class Riepilogo:
    #: Gli avversari di sempre, per cominciare subito.
    abituali: List[User]
    puo_segnare: bool
    in_corso: List[IndividualMatch]
    #: Tocca a me: risultati da confermare e inviti ricevuti.
    da_confermare: List[IndividualMatch]
    inviti: List[Appuntamento]
    #: Firmate da me: manca l'avversario.
    in_attesa: List[IndividualMatch]
    in_programma: List[Appuntamento]
    proposte_aperte: List[Appuntamento]
    #: Le partite di altri due che segno io (ADR-084).
    segnate: List[IndividualMatch]
    rivali: MappaRivali
    ultime: List[RigaSfida]
    esiti: Esiti


def riepilogo_di(lettore: Any, domanda: Domanda) -> Riepilogo:
    """La pagina di ``lettore``; ``domanda`` dà il fuso e il giorno di oggi."""
    dati = IndividualMatchStatisticsService.get_user_dashboard_data(lettore.id)
    da_giocare: List[IndividualMatch] = dati["active_matches"]
    giocate: List[IndividualMatch] = dati["awaiting_matches"]
    inviate: List[MatchProposal] = dati["sent_proposals"]
    in_programma = [
        *(
            _appuntamento(sfida, _nome(sfida.get_opponent(lettore.id)), domanda)
            for sfida in da_giocare
            if not sfida.is_being_played
        ),
        *(_mia_proposta(proposta, domanda) for proposta in inviate),
    ]
    return Riepilogo(
        abituali=avversari_abituali(lettore.id),
        puo_segnare=ScoredMatchService.can_score(lettore),
        in_corso=[s for s in da_giocare if s.is_being_played],
        da_confermare=[s for s in giocate if s.awaits_decision_from(lettore.id)],
        inviti=_proposte_degli_altri(dati["received_proposals"], domanda),
        in_attesa=[s for s in giocate if not s.awaits_decision_from(lettore.id)],
        in_programma=sorted(in_programma, key=lambda a: a.quando),
        proposte_aperte=_proposte_degli_altri(dati["open_proposals"], domanda),
        segnate=dati["scored_matches"],
        rivali=mappa_dei_rivali(
            partite_di(lettore.id), domanda.giorno_di, domanda.oggi
        ),
        ultime=[
            riga_di(sfida, lettore.id, domanda)
            for sfida in dati["recent_matches"][:ULTIME]
        ],
        esiti=dati["esiti"],
    )


def avversari_abituali(user_id: int) -> List[User]:
    """Chi si sfida più spesso, fra quelli con cui si può cominciare subito."""
    frequenti = IndividualMatchStatisticsService.get_frequent_opponents(
        user_id, limit=2 * ABITUALI
    )
    return [g for g in frequenti if QuickMatchService.can_be_opponent(g)][:ABITUALI]


def _proposte_degli_altri(
    proposte: List[MatchProposal], domanda: Domanda
) -> List[Appuntamento]:
    return sorted(
        (_appuntamento(p, _nome(p.proposer), domanda) for p in proposte),
        key=lambda a: a.quando,
    )


def _mia_proposta(proposta: MatchProposal, domanda: Domanda) -> Appuntamento:
    nomi = [i.invited_user.username for i in proposta.invitations if i.invited_user]
    return _appuntamento(proposta, ", ".join(nomi) or _("Chi vuole"), domanda)


def _nome(giocatore: Optional[User]) -> str:
    return giocatore.username if giocatore else _("Avversario")


def _appuntamento(
    voce: Union[IndividualMatch, MatchProposal], con: str, domanda: Domanda
) -> Appuntamento:
    return Appuntamento(
        con=con,
        quando=voce.scheduled_at,
        giorno=domanda.giorno(voce.scheduled_at),
        voce=voce,
    )
