"""Dalle pagine: prendere una sala, chiederla, passarla, correggerla (ADR-102)."""

from __future__ import annotations

import uuid

import pytest

from models import BilliardHall, User
from models.base import db
from models.location import gestione
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


def _utente(nome: str, role=UserRole.PLAYER.value) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(username=f"{nome}_{sigla}", email=f"{nome}_{sigla}@test.com", role=role)
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


@pytest.fixture
def sala(db_session) -> BilliardHall:
    s = BilliardHall(
        name=f"Sala {uuid.uuid4().hex[:6]}", city="Udine", number_of_tables=4
    )
    db.session.add(s)
    db.session.commit()
    return s


@pytest.fixture
def entra(client):
    def _entra(utente: User):
        with client.session_transaction() as sess:
            sess.clear()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client

    return _entra


def _pagina(client, sala) -> str:
    risposta = client.get(f"/admin/venues/{sala.id}")
    assert risposta.status_code == 200
    return risposta.get_data(as_text=True)


def test_dal_prenderla_al_passarla(entra, sala):
    anna, bruno = _utente("anna"), _utente("bruno")

    c = entra(anna)
    assert "Gestisco io questa sala" in _pagina(c, sala)
    c.post("/player/request_venue_manager", data={"venue_id": sala.id})
    assert gestione.gestore_di(sala.id).id == anna.id
    assert "Non la gestisco più" in _pagina(c, sala)

    c = entra(bruno)
    pagina = _pagina(c, sala)
    assert "Chiedi di gestirla" in pagina and "Gestisco io" not in pagina
    c.post(
        "/player/request_venue_manager", data={"venue_id": sala.id, "notes": "è mia"}
    )
    assert "Annulla la richiesta" in _pagina(c, sala)
    richiesta = gestione.richiesta_in_attesa_di(bruno.id, sala.id)
    risposta = f"/admin/manager-requests/{richiesta.id}/process"

    # Non può rispondersi da solo.
    c.post(risposta, data={"action": "approve"})
    assert gestione.gestore_di(sala.id).id == anna.id

    c = entra(anna)
    pagina = _pagina(c, sala)
    assert "Passa la sala" in pagina and "è mia" in pagina
    assert c.post(risposta, data={"action": "forse"}).status_code == 400
    c.post(risposta, data={"action": "approve"})
    assert gestione.gestore_di(sala.id).id == bruno.id


def test_il_gestore_la_lascia_gli_altri_no(entra, sala):
    anna, bruno = _utente("anna"), _utente("bruno")
    gestione.chiedi_gestione(anna.id, sala.id)
    togli = f"/admin/venues/{sala.id}/revoke-manager"

    assert entra(bruno).post(togli).status_code in (302, 403)
    assert gestione.gestore_di(sala.id).id == anna.id
    entra(anna).post(togli)
    assert gestione.gestore_di(sala.id) is None


def test_la_storia_intera_la_vede_chi_cura_la_scheda(entra, sala):
    anna, bruno = _utente("anna"), _utente("bruno")
    gestione.chiedi_gestione(anna.id, sala.id)
    c = entra(anna)
    modifica = f"/admin/venues/{sala.id}/edit"
    c.post(modifica, data={"name": sala.name, "phone": "0432 111"})
    c.post(modifica, data={"name": sala.name, "phone": ""})

    db.session.refresh(sala)
    assert sala.phone is None
    assert sala.number_of_tables == 4  # non era nel modulo
    assert "0432 111" in _pagina(c, sala)

    altri = _pagina(entra(bruno), sala)
    assert "0432 111" not in altri
    assert "Scheda aggiornata il" in altri and anna.username in altri


@pytest.mark.parametrize("campi", [{"name": " "}, {"latitude": "46,x"}])
def test_un_valore_sbagliato_non_cambia_niente(entra, sala, campi):
    admin = _utente("admin", UserRole.ADMIN.value)
    nome = sala.name
    risposta = entra(admin).post(
        f"/admin/venues/{sala.id}/edit", data={"phone": "1", **campi}
    )
    assert risposta.status_code == 200
    db.session.refresh(sala)
    assert (sala.name, sala.phone) == (nome, None)


def test_le_pagine_con_gli_elenchi(entra, sala):
    anna, bruno = _utente("anna"), _utente("bruno")
    gestione.chiedi_gestione(anna.id, sala.id)
    gestione.chiedi_gestione(bruno.id, sala.id, "è mia")

    c = entra(bruno)
    assert sala.name in c.get("/admin/venues").get_data(as_text=True)
    assert sala.name in c.get("/player/my_venue_requests").get_data(as_text=True)

    c = entra(_utente("admin", UserRole.ADMIN.value))
    for indirizzo in ("/admin/venues", "/admin/manager-requests"):
        assert bruno.username in c.get(indirizzo).get_data(as_text=True)
    assert "Togli il gestore" in _pagina(c, sala)
