"""Le pagine degli avvisi sul telefono (ADR-114)."""

from __future__ import annotations

import base64

import pytest

from models.base import db
from models.notification import push_sending
from models.notification.models import (
    Notification,
    NotificationStatus,
    NotificationType,
)
from models.notification.push_service import PushService
from scripts.genera_chiave_push import genera_chiave

pytestmark = pytest.mark.integration


def _b64(quanti_byte: int) -> str:
    return base64.urlsafe_b64encode(b"\x04" * quanti_byte).rstrip(b"=").decode()


ISCRIZIONE = {
    "endpoint": "https://web.push.apple.com/abc",
    "keys": {"p256dh": _b64(65), "auth": _b64(16)},
}


@pytest.fixture(autouse=True)
def chiave(app, monkeypatch):
    monkeypatch.setitem(app.config, "VAPID_PRIVATE_KEY", genera_chiave())
    monkeypatch.setattr(push_sending, "_in_un_thread", lambda _ids: None)


@pytest.fixture
def persona(isolated_players):
    return isolated_players[0]


def _entra(client, user) -> None:
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True


def _notifica(user, url="/match/") -> Notification:
    notifica = Notification(
        user_id=user.id,
        notification_type=NotificationType.MATCH_PROPOSAL,
        title="Sfida",
        message="Giochiamo?",
        action_url=url,
    )
    db.session.add(notifica)
    db.session.commit()
    return notifica


def test_il_service_worker_sta_alla_radice_e_non_invecchia(client):
    risposta = client.get("/sw.js")
    assert risposta.status_code == 200
    assert "javascript" in risposta.content_type
    assert risposta.headers["Cache-Control"] == "no-cache"


def test_chi_attiva_riceve_e_chi_esce_smette(client, persona):
    _entra(client, persona)
    assert (
        client.post("/player/notifications/dispositivo", json=ISCRIZIONE).status_code
        == 200
    )
    assert len(PushService.dispositivi_di(persona.id)) == 1
    assert 'data-registrato="1"' in client.get("/match/").get_data(as_text=True)

    client.get("/auth/logout")
    assert PushService.dispositivi_di(persona.id) == []


def test_spegnere_toglie_il_dispositivo(client, persona):
    _entra(client, persona)
    client.post("/player/notifications/dispositivo", json=ISCRIZIONE)
    client.post("/player/notifications/dispositivo/dimentica", json={})
    assert PushService.dispositivi_di(persona.id) == []
    assert "data-registrato" not in client.get("/match/").get_data(as_text=True)


@pytest.mark.parametrize("corpo", [{}, [], {"endpoint": "https://x.it", "keys": 3}])
def test_un_iscrizione_storta_e_un_400(client, persona, corpo):
    _entra(client, persona)
    risposta = client.post("/player/notifications/dispositivo", json=corpo)
    assert risposta.status_code == 400
    assert risposta.get_json()["error"]


def _scegli(client, criterio, valore, voluto):
    return client.post(
        "/player/notifications/avvisi/scelta",
        json={"criterio": criterio, "valore": valore, "voluto": voluto},
    )


def test_le_scelte_si_salvano_e_si_rivedono(client, persona):
    def accesi() -> int:
        pagina = client.get("/player/notifications/avvisi").get_data(as_text=True)
        return pagina.count(" checked")

    _entra(client, persona)
    all_inizio = accesi()
    assert _scegli(client, "gruppo", "aperte", False).status_code == 200
    assert _scegli(client, "giorno", "1", False).status_code == 200
    assert accesi() == all_inizio - 2
    assert _scegli(client, "giorno", "1", True).status_code == 200
    assert accesi() == all_inizio - 1


@pytest.mark.parametrize(
    "criterio, valore, voluto",
    [
        ("gruppo", "inventato", False),
        ("inventato", "1", False),
        (None, "1", False),
        ("giorno", "7", False),
        ("disciplina", "boccette", False),
        ("sala", "999999", False),
        ("giocatore", "x", False),
        ("giorno", "1", "no"),
    ],
)
def test_una_scelta_che_non_esiste_e_un_400(client, persona, criterio, valore, voluto):
    _entra(client, persona)
    assert _scegli(client, criterio, valore, voluto).status_code == 400
    assert PushService.esclusioni(persona.id) == set()


def test_toccare_l_avviso_legge_la_notifica_e_porta_alla_sfida(client, persona):
    notifica = _notifica(persona)
    _entra(client, persona)
    risposta = client.get(f"/player/notifications/{notifica.id}/apri")
    assert risposta.location.endswith("/match/")
    db.session.expire_all()
    assert notifica.status == NotificationStatus.READ


def test_l_avviso_di_un_altro_porta_alle_proprie_notifiche(client, isolated_players):
    notifica = _notifica(isolated_players[1])
    _entra(client, isolated_players[0])
    risposta = client.get(f"/player/notifications/{notifica.id}/apri")
    assert risposta.location.endswith("/player/notifications")
    db.session.expire_all()
    assert notifica.status == NotificationStatus.PENDING


def test_la_prova_dice_se_non_e_arrivata(client, persona, monkeypatch):
    _entra(client, persona)
    assert client.post("/player/notifications/avvisi/prova").status_code == 502

    client.post("/player/notifications/dispositivo", json=ISCRIZIONE)
    monkeypatch.setattr(push_sending, "webpush", lambda **_kw: None)
    assert client.post("/player/notifications/avvisi/prova").status_code == 200


def test_senza_chiave_del_server_le_pagine_non_ne_parlano(
    app, client, persona, monkeypatch
):
    monkeypatch.setitem(app.config, "VAPID_PRIVATE_KEY", None)
    _entra(client, persona)
    for pagina in ("/match/", "/player/notifications"):
        assert "avvisi" not in client.get(pagina).get_data(as_text=True).lower()
    assert client.get("/player/notifications/avvisi").status_code == 302
