"""La pagina «Proposte»: chi aspetta te, chi cerca, chi aspetti tu, le chiuse."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from models.individual_match.proposal_models import MatchProposal
from models.individual_match.proposal_service import ProposalService
from models.sfide.appuntamento import (
    Appuntamento,
    di_una_proposta,
    in_ordine_di_data,
)
from models.statistiche.domanda import Domanda


@dataclass(frozen=True)
class Proposte:
    inviti: List[Appuntamento]
    aperte: List[Appuntamento]
    mie: List[Appuntamento]
    #: Quelle a cui non risponde più nessuno, dalla più recente.
    chiuse: List[Appuntamento]


def proposte_di(domanda: Domanda) -> Proposte:
    dati = ProposalService.get_user_proposals(domanda.user_id)
    ricevute = dati["received_proposals"]
    inviate = dati["sent_proposals"]

    def date(proposte: List[MatchProposal]) -> List[Appuntamento]:
        return in_ordine_di_data(di_una_proposta(p, domanda) for p in proposte)

    inviti = [p for p in ricevute if p.can_be_accepted_by(domanda.user_id)]
    mie = [p for p in inviate if p.is_waiting_for_an_answer]
    chiuse = [p for p in [*ricevute, *inviate] if p not in inviti and p not in mie]
    return Proposte(
        inviti=date(inviti),
        aperte=date(dati["open_proposals"]),
        mie=date(mie),
        chiuse=date(chiuse)[::-1],
    )
