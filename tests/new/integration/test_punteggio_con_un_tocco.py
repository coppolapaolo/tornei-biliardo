"""Il punteggio di una prova si registra toccando il numero.

Comporre un 8 costava nove tocchi, e la cifra ripartiva da zero a ogni prova.
Fin dove i numeri stanno sullo schermo si toccano; oltre, o senza un massimo,
restano meno · cifra · più, con la cifra che si può anche scrivere.
"""

import pytest

from models import Challenge, User, db
from models.challenge.models import ChallengeAttempt
from models.challenge.recording import MAX_SCORE_KEYS, score_keys
from models.user.role_enum import UserRole


@pytest.mark.parametrize("massimo", [None, 0, MAX_SCORE_KEYS + 1])
def test_senza_un_massimo_piccolo_non_ci_sono_tasti(massimo):
    assert list(score_keys(massimo)) == []


@pytest.mark.parametrize("massimo", [1, 10, MAX_SCORE_KEYS])
def test_i_tasti_vanno_da_zero_al_massimo(massimo):
    assert list(score_keys(massimo)) == list(range(massimo + 1))


@pytest.fixture
def giocatore(client):
    user = User(
        username="un_tocco",
        email="un_tocco@example.com",
        role=UserRole.PLAYER.value,
    )
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return user.id


def _pagina(client, giocatore, **campi):
    challenge = Challenge(
        title="Spot shot",
        description="Dieci tiri",
        image_path="/static/uploads/challenges/x.png",
        created_by_id=giocatore,
        is_active=True,
        **campi,
    )
    db.session.add(challenge)
    db.session.commit()
    html = client.get(f"/challenges/{challenge.id}/train").get_data(as_text=True)
    return challenge.id, html


def test_i_numeri_stanno_in_pagina_e_sul_tabellone(client, giocatore):
    challenge_id, html = _pagina(client, giocatore, max_score=10)

    assert html.count('data-score="10"') == 2
    assert 'data-score="11"' not in html
    assert "data-score-step" not in html

    risposta = client.post(f"/challenges/{challenge_id}/train", json={"score": 8})
    assert risposta.get_json()["success"] is True
    prova = ChallengeAttempt.query.filter_by(challenge_id=challenge_id).one()
    assert prova.score == 8


@pytest.mark.parametrize("massimo", [None, 100])
def test_senza_tasti_la_cifra_si_compone_o_si_scrive(client, giocatore, massimo):
    _, html = _pagina(client, giocatore, max_score=massimo)

    assert "data-score-step" in html
    assert 'data-score="0"' not in html
    assert '<input class="c7-exam-pad__v"' in html


def test_superato_o_no_resta_com_era(client, giocatore):
    _, html = _pagina(client, giocatore, pass_fail_only=True, max_score=10)

    assert "data-outcome" in html
    assert 'data-score="0"' not in html
