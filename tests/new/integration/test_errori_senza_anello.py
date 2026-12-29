"""Chi non può aprire sfide o esercizi riceve una pagina, non un anello.

I gestori 403/404 dei due blueprint riportavano sempre alla pagina iniziale
della sezione. Quando era quella pagina a essere negata, il reindirizzamento
puntava a sé stesso e il browser si fermava con «troppi reindirizzamenti»: a chi
non aveva fatto l'accesso su `/match/` e `/challenges/`, all'amministratore su
`/match/`.
"""

import pytest

from models.user.models import User


@pytest.fixture
def produzione(app, monkeypatch):
    """La matrice di visibilità (ADR-028) applicata come in produzione."""
    monkeypatch.setattr("utils.feature_flags._is_production", lambda: True)


def _entra(client, db_session, role):
    user = User(
        username=f"anello_{role}",
        email=f"anello_{role}@example.com",
        role=role,
        onboarding_completed=True,
    )
    user.set_password("Password123!")
    db_session.add(user)
    db_session.commit()
    risposta = client.post(
        "/auth/login", data={"username": user.username, "password": "Password123!"}
    )
    assert risposta.status_code == 302


@pytest.mark.parametrize(
    "url", ["/match/", "/match/matches/999999", "/challenges/", "/challenges/999999"]
)
def test_senza_accesso_pagina_non_trovata(client, db_session, produzione, url):
    risposta = client.get(url)

    assert risposta.status_code == 404
    assert "/auth/login" in risposta.get_data(as_text=True)


@pytest.mark.parametrize("url", ["/match/", "/match/quick"])
def test_amministratore_accesso_negato(client, db_session, produzione, url):
    _entra(client, db_session, "admin")

    assert client.get(url).status_code == 403


@pytest.mark.parametrize(
    "url, sezione",
    [("/match/matches/999999/tpa", "/match/"), ("/challenges/999999", "/challenges/")],
)
def test_il_giocatore_torna_alla_sezione(client, db_session, produzione, url, sezione):
    """Per chi la sezione può aprirla non cambia niente."""
    _entra(client, db_session, "player")

    risposta = client.get(url)

    assert risposta.status_code == 302
    assert risposta.headers["Location"].endswith(sezione)
    assert client.get(sezione).status_code == 200
