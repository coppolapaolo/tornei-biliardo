"""Una data con qualcuno: la sfida fissata, o la proposta che aspetta."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, List, Optional, Union

from flask_babel import format_date
from flask_babel import gettext as _

from models.individual_match.match_models import IndividualMatch
from models.individual_match.proposal_models import MatchProposal
from models.statistiche.domanda import Domanda
from models.user.models import User


@dataclass(frozen=True)
class Appuntamento:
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


def di_una_sfida(sfida: IndividualMatch, domanda: Domanda) -> Appuntamento:
    return _appuntamento(sfida, _nome(sfida.get_opponent(domanda.user_id)), domanda)


def di_una_proposta(proposta: MatchProposal, domanda: Domanda) -> Appuntamento:
    """Con chi ha proposto o, se la proposta è mia, con chi ho invitato."""
    if proposta.proposer_id != domanda.user_id:
        return _appuntamento(proposta, _nome(proposta.proposer), domanda)
    nomi = [i.invited_user.username for i in proposta.invitations if i.invited_user]
    return _appuntamento(proposta, ", ".join(nomi) or _("Chi vuole"), domanda)


def in_ordine_di_data(appuntamenti: Iterable[Appuntamento]) -> List[Appuntamento]:
    return sorted(appuntamenti, key=lambda a: a.quando)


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
