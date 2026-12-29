"""Chi viene avvisato di una proposta di sfida aperta.

SPECIFICHE.md, «Proposta aperta di match individuale»: «Tutti i giocatori che
hanno già giocato almeno una volta in quel luogo e quelli che hanno impostato
nel loro profilo la disponibilità a giocare in quel luogo, ricevono la
notifica». Fino al 2026-12-25, se la sala era fra quelle registrate, l'avviso
arrivava solo ai secondi: la sala decideva quale dei due gruppi cercare.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from models.base import db, utc_now
from models.individual_match.availability_service import AvailabilityService
from models.individual_match.models import IndividualMatch
from models.individual_match.proposal_service import ProposalService
from models.location.models import BilliardHall
from models.notification.models import Notification, NotificationType
from models.status_enum import Discipline, MatchStatus


@pytest.fixture
def sala(db_session) -> BilliardHall:
    sala = BilliardHall(name=f"Sala {uuid.uuid4().hex[:8]}", city="Udine")
    db_session.add(sala)
    db_session.commit()
    return sala


def _sfida(giocatori, *, sala=None, luogo=None, stato=MatchStatus.CONFIRMED_BY_BOTH):
    db.session.add(
        IndividualMatch(
            player1_id=giocatori[0].id,
            player2_id=giocatori[1].id,
            billiard_hall_id=sala.id if sala else None,
            location=luogo,
            scheduled_at=utc_now() - timedelta(days=7),
            status=stato.value,
            distance=5,
        )
    )
    db.session.commit()


def _disponibile(giocatore, sala):
    AvailabilityService.set_venue_availability(giocatore.id, sala.id)


def _avvisati(proponente, *, sala=None, luogo=None) -> list[int]:
    """Gli avvisati dalla proposta, uno per notifica: i doppioni si vedono."""
    proposta = ProposalService.create_open_proposal(
        proposer_id=proponente.id,
        location=luogo or (sala.name if sala else ""),
        billiard_hall_id=sala.id if sala else None,
        scheduled_at=utc_now() + timedelta(days=1),
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
    )
    notifiche = Notification.query.filter_by(
        notification_type=NotificationType.MATCH_OPEN_PROPOSAL,
        action_url=f"/match/proposals/{proposta.id}",
    ).all()
    return sorted(n.user_id for n in notifiche)


@pytest.mark.unit
def test_nella_sala_registrata_si_avvisa_chi_ci_ha_giocato_e_chi_e_disponibile(
    sala, isolated_players
):
    proponente, disponibile, giocato_a, giocato_b, estraneo = isolated_players[:5]
    _disponibile(disponibile, sala)
    _sfida((giocato_a, giocato_b), sala=sala)

    avvisati = _avvisati(proponente, sala=sala)

    assert avvisati == sorted([disponibile.id, giocato_a.id, giocato_b.id])
    assert estraneo.id not in avvisati


@pytest.mark.unit
def test_chi_e_disponibile_e_ci_ha_giocato_riceve_un_avviso_solo(
    sala, isolated_players
):
    proponente, assiduo = isolated_players[:2]
    _disponibile(assiduo, sala)
    _sfida((assiduo, proponente), sala=sala)
    _sfida((proponente, assiduo), sala=sala)

    assert _avvisati(proponente, sala=sala) == [assiduo.id]


@pytest.mark.unit
def test_vale_anche_la_sfida_che_della_sala_ha_solo_il_nome(sala, isolated_players):
    """Le sfide più vecchie della colonna `billiard_hall_id`."""
    proponente, avversario = isolated_players[:2]
    _sfida((proponente, avversario), luogo=sala.name)

    assert _avvisati(proponente, sala=sala) == [avversario.id]


@pytest.mark.unit
@pytest.mark.parametrize("stato", [MatchStatus.CANCELLED, MatchStatus.SCHEDULED])
def test_una_sfida_mai_giocata_non_conta(sala, isolated_players, stato):
    proponente, avversario = isolated_players[:2]
    _sfida((proponente, avversario), sala=sala, stato=stato)

    assert _avvisati(proponente, sala=sala) == []


@pytest.mark.unit
def test_nel_luogo_scritto_a_mano_si_avvisa_chi_ci_ha_giocato(isolated_players):
    proponente, avversario = isolated_players[:2]
    luogo = f"Bar {uuid.uuid4().hex[:8]}"
    _sfida((proponente, avversario), luogo=luogo)

    assert _avvisati(proponente, luogo=luogo) == [avversario.id]


@pytest.mark.unit
def test_senza_luogo_non_si_avvisa_nessuno(isolated_players):
    """Una sfida senza luogo non è «giocata nello stesso posto»."""
    proponente, avversario = isolated_players[:2]
    _sfida((proponente, avversario))

    assert _avvisati(proponente) == []
