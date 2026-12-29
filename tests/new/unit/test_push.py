"""Gli avvisi push: dispositivi, scelte, spedizione (ADR-114)."""

from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import pytest
import requests
from pywebpush import WebPushException

from models.base import db
from models.exceptions import ValidationError
from models.notification import push_sending
from models.notification.models import NotificationType
from models.notification.push_kinds import GRUPPI, gruppo_di
from models.notification.push_models import CriterioEsclusione, PushSubscription
from models.notification.push_service import PushService
from models.notification.services import NotificationService
from models.transaction.manager import savepoint, transactional
from scripts.genera_chiave_push import genera_chiave

pytestmark = pytest.mark.unit


def _b64(quanti_byte: int) -> str:
    return base64.urlsafe_b64encode(b"\x04" * quanti_byte).rstrip(b"=").decode()


def _registra(user, nome="telefono") -> PushSubscription:
    return PushService.registra(
        user.id, f"https://fcm.googleapis.com/fcm/send/{nome}", _b64(65), _b64(16)
    )


def _notifica(user, tipo=NotificationType.MATCH_PROPOSAL):
    return NotificationService.create_notification(
        user_id=user.id, notification_type=tipo, title="Sfida", message="Giochiamo?"
    )


@pytest.fixture
def chiave(app, monkeypatch):
    monkeypatch.setitem(app.config, "VAPID_PRIVATE_KEY", genera_chiave())


@pytest.fixture
def in_partenza(chiave, monkeypatch) -> list[set[int]]:
    """Gli id che il salvataggio affida al thread, senza farlo partire."""
    partiti: list[set[int]] = []
    monkeypatch.setattr(push_sending, "_in_un_thread", partiti.append)
    return partiti


@pytest.fixture
def spediti(in_partenza, monkeypatch) -> list[dict]:
    """Le chiamate al servizio di push, che rispondono sempre bene."""
    chiamate: list[dict] = []
    monkeypatch.setattr(push_sending, "webpush", lambda **kw: chiamate.append(kw))
    return chiamate


# ── I dispositivi ────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://localhost/x",
        "https://fcm.googleapis.com.esempio.it/x",
        "https://malfcm.googleapis.com/x",
        "https://fcm.googleapis.com@10.0.0.1/x",
        "",
    ],
)
def test_si_spedisce_solo_ai_servizi_di_push(isolated_players, endpoint):
    with pytest.raises(ValidationError):
        PushService.registra(isolated_players[0].id, endpoint, _b64(65), _b64(16))


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/a",
        "https://web.push.apple.com/a",
        "https://updates.push.services.mozilla.com/wpush/v2/a",
        "https://wns2-am3p.notify.windows.com/w/?token=a",
    ],
)
def test_i_browser_veri_si_registrano(isolated_players, endpoint):
    dispositivo = PushService.registra(
        isolated_players[0].id, endpoint, _b64(65), _b64(16)
    )
    assert dispositivo.id is not None


@pytest.mark.parametrize("p256dh, auth", [(_b64(10), _b64(16)), (_b64(65), "é")])
def test_chiavi_illeggibili_si_rifiutano(isolated_players, p256dh, auth):
    with pytest.raises(ValidationError):
        PushService.registra(
            isolated_players[0].id, "https://web.push.apple.com/a", p256dh, auth
        )


def test_lo_stesso_telefono_passa_a_chi_lo_usa_ora(isolated_players):
    prima, dopo = isolated_players[:2]
    _registra(prima)
    _registra(dopo)

    assert PushService.dispositivi_di(prima.id) == []
    assert len(PushService.dispositivi_di(dopo.id)) == 1


def test_nessuno_toglie_il_telefono_di_un_altro(isolated_players):
    mio, altro = isolated_players[:2]
    dispositivo = _registra(mio)

    PushService.dimentica(altro.id, dispositivo.id)
    assert len(PushService.dispositivi_di(mio.id)) == 1
    PushService.dimentica(mio.id, dispositivo.id)
    assert PushService.dispositivi_di(mio.id) == []


def test_chi_cancella_l_account_non_riceve_piu_niente(isolated_players):
    persona = isolated_players[0]
    _registra(persona)
    persona.anonymize()
    db.session.commit()
    assert PushSubscription.query.count() == 0


# ── Le scelte ────────────────────────────────────────────────────────────────


def _togli(user, valore, criterio=CriterioEsclusione.GRUPPO):
    PushService.scegli(user.id, criterio, valore, voluto=False)


def test_all_inizio_non_e_tolto_niente(isolated_players):
    assert PushService.esclusioni(isolated_players[0].id) == set()


def test_si_toglie_e_si_rimette_quante_volte_si_vuole(isolated_players):
    persona, altro = isolated_players[:2]
    gruppo = CriterioEsclusione.GRUPPO

    _togli(persona, "aperte")
    _togli(persona, "aperte")
    assert PushService.esclusioni(persona.id) == {("gruppo", "aperte")}
    assert PushService.esclusioni(altro.id) == set()

    PushService.scegli(persona.id, gruppo, "aperte", voluto=True)
    PushService.scegli(persona.id, gruppo, "aperte", voluto=True)
    assert PushService.esclusioni(persona.id) == set()


def test_un_tipo_sta_in_un_gruppo_solo():
    tipi = [tipo for gruppo in GRUPPI for tipo in gruppo.tipi]
    assert sorted(t.name for t in tipi) == sorted(t.name for t in NotificationType)
    assert gruppo_di(NotificationType.ROLE_GRANTED).chiave == "resto"


def test_scegliere_non_tocca_la_cancellazione_automatica(isolated_players):
    """Sta sulla preferenza degli annunci: crearla vuota la spegnerebbe."""
    persona = isolated_players[0]
    prima = NotificationService.get_global_auto_delete_days(persona.id)
    _togli(persona, "resto")
    assert NotificationService.get_global_auto_delete_days(persona.id) == prima


# ── Quando si parte ──────────────────────────────────────────────────────────


def test_si_parte_a_salvataggio_fatto(isolated_players, in_partenza):
    notifiche = []

    @transactional(domain="notification")
    def servizio():
        notifiche.append(_notifica(isolated_players[0]))
        assert in_partenza == []

    servizio()
    assert in_partenza == [{notifiche[0].id}]


def test_un_salvataggio_annullato_non_avvisa_nessuno(isolated_players, in_partenza):
    @transactional(domain="notification")
    def servizio():
        _notifica(isolated_players[0])
        raise ValueError("ripensamento")

    with pytest.raises(ValueError):
        servizio()
    db.session.commit()
    assert in_partenza == []


def test_un_savepoint_annullato_non_perde_gli_altri_avvisi(
    isolated_players, in_partenza
):
    notifiche = []

    @transactional(domain="notification")
    def servizio():
        notifiche.append(_notifica(isolated_players[0]))
        with pytest.raises(ValueError):
            with savepoint():
                raise ValueError("solo questo pezzo")

    servizio()
    assert in_partenza == [{notifiche[0].id}]


@pytest.mark.parametrize("tipo", list(NotificationType))
def test_ogni_notifica_va_anche_sul_telefono(isolated_players, in_partenza, tipo):
    notifica = _notifica(isolated_players[0], tipo)
    assert in_partenza == [{notifica.id}]


def test_una_competizione_di_prova_resta_nell_app(
    isolated_players, in_partenza, monkeypatch
):
    monkeypatch.setattr("models.prova.guard.gara_e_di_prova", lambda _id: True)
    notifica = NotificationService.create_notification(
        user_id=isolated_players[0].id,
        notification_type=NotificationType.TOURNAMENT_REGISTRATION,
        title="Gara",
        message="Iscritto",
        related_entities={"gara_id": 1},
    )
    assert notifica is not None
    assert in_partenza == []


def test_senza_chiave_del_server_non_parte_niente(isolated_players, monkeypatch):
    partiti: list = []
    monkeypatch.setattr(push_sending, "_in_un_thread", partiti.append)
    _notifica(isolated_players[0])
    assert partiti == []


# ── Che cosa parte ───────────────────────────────────────────────────────────


def test_arriva_su_ogni_dispositivo_di_chi_la_riceve(isolated_players, spediti):
    persona, altro = isolated_players[:2]
    _registra(persona, "telefono")
    _registra(persona, "computer")
    _registra(altro, "estraneo")
    notifica = _notifica(persona)

    assert push_sending.spedisci_notifiche({notifica.id}) == 2

    indirizzi = {c["subscription_info"]["endpoint"] for c in spediti}
    assert {i.rsplit("/", 1)[1] for i in indirizzi} == {"telefono", "computer"}
    assert json.loads(spediti[0]["data"]) == {
        "titolo": "Sfida",
        "testo": "Giochiamo?",
        "url": f"/player/notifications/{notifica.id}/apri",
        "segno": f"notifica-{notifica.id}",
    }


def test_un_gruppo_spento_resta_nell_app_e_non_va_sul_telefono(
    isolated_players, spediti
):
    persona = isolated_players[0]
    _registra(persona)
    _togli(persona, "aperte")

    aperta = _notifica(persona, NotificationType.MATCH_OPEN_PROPOSAL)
    invito = _notifica(persona, NotificationType.MATCH_PROPOSAL)

    assert aperta is not None
    assert push_sending.spedisci_notifiche({aperta.id, invito.id}) == 1
    assert f"/{invito.id}/" in spediti[0]["data"]


def test_un_promemoria_vecchio_non_arriva(isolated_players, spediti):
    persona = isolated_players[0]
    _registra(persona)
    promemoria = _notifica(persona, NotificationType.MATCH_REMINDER)
    push_sending.spedisci_notifiche({promemoria.id})
    assert spediti[0]["ttl"] == 2 * 3600


@pytest.mark.parametrize("stato, resta", [(404, 0), (410, 0), (403, 1), (500, 1)])
def test_si_dimentica_solo_il_dispositivo_sparito(
    isolated_players, in_partenza, monkeypatch, stato, resta
):
    persona = isolated_players[0]
    _registra(persona)
    notifica = _notifica(persona)

    def rifiuta(**_kw):
        raise WebPushException("no", response=SimpleNamespace(status_code=stato))

    monkeypatch.setattr(push_sending, "webpush", rifiuta)
    assert push_sending.spedisci_notifiche({notifica.id}) == 0
    assert len(PushService.dispositivi_di(persona.id)) == resta


def test_la_rete_che_manca_su_uno_non_ferma_gli_altri(
    isolated_players, in_partenza, monkeypatch
):
    persona = isolated_players[0]
    _registra(persona, "irraggiungibile")
    _registra(persona, "buono")
    notifica = _notifica(persona)

    def spedisci(subscription_info, **_kw):
        if subscription_info["endpoint"].endswith("irraggiungibile"):
            raise requests.ConnectionError()

    monkeypatch.setattr(push_sending, "webpush", spedisci)
    assert push_sending.spedisci_notifiche({notifica.id}) == 1
    assert len(PushService.dispositivi_di(persona.id)) == 2


def test_il_messaggio_vero_e_cifrato_e_firmato(isolated_players, chiave, monkeypatch):
    """Con la libreria vera: cambia solo l'ultimo passo, la rete."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    richieste = []

    def post(url, data=None, headers=None, **_kw):
        richieste.append((url, data, headers))
        return SimpleNamespace(status_code=201, text="", reason="", headers={})

    monkeypatch.setattr("pywebpush.requests.post", post)
    monkeypatch.setattr(push_sending, "_in_un_thread", lambda _ids: None)
    punto = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    )
    persona = isolated_players[0]
    PushService.registra(
        persona.id,
        "https://web.push.apple.com/abc",
        base64.urlsafe_b64encode(punto).decode(),
        _b64(16),
    )
    notifica = _notifica(persona)

    assert push_sending.spedisci_notifiche({notifica.id}) == 1
    url, corpo, intestazioni = richieste[0]
    intestazioni = {k.lower(): v for k, v in intestazioni.items()}
    assert url == "https://web.push.apple.com/abc"
    assert b"Giochiamo" not in corpo
    assert (push_sending.chiave_pubblica() or "") in intestazioni["authorization"]
    assert intestazioni["urgency"] == "high"
