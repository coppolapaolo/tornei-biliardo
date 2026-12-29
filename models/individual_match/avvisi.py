"""I tratti di una sfida su cui si scelgono gli avvisi sul telefono (ADR-114).

«Non da questa sala», «non di martedì», «non per la palla 9», «non da Mario»:
ogni tratto è una coppia criterio e valore, scritta sulla notifica quando nasce
e confrontata con ciò che chi la riceve ha tolto.

Sala, giorno e disciplina valgono per le proposte aperte. Un invito diretto è
per te: lo ferma solo aver tolto chi lo manda.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from babel.dates import get_day_names
from flask_babel import get_locale

from utils.local_time import resolve_timezone_for_user_id, to_local_naive

from ..base import db
from ..location.models import BilliardHall, UserLocationAvailability
from ..notification.push_models import CriterioEsclusione
from ..notification.push_service import PushService
from ..status_enum import Discipline, MatchStatus
from ..user.models import User
from .match_models import IndividualMatch
from .proposal_models import MatchProposal, ProposalType


@dataclass(frozen=True)
class Tratto:
    """Qualcosa per cui si può non volere un avviso."""

    criterio: CriterioEsclusione
    valore: str
    nome: str


def tratti_di(proposta: MatchProposal, user_id: int) -> Dict[str, str]:
    """I tratti della proposta per chi la riceve, da scrivere sulla notifica."""
    tratti = {CriterioEsclusione.GIOCATORE.value: str(proposta.proposer_id)}
    if proposta.proposal_type != ProposalType.OPEN:
        return tratti
    inizio = to_local_naive(
        proposta.scheduled_at, resolve_timezone_for_user_id(user_id)
    )
    tratti[CriterioEsclusione.GIORNO.value] = str(inizio.weekday())
    if proposta.billiard_hall_id:
        tratti[CriterioEsclusione.SALA.value] = str(proposta.billiard_hall_id)
    if proposta.discipline:
        tratti[CriterioEsclusione.DISCIPLINA.value] = proposta.discipline
    return tratti


def scelte_sulla_proposta(proposta: MatchProposal, user_id: int) -> List[Tratto]:
    """I tratti della proposta, coi nomi da mostrare a chi li può togliere."""
    trovati = (
        trova_tratto(CriterioEsclusione(criterio), valore)
        for criterio, valore in tratti_di(proposta, user_id).items()
    )
    return [tratto for tratto in trovati if tratto is not None]


def trova_tratto(criterio: CriterioEsclusione, valore: str) -> Optional[Tratto]:
    """Il tratto col suo nome; ``None`` se non esiste o non esiste più."""
    nome = _nome(criterio, valore)
    return Tratto(criterio, valore, nome) if nome else None


def _nome(criterio: CriterioEsclusione, valore: str) -> Optional[str]:
    if criterio is CriterioEsclusione.DISCIPLINA:
        nomi = {d.value: d.display_name for d in Discipline}
        return nomi.get(valore)
    if criterio is CriterioEsclusione.GIORNO:
        giorni = get_day_names("wide", locale=get_locale() or "it")
        return {str(numero): nome for numero, nome in giorni.items()}.get(valore)
    if not (valore.isascii() and valore.isdigit()):
        return None
    if criterio is CriterioEsclusione.SALA:
        sala = BilliardHall.query.filter_by(id=int(valore)).first()
        return sala.name if sala else None
    if criterio is CriterioEsclusione.GIOCATORE:
        giocatore = User.query.filter_by(id=int(valore)).first()
        return giocatore.username if giocatore else None
    return None


def tratti_da_scegliere(user_id: int) -> Dict[str, List[Tratto]]:
    """Le scelte della pagina degli avvisi, per criterio.

    Giorni e discipline ci sono tutti; le sale sono quelle da cui può arrivare
    una proposta aperta, più quelle tolte; i giocatori solo quelli tolti.
    """
    tolti: Dict[str, Set[str]] = {}
    for criterio, valore in PushService.esclusioni(user_id):
        tolti.setdefault(criterio, set()).add(valore)
    sale = _sale_di(user_id) | tolti.get(CriterioEsclusione.SALA.value, set())
    giocatori = tolti.get(CriterioEsclusione.GIOCATORE.value, set())
    return {
        CriterioEsclusione.GIORNO.value: _con_nome(
            CriterioEsclusione.GIORNO, [str(numero) for numero in range(7)]
        ),
        CriterioEsclusione.DISCIPLINA.value: _con_nome(
            CriterioEsclusione.DISCIPLINA, [d.value for d in Discipline]
        ),
        CriterioEsclusione.SALA.value: _per_nome(
            _con_nome(CriterioEsclusione.SALA, sale)
        ),
        CriterioEsclusione.GIOCATORE.value: _per_nome(
            _con_nome(CriterioEsclusione.GIOCATORE, giocatori)
        ),
    }


def _con_nome(criterio: CriterioEsclusione, valori) -> List[Tratto]:
    trovati = (trova_tratto(criterio, valore) for valore in valori)
    return [tratto for tratto in trovati if tratto is not None]


def _per_nome(tratti: List[Tratto]) -> List[Tratto]:
    return sorted(tratti, key=lambda tratto: tratto.nome.casefold())


def _sale_di(user_id: int) -> Set[str]:
    """Le sale dove ha finito una sfida o si è detto disponibile."""
    giocate = db.session.query(IndividualMatch.billiard_hall_id).filter(
        db.or_(
            IndividualMatch.player1_id == user_id,
            IndividualMatch.player2_id == user_id,
        ),
        IndividualMatch.status.in_(MatchStatus.finished_values()),
        IndividualMatch.billiard_hall_id.isnot(None),
    )
    disponibile = db.session.query(UserLocationAvailability.billiard_hall_id).filter_by(
        user_id=user_id, is_available=True
    )
    return {str(sala_id) for (sala_id,) in giocate.union(disponibile)}
