"""Il riepilogo delle sfide dice il vero (2026-12-29).

Mostrava «Accetta» su proposte già accettate, rifiutate o scadute, metteva le
proposte aperte degli altri fra quelle in attesa di risposta, scriveva i
punteggi nell'ordine di chi aveva creato la sfida («hai vinto 1–5») e i
messaggi d'errore in inglese; un errore nel modulo lo svuotava.
"""

import re
import uuid
from datetime import timedelta

import pytest
from flask import g

from models import User, db
from models.base import utc_now
from models.individual_match.models import (
    IndividualMatch,
    MatchProposal,
    ProposalType,
)
from models.individual_match.services import MatchProposalService
from models.individual_match.statistics_service import (
    IndividualMatchStatisticsService,
)
from models.status_enum import Discipline, MatchStatus
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

SALA = "Sala Riepilogo"


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    with app.app_context():
        yield


def _giocatore() -> User:
    nome = f"r_{uuid.uuid4().hex[:8]}"
    user = User(username=nome, email=f"{nome}@test.com", role=UserRole.PLAYER.value)
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    return user


def _proponi(da: User, *invitati: User) -> MatchProposal:
    return MatchProposalService.create_proposal(
        proposer_id=da.id,
        proposal_type=ProposalType.DIRECT if invitati else ProposalType.OPEN,
        location=SALA,
        scheduled_at=utc_now() + timedelta(days=1),
        expires_at=utc_now() + timedelta(hours=20),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        invited_user_ids=[u.id for u in invitati],
    )


def _client(app, user):
    g.pop("_login_user", None)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return client


def _riepilogo(user):
    return IndividualMatchStatisticsService.get_user_dashboard_data(user.id)


def _ids(proposte):
    return {p.id for p in proposte}


def test_attendono_risposta_solo_gli_inviti_a_cui_si_puo_rispondere():
    io, altro = _giocatore(), _giocatore()
    aperta = _proponi(altro, io)
    accettata = _proponi(altro, io)
    rifiutata = _proponi(altro, io)
    annullata = _proponi(altro, io)
    scaduta = _proponi(altro, io)
    MatchProposalService.accept_proposal(accettata.id, io.id)
    MatchProposalService.reject_proposal(rifiutata.id, io.id)
    MatchProposalService.cancel_proposal(annullata.id, altro.id)
    scaduta.expires_at = utc_now() - timedelta(minutes=1)
    db.session.commit()

    assert _ids(_riepilogo(io)["received_proposals"]) == {aperta.id}


def test_in_attesa_restano_le_mie_finche_qualcuno_puo_rispondere():
    io, uno, due = _giocatore(), _giocatore(), _giocatore()
    un_rifiuto_su_due = _proponi(io, uno, due)
    rifiutata_da_tutti = _proponi(io, uno)
    aperta = _proponi(io)
    MatchProposalService.reject_proposal(un_rifiuto_su_due.id, uno.id)
    MatchProposalService.reject_proposal(rifiutata_da_tutti.id, uno.id)

    attese = _ids(_riepilogo(io)["sent_proposals"])

    assert attese == {un_rifiuto_su_due.id, aperta.id}


def test_chi_cerca_un_avversario_ha_nome_e_sezione_sua(app):
    io, altro = _giocatore(), _giocatore()
    aperta = _proponi(altro)

    assert aperta.id not in _ids(_riepilogo(io)["sent_proposals"])
    pagina = _client(app, io).get("/match/").get_data(as_text=True)
    sezione = pagina.split("Cercano un avversario", 1)[1]
    assert altro.username in sezione


@pytest.mark.parametrize("stato", [MatchStatus.IN_PROGRESS, None])
def test_il_mio_punteggio_viene_prima(app, stato):
    """Chi non ha creato la sfida leggeva «hai vinto 1–5»."""
    io, altro = _giocatore(), _giocatore()
    match = IndividualMatch(
        player1_id=altro.id,
        player2_id=io.id,
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        location=SALA,
        scheduled_at=utc_now(),
        started_at=utc_now(),
        player1_score=1,
        player2_score=4 if stato else 5,
        status=stato or MatchStatus.CONFIRMED_BY_BOTH,
        winner_id=None if stato else io.id,
        ended_at=None if stato else utc_now(),
    )
    db.session.add(match)
    db.session.commit()

    pagina = _client(app, io).get("/match/").get_data(as_text=True)

    mio, suo = (4, 1) if stato else (5, 1)
    assert f"{mio}–{suo}" in pagina and f"{suo}–{mio}" not in pagina


def test_accettare_una_proposta_chiusa_lo_dice_in_italiano(app):
    io, altro = _giocatore(), _giocatore()
    proposta = _proponi(altro, io)
    MatchProposalService.cancel_proposal(proposta.id, altro.id)

    risposta = _client(app, io).post(f"/match/proposals/{proposta.id}/accept", json={})

    assert risposta.status_code == 400
    assert risposta.get_json()["error"].startswith(
        "Questa proposta non si può più accettare"
    )


def _e_invitato(giocatore, pagina):
    return re.search(rf'value="{giocatore.id}" data-nome[^>]*checked', pagina)


def test_un_errore_non_svuota_il_modulo(app):
    io, altro = _giocatore(), _giocatore()

    pagina = (
        _client(app, io)
        .post(
            "/match/proposals/create",
            data={
                "proposal_type": "direct",
                "invited_user_ids": [altro.id],
                "scheduled_at": "2020-01-01T21:00",
                "location": SALA,
                "discipline": Discipline.TEN_BALL.value,
                "distance": "7",
                "description": "Porto io le bilie",
            },
        )
        .get_data(as_text=True)
    )

    assert "Non è possibile programmare una sfida nel passato" in pagina
    assert f'value="{SALA}"' in pagina
    assert re.search(rf'value="{Discipline.TEN_BALL.value}"[^>]*checked', pagina)
    assert 'name="distance" value="7"' in pagina
    assert "Porto io le bilie</textarea>" in pagina
    assert _e_invitato(altro, pagina)


def test_la_rivincita_non_propone_una_data_passata(app):
    """«Adesso» in UTC era nel passato per chi legge in Italia."""
    io, altro = _giocatore(), _giocatore()
    match = IndividualMatch(
        player1_id=io.id,
        player2_id=altro.id,
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        location=SALA,
        scheduled_at=utc_now(),
        player1_score=5,
        player2_score=1,
        status=MatchStatus.CONFIRMED_BY_BOTH,
        winner_id=io.id,
    )
    db.session.add(match)
    db.session.commit()

    client = _client(app, io)
    risposta = client.get(f"/match/matches/{match.id}/rematch")

    assert "scheduled_at" not in risposta.location
    modulo = client.get(risposta.location).get_data(as_text=True)
    assert _e_invitato(altro, modulo)
