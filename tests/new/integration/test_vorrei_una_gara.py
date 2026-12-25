"""«Vorrei una gara qui» conta davvero, e «Vuoi organizzare tu?» non promette (ADR-092).

Il pulsante della home pubblica registrava soltanto un passaggio dalla
registrazione: il contatore N/6 non saliva mai, e la nota «a sei richieste
avvisiamo i direttori» prometteva una cosa che non succedeva. Qui si presidia:

* chi è collegato registra la richiesta per la città con un POST col token;
* chi non lo è viene mandato ad accedere, e la richiesta parte al login,
  dall'intenzione tenuta in sessione — mai da un GET, come il riscatto
  dell'ADR-086;
* una persona conta una volta sola per città, e lo dice lo schema;
* alla sesta richiesta il direttore della zona riceve **un** avviso, nella sua
  lingua;
* «Vuoi organizzare tu?» compare solo quando un giocatore può davvero creare
  una gara.
"""

from __future__ import annotations

import re
import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from models.base import db
from models.demand.models import DemandSignal, DemandSignalStatus
from models.location.citta import Citta
from models.location.zona import NOME_COOKIE
from models.notification.models import Notification, NotificationType
from models.user.role_enum import UserRole
from utils.geo import normalizza_nome_citta

CITTA_ID = 960101


def _uid() -> str:
    return str(uuid.uuid4())[:8]


@pytest.fixture
def citta(db_session):
    c = Citta(
        id=CITTA_ID,
        nome="Borgorichiesta",
        chiave=normalizza_nome_citta("Borgorichiesta"),
        provincia="ZZ",
        regione="Prova",
        latitude=43.0,
        longitude=12.0,
        popolazione=1000,
    )
    db.session.add(c)
    db.session.commit()
    return c


def _utente(role=UserRole.PLAYER.value, **campi):
    from models import User

    uid = _uid()
    u = User(
        username=f"vg_{uid}",
        email=f"vg_{uid}@test.com",
        role=role,
        is_verified=True,
        **campi,
    )
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _collegato(app, user):
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return client


def _richieste(user_id=None):
    q = DemandSignal.query.filter_by(citta_id=CITTA_ID)
    if user_id is not None:
        q = q.filter_by(user_id=user_id)
    return q.all()


def _token(client, zona=f"{CITTA_ID}:30"):
    client.set_cookie(NOME_COOKIE, zona)
    html = client.get("/").get_data(as_text=True)
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else ""


# ── il pulsante ──────────────────────────────────────────────────────────────


@pytest.mark.integration
def test_il_pulsante_e_un_modulo_post_con_la_citta(app, citta):
    client = app.test_client()
    client.set_cookie(NOME_COOKIE, f"{CITTA_ID}:30")
    html = client.get("/").get_data(as_text=True)
    blocco = html.split('id="vicinoRichiesta"', 1)[1].split("</section>", 1)[0]
    assert 'method="post"' in blocco
    assert 'action="/zona/vorrei-una-gara"' in blocco
    assert f'name="citta_id" value="{CITTA_ID}"' in blocco
    assert 'name="csrf_token"' in blocco
    assert "Vorrei una gara qui" in blocco


# ── chi è collegato ──────────────────────────────────────────────────────────


@pytest.mark.integration
def test_chi_e_collegato_registra_la_richiesta(app, citta):
    user = _utente()
    client = _collegato(app, user)
    risposta = client.post("/zona/vorrei-una-gara", data={"citta_id": CITTA_ID})
    assert risposta.status_code == 302
    righe = _richieste(user.id)
    assert len(righe) == 1
    assert righe[0].status == DemandSignalStatus.ACTIVE
    assert (righe[0].latitude, righe[0].longitude) == (43.0, 12.0)
    assert righe[0].city == "Borgorichiesta"


@pytest.mark.integration
def test_una_persona_conta_una_volta_sola_per_citta(app, citta):
    user = _utente()
    client = _collegato(app, user)
    for _ in range(3):
        client.post("/zona/vorrei-una-gara", data={"citta_id": CITTA_ID})
    assert len(_richieste(user.id)) == 1


@pytest.mark.integration
def test_lo_schema_vieta_due_richieste_della_stessa_persona_per_la_stessa_citta(
    app, citta
):
    from datetime import timedelta

    from models.base import utc_now

    user = _utente()

    def riga():
        return DemandSignal(
            user_id=user.id,
            citta_id=CITTA_ID,
            latitude=43.0,
            longitude=12.0,
            status=DemandSignalStatus.ACTIVE,
            expires_at=utc_now() + timedelta(days=60),
        )

    db.session.add(riga())
    db.session.commit()
    db.session.add(riga())
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


@pytest.mark.integration
def test_una_richiesta_scaduta_si_riaccende_invece_di_raddoppiare(app, citta):
    from models.demand.service import DemandSignalService

    user = _utente()
    DemandSignalService.richiedi_in_citta(user.id, CITTA_ID)
    riga = _richieste(user.id)[0]
    riga.status = DemandSignalStatus.EXPIRED
    db.session.commit()

    _, nuova = DemandSignalService.richiedi_in_citta(user.id, CITTA_ID)
    assert nuova is True
    righe = _richieste(user.id)
    assert len(righe) == 1 and righe[0].status == DemandSignalStatus.ACTIVE


@pytest.mark.integration
def test_il_contatore_della_zona_sale(app, citta):
    """Nei test il contesto applicativo è uno solo e Flask-Login vi lascia
    l'utente dell'ultima richiesta (`g._login_user`): fra il client collegato
    e quello anonimo lo si toglie, se no il secondo risulterebbe collegato."""
    from flask import g

    from models.demand.service import DemandSignalService

    assert DemandSignalService.count_active_within(43.0, 12.0, 30) == 0
    _collegato(app, _utente()).post(
        "/zona/vorrei-una-gara", data={"citta_id": CITTA_ID}
    )

    g.pop("_login_user", None)
    client = app.test_client()
    client.set_cookie(NOME_COOKIE, f"{CITTA_ID}:30")
    html = client.get("/").get_data(as_text=True)
    assert re.search(r'c7-vicino__soglia-n">(\d+)<', html).group(1) == "1"


@pytest.mark.integration
def test_citta_sconosciuta_non_registra_niente(app, citta):
    user = _utente()
    client = _collegato(app, user)
    risposta = client.post("/zona/vorrei-una-gara", data={"citta_id": 1})
    assert risposta.status_code in (302, 400, 404)
    assert DemandSignal.query.filter_by(user_id=user.id).count() == 0


# ── chi non è collegato ──────────────────────────────────────────────────────


@pytest.mark.integration
def test_chi_non_e_collegato_va_ad_accedere_e_non_registra_ancora_niente(app, citta):
    client = app.test_client()
    risposta = client.post("/zona/vorrei-una-gara", data={"citta_id": CITTA_ID})
    assert risposta.status_code == 302
    assert "/auth/login" in risposta.headers["Location"]
    assert DemandSignal.query.filter_by(citta_id=CITTA_ID).count() == 0
    with client.session_transaction() as sess:
        assert sess["gara_qui_in_sospeso"]["citta"] == CITTA_ID


@pytest.mark.integration
def test_la_richiesta_parte_al_login(app, citta):
    user = _utente()
    client = app.test_client()
    client.post("/zona/vorrei-una-gara", data={"citta_id": CITTA_ID})

    risposta = client.post(
        "/auth/login", data={"username": user.username, "password": "pw123456"}
    )
    assert risposta.status_code == 302
    assert len(_richieste(user.id)) == 1
    with client.session_transaction() as sess:
        assert "gara_qui_in_sospeso" not in sess


@pytest.mark.integration
def test_un_get_non_registra_mai_la_richiesta(app, citta):
    user = _utente()
    client = _collegato(app, user)
    risposta = client.get(f"/zona/vorrei-una-gara?citta_id={CITTA_ID}")
    assert risposta.status_code == 405
    assert DemandSignal.query.filter_by(user_id=user.id).count() == 0


@pytest.mark.integration
def test_l_intenzione_si_dimentica_all_uscita(app, citta):
    """Lasciata in un browser condiviso, non deve partire per chi entra dopo."""
    import time

    client = _collegato(app, _utente())
    with client.session_transaction() as sess:
        sess["gara_qui_in_sospeso"] = {
            "citta": CITTA_ID,
            "scade": int(time.time()) + 600,
        }
    client.get("/auth/logout")
    with client.session_transaction() as sess:
        assert "gara_qui_in_sospeso" not in sess


# ── l'avviso ai direttori ────────────────────────────────────────────────────


def _avvisi(director_id):
    return Notification.query.filter_by(
        user_id=director_id,
        notification_type=NotificationType.DEMAND_THRESHOLD_REACHED,
    ).all()


@pytest.mark.integration
def test_alla_sesta_richiesta_il_direttore_della_zona_riceve_un_avviso_solo(app, citta):
    """Il direttore ha scelto la città dall'elenco (ADR-088) e lì non ci sono
    sale con le coordinate: la sua zona si trova lo stesso."""
    from models.demand.service import DEMAND_THRESHOLD, DemandSignalService

    direttore = _utente(
        role=UserRole.DIRECTOR.value,
        home_city="Borgorichiesta",
        home_city_id=CITTA_ID,
        language="en",
    )
    giocatori = [_utente() for _ in range(DEMAND_THRESHOLD + 1)]

    for g in giocatori[: DEMAND_THRESHOLD - 1]:
        DemandSignalService.richiedi_in_citta(g.id, CITTA_ID)
    assert _avvisi(direttore.id) == []

    DemandSignalService.richiedi_in_citta(giocatori[DEMAND_THRESHOLD - 1].id, CITTA_ID)
    avvisi = _avvisi(direttore.id)
    assert len(avvisi) == 1
    # Nella lingua di chi riceve (ADR-062), non di chi ha premuto.
    assert avvisi[0].title == "There's demand in your area!"

    # La settima richiesta e una ripetuta non mandano un secondo avviso.
    DemandSignalService.richiedi_in_citta(giocatori[DEMAND_THRESHOLD].id, CITTA_ID)
    DemandSignalService.richiedi_in_citta(giocatori[0].id, CITTA_ID)
    assert len(_avvisi(direttore.id)) == 1


@pytest.mark.integration
def test_una_richiesta_ripetuta_non_fa_salire_il_conto_verso_la_soglia(app, citta):
    from models.demand.service import DEMAND_THRESHOLD, DemandSignalService

    direttore = _utente(
        role=UserRole.DIRECTOR.value,
        home_city="Borgorichiesta",
        home_city_id=CITTA_ID,
    )
    uno = _utente()
    for _ in range(DEMAND_THRESHOLD + 2):
        DemandSignalService.richiedi_in_citta(uno.id, CITTA_ID)
    assert _avvisi(direttore.id) == []


# ── «Vuoi organizzare tu?» ───────────────────────────────────────────────────


@pytest.mark.integration
def test_vuoi_organizzare_tu_compare_da_solo_con_chiunque_organizza(app, citta):
    """Con la #791 la creazione della gara singola è aperta ai giocatori, nella
    matrice e nella vista: la riga compare senza che la home sappia niente."""
    client = app.test_client()
    client.set_cookie(NOME_COOKIE, f"{CITTA_ID}:30")
    html = client.get("/").get_data(as_text=True)
    assert "Conosci una sala?" in html
    assert "Vuoi organizzare tu?" in html


@pytest.mark.integration
def test_vuoi_organizzare_tu_non_compare_se_la_creazione_si_richiude(
    app, citta, monkeypatch
):
    """Se la creazione tornasse ai soli direttori, la promessa sparirebbe."""
    import utils.feature_flags as ff

    endpoint = "admin.competition.create_gara_standalone"
    ruoli = dict(ff.ENDPOINT_ROLES)
    ruoli[endpoint] = {"director"}
    monkeypatch.setattr(ff, "ENDPOINT_ROLES", ruoli)

    client = app.test_client()
    client.set_cookie(NOME_COOKIE, f"{CITTA_ID}:30")
    html = client.get("/").get_data(as_text=True)
    assert "Vuoi organizzare tu?" not in html


@pytest.mark.integration
def test_la_matrice_aperta_non_basta_se_la_vista_vuole_ancora_il_direttore(
    app, monkeypatch
):
    import utils.feature_flags as ff

    endpoint = "admin.competition.create_gara_standalone"

    def chiusa(*a, **k):
        return "ok"

    chiusa._richiede_direttore = True  # type: ignore[attr-defined]
    monkeypatch.setitem(app.view_functions, endpoint, chiusa)
    with app.test_request_context():
        assert ff.aperto_ai_giocatori(endpoint) is False


@pytest.mark.integration
def test_aperto_ai_giocatori_non_dipende_dall_ambiente(app):
    """In sviluppo e nei test la matrice non si applica (ADR-028): la domanda
    qui è un'altra, e la risposta deve essere quella della produzione."""
    from utils.feature_flags import aperto_ai_giocatori

    with app.test_request_context():
        assert aperto_ai_giocatori("main.index") is True
        assert aperto_ai_giocatori("admin.competition.create_gara_standalone") is True
        assert aperto_ai_giocatori("admin.competition.start_first_round") is False


@pytest.mark.integration
def test_per_chi_ha_gia_chiesto_il_pulsante_dice_che_la_richiesta_c_e(app):
    """Oggi chi è collegato non vede la home pubblica (va in dashboard), ma il
    blocco lo sa già dire: niente pulsante, la richiesta è registrata."""
    from types import SimpleNamespace

    from flask import render_template_string

    vista = SimpleNamespace(
        richieste=2, soglia_richieste=6, zona=SimpleNamespace(citta_id=CITTA_ID)
    )
    sorgente = (
        '{% import "components/_vicino_a_te.html" as v %}'
        '{{ v.blocco_richiesta(vista, "Titolo", gia_chiesto=gia) }}'
    )
    with app.test_request_context():
        chiesto = render_template_string(sorgente, vista=vista, gia=True)
        da_chiedere = render_template_string(sorgente, vista=vista, gia=False)
    assert "La tua richiesta c&#39;è" in chiesto or "La tua richiesta c'è" in chiesto
    assert "<form" not in chiesto
    assert "Vorrei una gara qui" in da_chiedere and "<form" in da_chiedere


@pytest.mark.integration
def test_unire_due_account_che_hanno_chiesto_la_stessa_citta_lascia_una_richiesta(
    app, citta
):
    """L'unicità sta nello schema: l'unione degli account la vede e tiene una
    riga sola invece di violarla con l'UPDATE di massa."""
    from models.demand.service import DemandSignalService
    from models.identita.merge_service import UserMergeService

    admin = _utente(role=UserRole.ADMIN.value)
    vecchio, nuovo = _utente(), _utente()
    DemandSignalService.richiedi_in_citta(vecchio.id, CITTA_ID)
    DemandSignalService.richiedi_in_citta(nuovo.id, CITTA_ID)

    UserMergeService.merge_users(vecchio.id, nuovo.id, admin.id)

    righe = _richieste()
    assert [r.user_id for r in righe] == [nuovo.id]


# ── si contano le persone, non le richieste ──────────────────────────────────


def _citta_vicine(n):
    """``n`` comuni a pochi chilometri da Borgorichiesta, tutti nella zona."""
    vicine = []
    for i in range(n):
        c = Citta(
            id=CITTA_ID + 1 + i,
            nome=f"Vicinrichiesta{i}",
            chiave=normalizza_nome_citta(f"Vicinrichiesta{i}"),
            provincia="ZZ",
            regione="Prova",
            latitude=43.0 + 0.01 * (i + 1),
            longitude=12.0,
            popolazione=500,
        )
        db.session.add(c)
        vicine.append(c)
    db.session.commit()
    return vicine


@pytest.mark.integration
def test_una_persona_con_richieste_in_piu_citta_della_zona_conta_una(app, citta):
    from models.demand.service import DEMAND_THRESHOLD, DemandSignalService

    direttore = _utente(
        role=UserRole.DIRECTOR.value,
        home_city="Borgorichiesta",
        home_city_id=CITTA_ID,
    )
    sola = _utente()
    for c in [citta, *_citta_vicine(DEMAND_THRESHOLD)]:
        DemandSignalService.richiedi_in_citta(sola.id, c.id)

    assert DemandSignal.query.filter_by(user_id=sola.id).count() == (
        DEMAND_THRESHOLD + 1
    )
    assert DemandSignalService.count_active_within(43.0, 12.0, 30) == 1
    assert _avvisi(direttore.id) == []

    # Il numero mostrato in pagina è lo stesso conto.
    client = app.test_client()
    client.set_cookie(NOME_COOKIE, f"{CITTA_ID}:30")
    html = client.get("/").get_data(as_text=True)
    assert re.search(r'c7-vicino__soglia-n">(\d+)<', html).group(1) == "1"


@pytest.mark.integration
def test_sei_persone_in_citta_diverse_della_zona_fanno_un_avviso(app, citta):
    from models.demand.service import DEMAND_THRESHOLD, DemandSignalService

    direttore = _utente(
        role=UserRole.DIRECTOR.value,
        home_city="Borgorichiesta",
        home_city_id=CITTA_ID,
    )
    vicine = _citta_vicine(DEMAND_THRESHOLD)
    persone = [_utente() for _ in range(DEMAND_THRESHOLD)]
    # Ognuna chiede in due comuni: le richieste sono il doppio, le persone sei.
    for i, p in enumerate(persone):
        DemandSignalService.richiedi_in_citta(p.id, vicine[i].id)
        DemandSignalService.richiedi_in_citta(p.id, citta.id)
        if i < DEMAND_THRESHOLD - 1:
            assert _avvisi(direttore.id) == []
    assert DemandSignalService.count_active_within(43.0, 12.0, 30) == DEMAND_THRESHOLD
    assert len(_avvisi(direttore.id)) == 1


@pytest.mark.integration
def test_la_promozione_a_direttore_conta_le_persone(app, citta):
    """Anche il percorso dell'ADR-036 alla promozione legge il conto nuovo."""
    from models.demand.service import DEMAND_THRESHOLD, DemandSignalService

    sola = _utente()
    for c in [citta, *_citta_vicine(DEMAND_THRESHOLD)]:
        DemandSignalService.richiedi_in_citta(sola.id, c.id)
    nuovo = _utente(
        role=UserRole.DIRECTOR.value,
        home_city="Borgorichiesta",
        home_city_id=CITTA_ID,
    )
    assert DemandSignalService.evaluate_zone_for_new_director(nuovo.id) is False
