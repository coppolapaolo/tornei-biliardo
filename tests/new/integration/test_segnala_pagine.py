"""Le pagine di «Segnala»: il modulo, l'avviso, l'elenco (ADR-109)."""

from __future__ import annotations

import uuid

import pytest

from models import BilliardHall, User
from models.base import db
from models.challenge.models import Challenge
from models.segnalazione import service
from models.segnalazione.models import Motivo, SegnalazioneContenuto, TipoContenuto
from models.segnalazione.visibilita import e_nascosto
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


def _utente(role=UserRole.PLAYER.value) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(
        username=f"pag_{sigla}",
        email=f"pag_{sigla}@test.com",
        role=role,
        is_verified=True,
    )
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _entra(client, user: User) -> None:
    with client.session_transaction() as sess:
        sess.clear()
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True


def _pagina(client, url) -> str:
    risposta = client.get(url)
    assert risposta.status_code == 200, url
    return risposta.get_data(as_text=True)


@pytest.fixture
def autore(db_session) -> User:
    return _utente()


@pytest.fixture
def sala(db_session, autore) -> BilliardHall:
    s = BilliardHall(
        name=f"Sala {uuid.uuid4().hex[:6]}", city="Udine", added_by_id=autore.id
    )
    db.session.add(s)
    db.session.commit()
    return s


def _nascondi(tipo, contenuto_id) -> list[User]:
    persone = [_utente() for _ in range(3)]
    for chi in persone:
        service.segnala(tipo, contenuto_id, Motivo.OFFENSIVO.value, chi, "brutta foto")
    return persone


def test_dalla_sala_si_arriva_al_modulo_e_si_segnala(client, sala):
    chi = _utente()
    _entra(client, chi)
    assert f"/segnala/sala/{sala.id}" in _pagina(client, f"/admin/venues/{sala.id}")

    html = _pagina(client, f"/segnala/sala/{sala.id}")
    assert "dati_sbagliati" in html and "non_esiste" in html
    client.post(f"/segnala/sala/{sala.id}", data={"motivo": "non_esiste"})

    riga = SegnalazioneContenuto.query.one()
    assert (riga.user_id, riga.motivo) == (chi.id, "non_esiste")


def test_senza_account_solo_illegale(client, sala):
    html = _pagina(client, f"/segnala/sala/{sala.id}")
    assert "illegale" in html and "non_esiste" not in html

    client.post(f"/segnala/sala/{sala.id}", data={"motivo": "non_esiste"})
    assert SegnalazioneContenuto.query.count() == 0
    client.post(f"/segnala/sala/{sala.id}", data={"motivo": "illegale", "testo": "x"})
    assert SegnalazioneContenuto.query.one().user_id is None


def test_chi_la_cura_legge_i_motivi_e_non_i_nomi(client, sala, autore):
    persone = _nascondi(TipoContenuto.SALA, sala.id)
    _entra(client, autore)
    avviso = f"/segnala/sala/{sala.id}/avviso"

    assert avviso in _pagina(client, f"/admin/venues/{sala.id}")
    html = _pagina(client, avviso)
    assert "brutta foto" in html
    # Il resto della pagina, in sviluppo, elenca gli utenti per l'accesso rapido.
    motivi = html.split("Che cosa dicono")[1].split("Correggi")[0]
    assert not any(p.username in motivi for p in persone)

    client.post(f"/segnala/sala/{sala.id}/a-posto")
    assert not e_nascosto(TipoContenuto.SALA, sala.id)


def test_l_avviso_e_solo_di_chi_la_cura(client, sala):
    _nascondi(TipoContenuto.SALA, sala.id)
    _entra(client, _utente())
    assert client.get(f"/segnala/sala/{sala.id}/avviso").status_code == 403
    client.post(f"/segnala/sala/{sala.id}/a-posto")
    assert e_nascosto(TipoContenuto.SALA, sala.id)


def test_l_amministratore_vede_l_elenco_e_chi_ha_segnalato(client, sala):
    persone = _nascondi(TipoContenuto.SALA, sala.id)
    _entra(client, _utente(UserRole.ADMIN.value))

    assert sala.name in _pagina(client, "/segnala/")
    html = _pagina(client, f"/segnala/sala/{sala.id}/avviso")
    assert all(p.username in html for p in persone)


def test_il_nome_nuovo_dalla_pagina_dell_avviso(client, autore):
    _nascondi(TipoContenuto.NOME, autore.id)
    _entra(client, autore)

    assert "/segnala/nome/" in _pagina(client, "/player/profile")
    client.post(f"/segnala/nome/{autore.id}/nuovo", data={"nome": "Ada Neri"})
    assert db.session.get(User, autore.id).username == "Ada Neri"


def test_il_comando_c_e_su_esercizi_e_profili(client, autore):
    esercizio = Challenge(description="Filo", image_path="x.png", created_by=autore)
    db.session.add(esercizio)
    db.session.commit()
    _entra(client, _utente())
    assert f"/segnala/esercizio/{esercizio.id}" in _pagina(
        client, f"/challenges/{esercizio.id}"
    )
    assert f"/segnala/nome/{autore.id}" in _pagina(
        client, f"/player/profile/{autore.id}"
    )


def test_un_contenuto_che_non_c_e(client, db_session):
    assert client.get("/segnala/sala/999999").status_code == 404
    assert client.get("/segnala/altro/1").status_code == 404
