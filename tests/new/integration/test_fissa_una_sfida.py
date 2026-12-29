"""«Fissa una sfida»: chi si può invitare, quando, e da quali valori si parte."""

import json
import re
import uuid
from datetime import datetime, timedelta

import pytest
from flask import g

from models.base import db, utc_now
from models.individual_match.models import IndividualMatch, MatchProposal, ProposalType
from models.individual_match.proposal_service import scadenza_della_proposta
from models.location.models import BilliardHall, UserLocationAvailability
from models.sfide.proporre import _quando_proposto, giorni_dichiarati
from models.status_enum import Discipline, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

LUNEDI, GIOVEDI = 1, 4


def _giocatore(ruolo=UserRole.PLAYER, **altro):
    nome = f"fissa{uuid.uuid4().hex[:8]}"
    giocatore = User(
        username=nome, email=f"{nome}@test.local", role=ruolo.value, **altro
    )
    giocatore.set_password("test123")
    db.session.add(giocatore)
    db.session.commit()
    return giocatore


def _client(app, utente):
    g.pop("_login_user", None)
    client = app.test_client()
    with client.session_transaction() as sessione:
        sessione["_user_id"] = utente.get_id()
        sessione["_fresh"] = True
    return client


def _disponibile(giocatore, giorni):
    sala = BilliardHall(name=f"Sala {uuid.uuid4().hex[:6]}", city="Udine")
    db.session.add(sala)
    db.session.flush()
    db.session.add(
        UserLocationAvailability(
            user_id=giocatore.id,
            billiard_hall_id=sala.id,
            available_days=json.dumps(giorni) if giorni else None,
        )
    )
    db.session.commit()


def _giocata(io, altro, **come):
    db.session.add(
        IndividualMatch(
            player1_id=io.id,
            player2_id=altro.id,
            scheduled_at=utc_now() - timedelta(days=1),
            status=MatchStatus.CONFIRMED_BY_BOTH,
            player1_score=7,
            player2_score=3,
            winner_id=io.id,
            **come,
        )
    )
    db.session.commit()


def _proponi(app, io, **campi):
    modulo = {
        "proposal_type": "direct",
        "scheduled_at": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
        "location": "Sala nuova",
        **campi,
    }
    return _client(app, io).post("/match/proposals/create", data=modulo)


def test_il_modulo_parte_da_come_si_e_giocato_l_ultima_volta(app):
    io, altro = _giocatore(), _giocatore()
    _giocata(io, altro, discipline=Discipline.TEN_BALL.value, distance=7, location="Q")

    pagina = _client(app, io).get("/match/proposals/create").get_data(as_text=True)

    assert re.search(rf'value="{Discipline.TEN_BALL.value}"[^>]*checked', pagina)
    assert 'name="distance" value="7"' in pagina
    assert f'data-nome="{altro.username}"' in pagina


def test_si_invita_chiunque_sia_registrato(app):
    """SPECIFICHE.md, «Proposta con invito»: anche chi non si è mai sfidato."""
    io, mai_visto = _giocatore(), _giocatore()

    trovati = (
        _client(app, io).get(f"/match/players/search?q={mai_visto.username}").get_json()
    )
    assert [t["id"] for t in trovati] == [mai_visto.id]

    assert _proponi(app, io, invited_user_ids=[mai_visto.id]).status_code == 302
    proposta = MatchProposal.query.filter_by(proposer_id=io.id).one()
    assert [i.invited_user_id for i in proposta.invitations] == [mai_visto.id]


def test_la_ricerca_per_una_proposta_salta_chi_non_puo_rispondere(app):
    io = _giocatore()
    prefisso = f"zq{uuid.uuid4().hex[:6]}"
    for ruolo, altro in (
        (UserRole.ADMIN, {}),
        (UserRole.PLAYER, {"is_placeholder": True}),
        (UserRole.PLAYER, {}),
    ):
        _giocatore(ruolo, **altro).username = f"{prefisso}{len(altro)}{ruolo.value}"
    db.session.commit()

    trovati = _client(app, io).get(f"/match/players/search?q={prefisso}").get_json()

    assert [t["username"] for t in trovati] == [f"{prefisso}0player"]


def test_la_spunta_chiunque_vale_piu_del_campo_nascosto(app):
    io = _giocatore()

    _proponi(app, io, proposal_type=["open", "direct"])

    proposta = MatchProposal.query.filter_by(proposer_id=io.id).one()
    assert proposta.proposal_type == ProposalType.OPEN


def test_i_set_si_leggono_dalle_tessere(app):
    io, altro = _giocatore(), _giocatore()

    _proponi(
        app,
        io,
        invited_user_ids=[altro.id],
        match_format="multi",
        distance="4",
        match_distance="2",
    )

    proposta = MatchProposal.query.filter_by(proposer_id=io.id).one()
    assert (proposta.is_multi_set, proposta.distance, proposta.match_distance) == (
        True,
        4,
        2,
    )


def test_i_giorni_dichiarati_si_sommano_fra_le_sale(app):
    due_sale, sempre, mai = _giocatore(), _giocatore(), _giocatore()
    _disponibile(due_sale, [LUNEDI])
    _disponibile(due_sale, [GIOVEDI])
    _disponibile(sempre, [])

    giorni = giorni_dichiarati([due_sale.id, sempre.id, mai.id])

    assert giorni[due_sale.id] == {LUNEDI, GIOVEDI}
    assert giorni[sempre.id] == set(range(7))
    assert giorni[mai.id] == frozenset()


@pytest.mark.parametrize("ora, giorno", [(18, 29), (18.5, 29), (19, 30), (23, 30)])
def test_si_propone_stasera_solo_se_c_e_il_tempo_di_rispondere(ora, giorno):
    adesso = datetime(2026, 12, 29) + timedelta(hours=ora)

    assert _quando_proposto(adesso) == datetime(2026, 12, giorno, 20, 30)


def test_una_proposta_non_nasce_scaduta(app):
    fra_mezz_ora = utc_now() + timedelta(minutes=30)
    fra_due_giorni = utc_now() + timedelta(days=2)

    assert scadenza_della_proposta(fra_mezz_ora, 1) == fra_mezz_ora
    assert scadenza_della_proposta(fra_due_giorni, 6) == fra_due_giorni - timedelta(
        hours=6
    )
