"""La sala scritta nel modulo della gara (ADR-102), attraverso le pagine."""

from __future__ import annotations

import html
import json
import re
import uuid
from datetime import date, timedelta

import pytest
from flask import url_for

from models import BilliardHall, Gara, User
from models.base import db
from models.location.citta import Citta
from models.location.vicino import VicinoATeService
from models.location.zona import Zona
from models.status_enum import Discipline
from models.user.role_enum import UserRole
from utils.geo import normalizza_nome_citta

pytestmark = pytest.mark.integration

PASSWORD = "organizza123"


@pytest.fixture
def udine(db_session):
    c = Citta(
        id=970201,
        nome="Udineprova",
        chiave=normalizza_nome_citta("Udineprova"),
        provincia="ZZ",
        regione="Prova",
        latitude=46.0,
        longitude=13.0,
        popolazione=1000,
    )
    db.session.add(c)
    db.session.commit()
    return c


def _entra(client, **campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(
        username=f"sn_{sigla}",
        email=f"sn_{sigla}@test.com",
        role=UserRole.PLAYER.value,
        onboarding_completed=True,
        **campi,
    )
    u.set_password(PASSWORD)
    db.session.add(u)
    db.session.commit()
    client.get(url_for("auth.logout"))
    client.post(
        url_for("auth.login"), data={"username": u.username, "password": PASSWORD}
    )
    return u


def _crea(client, **campi):
    dati = {
        "name": "Gara",
        "date": (date.today() + timedelta(days=5)).isoformat(),
        "time": "20:00",
        "discipline": Discipline.NINE_BALL.value,
        "distance": "5",
        "rounds_count": "3",
        "matchmaking_strategy": "round_robin",
        "min_participants": "3",
        "max_participants": "8",
        "entry_fee": "0",
        **campi,
    }
    risposta = client.post(
        url_for("admin.competition.create_gara_standalone"),
        data=dati,
        follow_redirects=True,
    )
    assert risposta.status_code == 200
    return risposta.get_data(as_text=True)


def test_la_gara_in_una_sala_nuova_si_vede_subito_li_vicino(client, udine):
    autore = _entra(client)
    pagina = _crea(client, location="Sala Mai Vista", sala_citta_id=str(udine.id))
    assert "la può scegliere chiunque" in html.unescape(pagina)

    gara = Gara.query.one()
    sala = BilliardHall.query.one()
    assert gara.billiard_hall_id == sala.id
    assert (sala.city, sala.is_active) == ("Udineprova", True)
    assert sala.added_by_id == autore.id

    vista = VicinoATeService.vista(Zona.da_citta(udine, 30, da_profilo=False))
    assert vista is not None
    assert [g.gara.id for g in vista.in_programma] == [gara.id]
    assert vista.sale == [], "fra le sale vicine solo dopo che ci si è giocato"


def test_la_prova_non_aggiunge_la_sala(client, udine):
    _entra(client)
    _crea(client, location="Sala Finta", sala_citta_id=str(udine.id), is_prova="on")
    assert BilliardHall.query.count() == 0
    gara = Gara.query.execution_options(include_prova=True).filter_by(name="Gara")
    assert all(g.location == "Sala Finta" for g in gara)


def test_il_modulo_propone_la_zona_di_chi_scrive(client, udine):
    _entra(client, home_city="Udineprova", home_city_id=udine.id)
    pagina = client.get(url_for("admin.competition.create_gara_standalone")).get_data(
        as_text=True
    )
    zona = re.search(r"data-citta-sala hidden\s+data-zona='([^']*)'", pagina)
    assert zona and json.loads(zona.group(1))["citta_id"] == udine.id
    assert pagina.count('name="sala_citta_id"') == 1


def _modifica(client, gara, **campi):
    url = url_for("admin.competition.edit_gara", gara_id=gara.id)
    pagina = client.get(url).get_data(as_text=True)
    stato = re.search(r"name=\"stato_iniziale\" value='([^']*)'", pagina)
    assert stato
    iniziale = json.loads(html.unescape(stato.group(1)))
    dati = {
        "stato_iniziale": html.unescape(stato.group(1)),
        "name": gara.name,
        "location": iniziale["location"],
        "sala_citta": iniziale["sala_citta"],
        "date": gara.date.isoformat(),
        "time": "20:00",
        "discipline": gara.discipline,
        "distance": "5",
        "rounds_count": str(gara.rounds_count),
        "matchmaking_strategy": gara.matchmaking_strategy,
        "min_participants": "3",
        "max_participants": "8",
        "entry_fee": "0",
        **campi,
    }
    client.post(url, data=dati)
    db.session.expire_all()


def test_cambiare_solo_la_citta_cambia_sala(client, udine):
    _entra(client)
    _crea(client, location="Bar Sport", sala_citta="Altrove")
    gara = Gara.query.one()
    prima = gara.billiard_hall_id

    _modifica(client, gara, name="Altro nome")
    assert gara.billiard_hall_id == prima, "la sala non era stata toccata"

    _modifica(client, gara, sala_citta="", sala_citta_id=str(udine.id))
    assert gara.billiard_hall_id != prima
    assert gara.venue.city == "Udineprova"


def test_chi_l_ha_aggiunta_corregge_la_scheda(client, udine):
    _entra(client)
    _crea(client, location="Bar Sport", sala_citta_id=str(udine.id))
    sala = BilliardHall.query.one()
    scheda = url_for("admin.venue.venue_detail", venue_id=sala.id)
    modifica = url_for("admin.venue.edit_venue", venue_id=sala.id)

    assert modifica in client.get(scheda).get_data(as_text=True)
    pagina = client.get(modifica).get_data(as_text=True)
    assert 'name="verified"' not in pagina, "quello è dell'amministratore"
    client.post(modifica, data={"name": "Bar Sport Nuovo", "number_of_tables": "4"})
    db.session.expire_all()
    assert (sala.name, sala.number_of_tables) == ("Bar Sport Nuovo", 4)

    _entra(client)
    assert modifica not in client.get(scheda).get_data(as_text=True)
    assert client.get(modifica).status_code == 403
