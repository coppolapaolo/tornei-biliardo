"""Una prova rispedita è la stessa prova (ADR-110)."""

from datetime import timedelta

import pytest

from models import Challenge, User, db
from models.base import utc_now
from models.challenge.models import ChallengeAttempt
from models.user.role_enum import UserRole


@pytest.fixture
def giocatore(client):
    user = User(
        username="senza_rete",
        email="senza_rete@example.com",
        role=UserRole.PLAYER.value,
    )
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return user.id


@pytest.fixture
def esercizio(giocatore):
    challenge = Challenge(
        title="Spot shot",
        description="Dieci tiri",
        image_path="/static/uploads/challenges/x.png",
        created_by_id=giocatore,
        is_active=True,
        max_score=10,
    )
    db.session.add(challenge)
    db.session.commit()
    return challenge.id


def _registra(client, esercizio, **campi):
    return client.post(f"/challenges/{esercizio}/train", json=campi)


def _prove(giocatore):
    db.session.expire_all()
    return (
        ChallengeAttempt.query.filter_by(user_id=giocatore)
        .order_by(ChallengeAttempt.attempted_at)
        .all()
    )


def test_rispedita_con_la_stessa_chiave_non_si_raddoppia(client, giocatore, esercizio):
    for _volta in range(2):
        risposta = _registra(client, esercizio, score=6, client_key="k-1")
        assert risposta.get_json()["success"] is True
        assert risposta.get_json()["attempts_count"] == 1

    assert [p.score for p in _prove(giocatore)] == [6]


def test_due_prove_uguali_con_chiavi_diverse_sono_due(client, giocatore, esercizio):
    _registra(client, esercizio, score=6, client_key="k-1")
    _registra(client, esercizio, score=6, client_key="k-2")

    assert len(_prove(giocatore)) == 2


def test_la_prova_porta_l_ora_in_cui_e_stata_giocata(client, giocatore, esercizio):
    _registra(client, esercizio, score=6, client_key="k-1", age_ms=600_000)

    (prova,) = _prove(giocatore)
    fa = utc_now() - prova.attempted_at
    assert timedelta(minutes=10) <= fa < timedelta(minutes=11)


@pytest.mark.parametrize(
    "eta_ms, giorni", [(-5_000_000, 0), (400 * 24 * 3600 * 1000, 30)]
)
def test_l_eta_resta_fra_adesso_e_trenta_giorni(
    client, giocatore, esercizio, eta_ms, giorni
):
    _registra(client, esercizio, score=6, client_key="k-1", age_ms=eta_ms)

    (prova,) = _prove(giocatore)
    assert (utc_now() - prova.attempted_at).days == giorni


def test_annullare_con_la_chiave_toglie_quella_e_non_l_ultima(
    client, giocatore, esercizio
):
    _registra(client, esercizio, score=3, client_key="k-1")
    _registra(client, esercizio, score=9, client_key="k-2")

    risposta = client.post(
        f"/challenges/{esercizio}/train/undo", json={"client_key": "k-1"}
    )

    assert risposta.get_json()["success"] is True
    assert [p.score for p in _prove(giocatore)] == [9]


def test_annullare_una_prova_mai_arrivata_riesce_e_non_tocca_le_altre(
    client, giocatore, esercizio
):
    _registra(client, esercizio, score=9, client_key="k-2")

    risposta = client.post(
        f"/challenges/{esercizio}/train/undo", json={"client_key": "mai-vista"}
    )

    assert risposta.get_json()["success"] is True
    assert len(_prove(giocatore)) == 1


def test_un_esercizio_ritirato_risponde_un_no_leggibile(client, giocatore, esercizio):
    db.session.get(Challenge, esercizio).is_active = False
    db.session.commit()

    risposta = _registra(client, esercizio, score=6, client_key="k-1")

    assert risposta.status_code == 400
    assert risposta.get_json()["success"] is False
