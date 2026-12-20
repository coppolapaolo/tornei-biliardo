"""Il modulo della gara singola, Semplice o Completa (ADR-090).

Il semplice precompila soltanto: invia lo stesso modulo del completo, coi
campi che non chiede ai valori di partenza, e passa dallo stesso parser. La
prova regina è l'ultima: una gara creata dal semplice è **uguale, campo per
campo**, a quella creata dal completo con gli stessi cinque valori.
"""

from __future__ import annotations

import uuid
from datetime import date
from html.parser import HTMLParser

import pytest
from sqlalchemy import inspect as sa_inspect

from models import Campionato, Gara, User
from models.competition.modulo_gara import (
    DISTANZA_SEMPLICE,
    FORMATI_SEMPLICI,
    ModuloGara,
    nome_composto,
)
from models.matchmaking.configuration import MatchmakingStrategy
from models.status_enum import Discipline
from models.user.models import DirectorAssignment
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

PAGINA = "/admin/gara/create_standalone"


@pytest.fixture
def director(db_session):
    user = User(
        username=f"dir_{uuid.uuid4().hex[:8]}",
        email=f"dir_{uuid.uuid4().hex[:8]}@test.com",
        role=UserRole.DIRECTOR.value,
        onboarding_completed=True,
    )
    user.set_password("director123")
    db_session.add(user)
    db_session.commit()
    return user


def _login(client, user):
    client.post(
        "/auth/login",
        data={"username": user.username, "password": "director123"},
        follow_redirects=True,
    )


def _gara(director_id, *, prova=False, campionato_id=None, name="G"):
    return Gara(
        number=1,
        name=name,
        date=date(2027, 8, 12),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        director_id=director_id,
        campionato_id=campionato_id,
        is_prova=prova,
    )


# --- Quale modulo si apre ----------------------------------------------


def test_chi_non_ha_mai_creato_una_gara_parte_dal_semplice(client, director):
    _login(client, director)
    pagina = client.get(PAGINA).get_data(as_text=True)
    assert 'data-modulo="semplice"' in pagina


def test_il_titolo_segue_il_modulo(client, director, db_session):
    """«Nuova gara» nel semplice, come nella tavola; il completo tiene il suo."""
    _login(client, director)
    pagina = client.get(PAGINA).get_data(as_text=True)
    assert "<title>Nuova gara</title>" in pagina
    assert '<span class="c7-title">Nuova gara</span>' in pagina
    director.modulo_gara = "completa"
    db_session.commit()
    pagina = client.get(PAGINA).get_data(as_text=True)
    assert "<title>Crea Gara Singola</title>" in pagina
    assert '<span class="c7-title">Crea Gara Singola</span>' in pagina


def test_chi_ha_gia_creato_una_gara_parte_dal_completo(client, director, db_session):
    db_session.add(_gara(director.id))
    db_session.commit()
    _login(client, director)
    assert 'data-modulo="completa"' in client.get(PAGINA).get_data(as_text=True)


def test_le_gare_di_prova_non_contano(client, director, db_session):
    db_session.add(_gara(director.id, prova=True))
    db_session.commit()
    _login(client, director)
    assert 'data-modulo="semplice"' in client.get(PAGINA).get_data(as_text=True)


def test_conta_anche_la_gara_di_un_campionato_che_dirige(client, director, db_session):
    camp = Campionato(name="C", campionato_type=MatchmakingStrategy.AMALFI.value)
    db_session.add(camp)
    db_session.flush()
    db_session.add(
        DirectorAssignment(
            user_id=director.id,
            entity_type="campionato",
            entity_id=camp.id,
            assigned_by_id=director.id,
        )
    )
    db_session.add(_gara(None, campionato_id=camp.id))
    db_session.commit()
    _login(client, director)
    assert 'data-modulo="completa"' in client.get(PAGINA).get_data(as_text=True)


def test_la_scelta_ricordata_vince_sull_esperienza(client, director, db_session):
    db_session.add(_gara(director.id))
    director.modulo_gara = ModuloGara.SEMPLICE.value
    db_session.commit()
    _login(client, director)
    assert 'data-modulo="semplice"' in client.get(PAGINA).get_data(as_text=True)


# --- Il selettore ricorda la scelta sul DB -----------------------------


def test_il_selettore_salva_la_scelta_sull_utente(client, director, db_session):
    _login(client, director)
    risposta = client.post("/admin/gara/modulo", json={"modulo": "completa"})
    assert risposta.status_code == 200
    assert db_session.get(User, director.id).modulo_gara == "completa"
    assert 'data-modulo="completa"' in client.get(PAGINA).get_data(as_text=True)


def test_il_selettore_rifiuta_un_modulo_sconosciuto(client, director, db_session):
    _login(client, director)
    risposta = client.post("/admin/gara/modulo", json={"modulo": "esperto"})
    assert risposta.status_code == 400
    assert db_session.get(User, director.id).modulo_gara is None


# --- Il modulo completo non cambia -------------------------------------


def test_il_completo_ha_ancora_tutti_i_suoi_campi(client, director, db_session):
    director.modulo_gara = ModuloGara.COMPLETA.value
    db_session.commit()
    _login(client, director)
    pagina = client.get(PAGINA).get_data(as_text=True)
    for campo in (
        'id="name"',
        'id="discipline"',
        'id="matchmaking_strategy"',
        'id="rounds_count"',
        'id="min_participants"',
        'id="max_participants"',
        'id="classification_system"',
        'id="distance"',
        'id="start_rule"',
        'class="wizard-progress"',
    ):
        assert campo in pagina, campo


def test_i_comandi_del_semplice_non_inviano_niente(client, director):
    """Il pannello semplice non ha `name`: si inviano solo i campi del completo."""
    _login(client, director)
    pagina = client.get(PAGINA).get_data(as_text=True)
    inizio = pagina.index("data-solo-semplice")
    pannello = pagina[inizio : pagina.index("data-solo-completa", inizio)]
    assert " name=" not in pannello


# --- Una gara del semplice è quella del completo -----------------------


class _Modulo(HTMLParser):
    """Ciò che un browser invierebbe dal modulo `gara-form` così com'è."""

    def __init__(self):
        super().__init__()
        self.dentro = False
        self.campi: dict[str, str] = {}
        self._select: str | None = None
        self._prima_opzione: str | None = None
        self._textarea: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form" and a.get("id") == "gara-form":
            self.dentro = True
        if not self.dentro or "disabled" in a:
            return
        nome = a.get("name")
        if tag == "input" and nome:
            tipo = a.get("type", "text")
            if tipo in ("checkbox", "radio"):
                if "checked" in a:
                    self.campi[nome] = a.get("value") or "on"
            else:
                self.campi[nome] = a.get("value") or ""
        elif tag == "select" and nome:
            self._select, self._prima_opzione = nome, None
        elif tag == "option" and self._select:
            valore = a.get("value") or ""
            if self._prima_opzione is None:
                self._prima_opzione = valore
            if "selected" in a:
                self.campi[self._select] = valore
        elif tag == "textarea" and nome:
            self._textarea = nome
            self.campi[nome] = ""

    def handle_endtag(self, tag):
        if tag == "form" and self.dentro:
            self.dentro = False
        if tag == "select" and self._select:
            self.campi.setdefault(self._select, self._prima_opzione or "")
            self._select = None
        if tag == "textarea":
            self._textarea = None


def _valori_di_partenza(client) -> dict[str, str]:
    lettore = _Modulo()
    lettore.feed(client.get(PAGINA).get_data(as_text=True))
    return lettore.campi


# Identità e momento della nascita: diversi per costruzione fra due gare.
_ESCLUSE = {"id", "name", "public_token", "created_at", "updated_at"}


def _colonne(gara: Gara) -> dict:
    return {
        c.key: getattr(gara, c.key)
        for c in sa_inspect(Gara).mapper.column_attrs
        if c.key not in _ESCLUSE
    }


@pytest.mark.parametrize("formato", FORMATI_SEMPLICI, ids=lambda f: f.strategia.value)
def test_la_gara_del_semplice_e_quella_del_completo(
    client, director, db_session, formato
):
    _login(client, director)
    partenza = _valori_di_partenza(client)
    cinque = {
        "date": "2027-08-12",
        "time": "21:30",
        "location": "Accademia del Pool",
        "discipline": Discipline.TEN_BALL.value,
        "matchmaking_strategy": formato.strategia.value,
        "distance": str(DISTANZA_SEMPLICE + 1),
        "min_participants": str(formato.min_iscritti),
        "max_participants": str(formato.max_iscritti),
    }

    semplice = {**partenza, **cinque, "modulo": ModuloGara.SEMPLICE.value}
    semplice.pop("name", None)
    r1 = client.post(PAGINA, data=semplice)
    assert r1.status_code == 302, r1.get_data(as_text=True)[:500]

    with client.application.test_request_context():
        atteso = nome_composto(Discipline.TEN_BALL.value, date(2027, 8, 12))
    completa = {
        **partenza,
        **cinque,
        "modulo": ModuloGara.COMPLETA.value,
        "name": atteso,
    }
    r2 = client.post(PAGINA, data=completa)
    assert r2.status_code == 302

    gare = (
        db_session.query(Gara)
        .filter(Gara.director_id == director.id)
        .order_by(Gara.id)
        .all()
    )
    assert len(gare) == 2
    dal_semplice, dal_completo = gare
    assert dal_semplice.name == dal_completo.name == atteso
    assert _colonne(dal_semplice) == _colonne(dal_completo)
    assert dal_semplice.max_participants == formato.max_iscritti
    assert dal_semplice.min_participants == formato.min_iscritti
    # La creazione ricorda il modulo con cui si è creato l'ultima volta.
    assert db_session.get(User, director.id).modulo_gara == "completa"


def test_creare_dal_semplice_ricorda_il_semplice(client, director, db_session):
    director.modulo_gara = ModuloGara.COMPLETA.value
    db_session.commit()
    _login(client, director)
    dati = {
        **_valori_di_partenza(client),
        "date": "2027-08-12",
        "discipline": Discipline.NINE_BALL.value,
        "modulo": ModuloGara.SEMPLICE.value,
        "name": "",
    }
    assert client.post(PAGINA, data=dati).status_code == 302
    assert db_session.get(User, director.id).modulo_gara == "semplice"
    gara = db_session.query(Gara).filter(Gara.director_id == director.id).one()
    assert gara.name == "Palla 9 del 12 agosto"


def test_il_completo_chiede_ancora_il_nome(client, director, db_session):
    _login(client, director)
    dati = {
        **_valori_di_partenza(client),
        "date": "2027-08-12",
        "discipline": Discipline.NINE_BALL.value,
        "modulo": ModuloGara.COMPLETA.value,
        "name": "",
    }
    client.post(PAGINA, data=dati)
    assert db_session.query(Gara).filter(Gara.director_id == director.id).count() == 0
