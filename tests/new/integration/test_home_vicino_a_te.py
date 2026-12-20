"""La home pubblica «vicino a te», vista dal browser di chi non è entrato (ADR-092).

Presidia ciò che i test del servizio non vedono:

* senza zona la pagina chiede «Dove giochi?» e propone le città dove si gioca,
  con un modulo che funziona anche senza JavaScript;
* con la zona nel cookie si disegna il caso giusto fra i quattro delle tavole;
* la mappa è servita da noi e cita OpenStreetMap; i dati che la disegnano non
  contengono nomi di persone né conti sotto la soglia di privacy;
* chi è entrato non vede niente di nuovo: `/` lo manda in dashboard come prima;
* la CSP apre le immagini alle sole tessere di OpenStreetMap, gli script no.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, timedelta

import pytest

from models.base import db
from models.location.citta import Citta
from models.location.zona import NOME_COOKIE
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.role_enum import UserRole
from utils.geo import normalizza_nome_citta
from utils.mappa import ORIGINE_TESSERE


def _uid() -> str:
    return str(uuid.uuid4())[:8]


def _citta(cid, nome, lat, lng):
    c = Citta(
        id=cid,
        nome=nome,
        chiave=normalizza_nome_citta(nome),
        provincia="ZZ",
        regione="Prova",
        latitude=lat,
        longitude=lng,
        popolazione=1000,
    )
    db.session.add(c)
    db.session.commit()
    return c


@pytest.fixture
def citta(db_session):
    return {
        "borgo": _citta(970101, "Borgoprova", 44.0, 11.0),
        "vicino": _citta(970102, "Vicinprova", 44.09, 11.0),
    }


def _sala(nome, lat=44.01, lng=11.0, citta="Borgoprova"):
    from models.location.models import BilliardHall

    s = BilliardHall(name=nome, city=citta, latitude=lat, longitude=lng, is_active=True)
    db.session.add(s)
    db.session.commit()
    return s


def _giocatore(citta_id=None):
    from models import User

    uid = _uid()
    u = User(
        username=f"hv_{uid}",
        email=f"hv_{uid}@test.com",
        role=UserRole.PLAYER.value,
        home_city_id=citta_id,
    )
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _gioca_qui(u, sala):
    from models.location.models import UserLocationAvailability

    db.session.add(
        UserLocationAvailability(
            user_id=u.id, billiard_hall_id=sala.id, is_available=True
        )
    )
    db.session.commit()


def _gara(sala, status=GaraStatus.INSCRIPTION.value, giorni=7, name=None):
    from models.competition.models import Gara

    g = Gara(
        name=name or f"Gara {_uid()}",
        number=1,
        date=date.today() + timedelta(days=giorni),
        discipline=Discipline.NINE_BALL.value,
        status=status,
        distance=5,
        is_race_to=True,
        max_participants=8,
        billiard_hall_id=sala.id,
    )
    db.session.add(g)
    db.session.commit()
    return g


def _home(app, zona=None):
    client = app.test_client()
    if zona:
        client.set_cookie(NOME_COOKIE, zona)
    risposta = client.get("/")
    assert risposta.status_code == 200
    return risposta, risposta.get_data(as_text=True)


def _dati_mappa(html):
    m = re.search(
        r'<script type="application/json" data-mappa-dati>(.*?)</script>', html, re.S
    )
    assert m, "i dati della mappa mancano"
    return json.loads(m.group(1))


# ── senza zona ───────────────────────────────────────────────────────────────


@pytest.mark.integration
def test_senza_zona_chiede_dove_giochi(app, citta):
    _, html = _home(app)
    assert "Dove giochi?" in html
    assert "Usa la mia posizione" in html
    assert "Non viene salvata" in html
    # Niente mappa senza un centro: né Leaflet né i suoi dati.
    assert "leaflet.js" not in html
    assert "data-mappa-dati" not in html


@pytest.mark.integration
def test_senza_zona_le_citta_dove_si_gioca_sono_moduli_senza_javascript(app, citta):
    """Toccare una città sceglie la zona anche a JavaScript spento: è un
    modulo POST verso `/zona` con il token e il ritorno alla home."""
    sala = _sala("Sala Borgo")
    for _ in range(3):
        _gioca_qui(_giocatore(citta["borgo"].id), sala)
    _gara(sala)

    _, html = _home(app)
    assert "Dove si gioca già" in html
    blocco = html.split("Dove si gioca già", 1)[1]
    assert 'action="/zona"' in blocco
    assert 'name="csrf_token"' in blocco
    assert 'name="citta_id" value="970101"' in blocco
    assert "Borgoprova" in blocco
    assert "1 gara in programma" in blocco


@pytest.mark.integration
def test_senza_zona_mostra_le_gare_in_corso(app, citta):
    sala = _sala("Sala Borgo")
    _gara(sala, status=GaraStatus.PLAYING.value, giorni=0, name="Serata in diretta")
    _, html = _home(app)
    assert "In corso adesso" in html
    assert "Serata in diretta" in html


# ── i quattro casi ───────────────────────────────────────────────────────────


@pytest.mark.integration
def test_caso_vuoto(app, citta):
    _, html = _home(app, "970101:30")
    assert "c7-vicino__griglia--caso-vuota" in html
    assert "Porta una gara a Borgoprova" in html
    assert "nessuna sala entro 30 km" in html
    assert "Conosci una sala?" in html
    # «Vorrei una gara qui» è una richiesta vera: test_vorrei_una_gara.py.
    assert 'action="/zona/vorrei-una-gara"' in html


@pytest.mark.integration
def test_caso_sale_senza_gare(app, citta):
    sala = _sala("Sala Borgo")
    for _ in range(4):
        _gioca_qui(_giocatore(citta["borgo"].id), sala)
    _, html = _home(app, "970101:30")
    assert "c7-vicino__griglia--caso-senza_gare" in html
    assert "Manca una gara a Borgoprova" in html
    assert "Sala Borgo" in html


@pytest.mark.integration
def test_caso_gara_in_programma(app, citta):
    sala = _sala("Sala Borgo")
    gara = _gara(sala, name="Nove del sabato")
    _, html = _home(app, "970101:30")
    assert "c7-vicino__griglia--caso-in_programma" in html
    assert "Nove del sabato" in html
    assert "Iscriviti" in html
    # Il pulsante porta alla vetrina della gara, quella col «registrati».
    assert (
        f"/g/{gara.public_slug_or_token}" in html or gara.public_slug_or_token in html
    )


@pytest.mark.integration
def test_caso_gara_in_corso(app, citta):
    from models.match.models import Match

    sala = _sala("Sala Borgo")
    gara = _gara(
        sala, status=GaraStatus.PLAYING.value, giorni=0, name="Diretta di Borgo"
    )
    gara.current_round = 1
    a, b = _giocatore(), _giocatore()
    db.session.add(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=a.id,
            player2_id=b.id,
            player1_score=3,
            player2_score=1,
            status=MatchStatus.IN_PROGRESS.value,
        )
    )
    db.session.commit()

    _, html = _home(app, "970101:30")
    assert "c7-vicino__griglia--caso-in_corso" in html
    assert "Diretta di Borgo" in html
    assert "Guarda la gara" in html
    assert f"/public/gara/{gara.id}" in html


@pytest.mark.integration
def test_il_raggio_si_cambia_con_un_modulo(app, citta):
    _, html = _home(app, "970101:30")
    zona = html.split("c7-vicino__zona", 1)[1].split("</div>", 1)[0]
    for km in (50, 100):
        assert f'name="raggio" value="{km}"' in zona
    assert 'name="next" value="/"' in zona


@pytest.mark.integration
def test_cookie_con_citta_sconosciuta_torna_alla_domanda(app, citta):
    _, html = _home(app, "999999999:30")
    assert "Dove giochi?" in html


# ── la mappa ─────────────────────────────────────────────────────────────────


@pytest.mark.integration
def test_la_mappa_e_servita_da_noi_e_cita_openstreetmap(app, citta):
    _, html = _home(app, "970101:30")
    assert re.search(r'src="/static/vendor/leaflet/leaflet\.js\?v=[^"]+"', html)
    assert re.search(r'href="/static/vendor/leaflet/leaflet\.css\?v=[^"]+"', html)
    assert re.search(r'src="/static/js/mappa_zona\.js\?v=[^"]+"', html)
    # Leaflet non arriva da un CDN: ogni riferimento è sotto /static.
    for riferimento in re.findall(r'(?:src|href)="([^"]*leaflet[^"]*)"', html):
        assert riferimento.startswith("/static/vendor/leaflet/"), riferimento
    dati = _dati_mappa(html)
    assert dati["tessere"].startswith(ORIGINE_TESSERE + "/")
    assert "openstreetmap.org/copyright" in dati["copyright"]
    assert dati["centro"] == [44.0, 11.0]
    assert dati["raggio_km"] == 30


@pytest.mark.integration
def test_i_dati_della_mappa_non_contengono_persone(app, citta):
    """Nei segnaposto ci sono le sale: mai un nome di giocatore, e i conti
    sotto i tre giocatori non si scrivono."""
    piena = _sala("Sala Piena")
    giocatori = [_giocatore(citta["borgo"].id) for _ in range(4)]
    for u in giocatori:
        _gioca_qui(u, piena)
    poca = _sala("Sala Poca", lat=44.02)
    solo = _giocatore(citta["borgo"].id)
    _gioca_qui(solo, poca)

    _, html = _home(app, "970101:30")
    dati = _dati_mappa(html)
    testo = json.dumps(dati)
    for u in giocatori + [solo]:
        assert u.username not in testo
    per_nome = {p["nome"]: p for p in dati["punti"]}
    assert per_nome["Sala Piena"]["giocatori"] == 4
    assert per_nome["Sala Poca"]["giocatori"] is None
    assert per_nome["Sala Poca"]["si_gioca"] is True
    assert set(per_nome["Sala Poca"]) == {
        "lat",
        "lng",
        "nome",
        "si_gioca",
        "giocatori",
        "etichetta",
    }


# ── chi è entrato e la CSP ───────────────────────────────────────────────────


@pytest.mark.integration
def test_chi_e_entrato_va_in_dashboard_come_prima(logged_in_client, citta):
    client, _ = logged_in_client(role=UserRole.PLAYER.value)
    client.set_cookie(NOME_COOKIE, "970101:30")
    risposta = client.get("/")
    assert risposta.status_code == 302
    assert risposta.headers["Location"].endswith("/dashboard")


@pytest.mark.integration
def test_la_csp_apre_le_immagini_alle_sole_tessere(app, citta):
    risposta, _ = _home(app, "970101:30")
    csp = risposta.headers["Content-Security-Policy"]
    direttive = {
        parte.split()[0]: parte.split()[1:]
        for parte in (p.strip() for p in csp.split(";"))
        if parte
    }
    assert ORIGINE_TESSERE in direttive["img-src"]
    assert not any("openstreetmap" in s for s in direttive.get("script-src", []))
    assert not any("openstreetmap" in s for s in direttive.get("connect-src", []))
