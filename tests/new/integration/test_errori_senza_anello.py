"""Chi non può aprire sfide o esercizi riceve una pagina, non un anello.

I gestori 403/404 dei due blueprint riportavano sempre alla pagina iniziale
della sezione. Quando era quella pagina a essere negata, il reindirizzamento
puntava a sé stesso e il browser si fermava con «troppi reindirizzamenti»: a chi
non aveva fatto l'accesso su `/match/` e `/challenges/`, all'amministratore su
`/match/`.
"""

from urllib.parse import parse_qs, urlsplit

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
    "url",
    [
        "/match/",
        "/match/matches/999999",
        "/challenges/",
        "/challenges/999999",
        "/schede/",
        "/exam/",
        "/player/statistiche",
        "/dashboard",
    ],
)
def test_senza_accesso_si_va_al_login_e_si_torna(client, db_session, produzione, url):
    risposta = client.get(url)

    assert risposta.status_code == 302
    destinazione = urlsplit(risposta.headers["Location"])
    assert destinazione.path == "/auth/login"
    assert parse_qs(destinazione.query)["next"] == [url]


@pytest.mark.parametrize(
    "url", ["/match/admin/overview", "/exam/manage", "/admin/users"]
)
def test_le_pagine_riservate_restano_non_trovate(client, db_session, produzione, url):
    risposta = client.get(url)

    assert risposta.status_code == 404


def test_un_invio_senza_accesso_non_va_al_login(client, db_session, produzione):
    """Dopo il login si tornerebbe con un GET a un indirizzo che vuole un POST."""
    assert client.post("/schede/nuova").status_code == 404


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
