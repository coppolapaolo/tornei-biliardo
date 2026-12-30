"""La spedizione degli avvisi push (ADR-114).

Una notifica si spedisce **dopo** il salvataggio che l'ha creata, in un thread:
prima potrebbe ancora essere annullata, e una chiamata di rete dentro la
transazione fermerebbe tutte le altre scritture (ADR-106).

Se la spedizione non riesce non si ritenta: la notifica è già nell'app, e un
avviso che arriva tardi confonde più di uno che manca.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Collection, Dict, List

import requests
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from flask import Flask, current_app
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from sqlalchemy import event
from sqlalchemy.orm import Session

from ..base import db
from ..salute.consegne import Canale, annota_mancate
from ..transaction.manager import transactional
from .models import Notification
from .push_kinds import UN_GIORNO, gruppo_di
from .push_models import PushSubscription
from .push_service import PushService

logger = logging.getLogger(__name__)

_IN_ATTESA = "push_in_attesa"
_ATTESA_RETE_SECONDI = 5
_TESTO_MASSIMO = 300
#: Il servizio di push risponde così quando il permesso è stato tolto o l'app
#: cancellata: quel dispositivo non riceverà mai più niente.
_DISPOSITIVO_SPARITO = (404, 410)


@dataclass(frozen=True)
class Avviso:
    """Quello che compare sul telefono."""

    titolo: str
    testo: str
    url: str
    #: Due avvisi con lo stesso segno si sostituiscono invece di sommarsi.
    segno: str
    valido_per_secondi: int = UN_GIORNO

    def in_json(self) -> str:
        return json.dumps(
            {
                "titolo": self.titolo,
                "testo": self.testo[:_TESTO_MASSIMO],
                "url": self.url,
                "segno": self.segno,
            }
        )


# ── La chiave del server ─────────────────────────────────────────────────────


def _chiave_privata() -> str | None:
    return current_app.config.get("VAPID_PRIVATE_KEY")


def push_attivo() -> bool:
    """Se il server ha la chiave con cui firma gli avvisi."""
    return bool(_chiave_privata())


@lru_cache(maxsize=1)
def _pubblica_da_privata(privata: str) -> str:
    punto = Vapid.from_string(privata).public_key.public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    return base64.urlsafe_b64encode(punto).rstrip(b"=").decode()


def chiave_pubblica() -> str | None:
    """La metà pubblica della chiave, che il browser vuole per iscriversi."""
    privata = _chiave_privata()
    return _pubblica_da_privata(privata) if privata else None


# ── Dopo il salvataggio ──────────────────────────────────────────────────────


def accoda(notifica: Notification) -> None:
    """Segna una notifica da spedire quando la transazione sarà salvata."""
    if not push_attivo():
        return
    db.session.flush()
    db.session.info.setdefault(_IN_ATTESA, set()).add(notifica.id)


def _dopo_il_commit(session: Session) -> None:
    # L'evento scatta anche quando si rilascia un savepoint: lì niente è ancora
    # salvato davvero.
    if session.in_nested_transaction():
        return
    in_attesa = session.info.pop(_IN_ATTESA, None)
    if in_attesa:
        _in_un_thread(in_attesa)


def _dopo_il_rollback(session: Session) -> None:
    # Annullato solo un savepoint, le notifiche nate fuori restano da spedire;
    # quelle nate dentro non esistono più e `_consegne` non le trova.
    if not session.in_nested_transaction():
        session.info.pop(_IN_ATTESA, None)


def registra_ascoltatore() -> None:
    """Aggancia la spedizione al salvataggio di ogni sessione. Idempotente."""
    if not event.contains(Session, "after_commit", _dopo_il_commit):
        event.listen(Session, "after_commit", _dopo_il_commit)
        event.listen(Session, "after_rollback", _dopo_il_rollback)


def _in_un_thread(notifiche_ids: Collection[int]) -> None:
    app = current_app._get_current_object()  # type: ignore[attr-defined]
    # Non è `daemon`: il promemoria parte da uno scheduled task, che finirebbe
    # prima della spedizione. Le attese di rete hanno un limite.
    threading.Thread(target=_lavora, args=(app, notifiche_ids)).start()


def _lavora(app: Flask, notifiche_ids: Collection[int]) -> None:
    with app.app_context():
        try:
            spedisci_notifiche(notifiche_ids)
        except Exception:
            logger.exception("Avvisi push non spediti")


# ── La spedizione ────────────────────────────────────────────────────────────


def spedisci_notifiche(notifiche_ids: Collection[int]) -> int:
    """Spedisce le notifiche a chi le vuole sul telefono. Quante consegne."""
    # Le righe si leggono tutte prima di toccare la rete.
    consegne = [
        (dispositivo, avviso)
        for notifica in Notification.query.filter(
            Notification.id.in_(notifiche_ids)
        ).all()
        for avviso in [_avviso_di(notifica)]
        if PushService.vuole(notifica)
        for dispositivo in PushSubscription.query.filter_by(user_id=notifica.user_id)
    ]
    return _spedisci(consegne)


def spedisci_prova(user_id: int, avviso: Avviso) -> int:
    """Un avviso di prova ai dispositivi di ``user_id``. Quante consegne."""
    dispositivi = PushSubscription.query.filter_by(user_id=user_id).all()
    return _spedisci([(dispositivo, avviso) for dispositivo in dispositivi])


def _avviso_di(notifica: Notification) -> Avviso:
    return Avviso(
        titolo=notifica.title,
        testo=notifica.message,
        # Niente `url_for`: qui non c'è una richiesta.
        url=f"/player/notifications/{notifica.id}/apri",
        segno=f"notifica-{notifica.id}",
        valido_per_secondi=gruppo_di(notifica.notification_type).valido_per_secondi,
    )


def _spedisci(consegne: List[tuple[PushSubscription, Avviso]]) -> int:
    arrivate = 0
    spariti = set()
    mancate: List[str] = []
    for dispositivo, avviso in consegne:
        if dispositivo.id in spariti:
            continue
        try:
            _consegna(dispositivo, avviso)
            arrivate += 1
        except WebPushException as errore:
            stato = getattr(errore.response, "status_code", None)
            if stato in _DISPOSITIVO_SPARITO:
                spariti.add(dispositivo.id)
            else:
                logger.error("Avviso push rifiutato (stato %s): %s", stato, errore)
                mancate.append(f"stato {stato}")
        except requests.RequestException as errore:
            logger.warning("Servizio di push non raggiunto: %s", type(errore).__name__)
            mancate.append(type(errore).__name__)
    annota_mancate(Canale.PUSH, mancate)
    if spariti:
        _togli(spariti)
    return arrivate


def _consegna(dispositivo: PushSubscription, avviso: Avviso) -> None:
    dove: Dict[str, Any] = {
        "endpoint": dispositivo.endpoint,
        "keys": {"p256dh": dispositivo.p256dh, "auth": dispositivo.auth},
    }
    webpush(
        subscription_info=dove,
        data=avviso.in_json(),
        vapid_private_key=_chiave_privata(),
        # Un dizionario nuovo ogni volta: la libreria ci scrive il destinatario.
        vapid_claims={"sub": current_app.config["VAPID_CONTACT"]},
        ttl=avviso.valido_per_secondi,
        # Sveglia anche un telefono fermo in tasca.
        headers={"Urgency": "high"},
        timeout=_ATTESA_RETE_SECONDI,
    )


@transactional(domain="notification")
def _togli(dispositivi_ids: Collection[int]) -> None:
    PushSubscription.query.filter(PushSubscription.id.in_(dispositivi_ids)).delete()
