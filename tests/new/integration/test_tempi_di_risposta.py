"""`Server-Timing` dice quanto pesa il database, e lo dice solo all'admin."""

from __future__ import annotations

import re

import pytest

from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


def test_l_amministratore_vede_quante_query_e_quanto_tempo(logged_in_client):
    client, _ = logged_in_client(role=UserRole.ADMIN)

    tempi = client.get("/admin/users", follow_redirects=True).headers["Server-Timing"]

    trovato = re.fullmatch(
        r'db;dur=([\d.]+);desc="(\d+) query", totale;dur=([\d.]+)', tempi
    )
    assert trovato, tempi
    database, query, totale = trovato.groups()
    assert int(query) > 0
    assert 0 < float(database) <= float(totale)


@pytest.mark.parametrize("ruolo", [UserRole.PLAYER, UserRole.DIRECTOR])
def test_gli_altri_no(logged_in_client, ruolo):
    client, _ = logged_in_client(role=ruolo)

    risposta = client.get("/dashboard", follow_redirects=True)

    assert risposta.status_code == 200
    assert "Server-Timing" not in risposta.headers


def test_l_anonimo_neanche(client):
    assert "Server-Timing" not in client.get("/").headers
