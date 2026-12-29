"""Dispositivi e scelte di chi riceve gli avvisi push (ADR-114)."""

from __future__ import annotations

import base64
import binascii
from typing import Set, Tuple
from urllib.parse import urlsplit

from flask_babel import gettext as _

from models.exceptions import ValidationError

from ..base import db
from ..transaction.manager import transactional
from .models import Notification
from .push_kinds import gruppo_di
from .push_models import CriterioEsclusione, PushExclusion, PushSubscription

#: I servizi di push dei browser. Il server spedisce all'indirizzo che il
#: browser gli ha dato: senza questo elenco chiunque potrebbe fargli chiamare
#: un indirizzo a sua scelta.
SERVIZI_DI_PUSH = (
    "fcm.googleapis.com",
    "push.apple.com",
    "push.services.mozilla.com",
    "notify.windows.com",
)

_LUNGHEZZA_P256DH = 65
_LUNGHEZZA_AUTH = 16


def _e_un_servizio_di_push(endpoint: str) -> bool:
    try:
        indirizzo = urlsplit(endpoint)
        porta = indirizzo.port
    except ValueError:
        return False
    host = indirizzo.hostname or ""
    return (
        indirizzo.scheme == "https"
        and porta in (None, 443)
        and any(host == s or host.endswith(f".{s}") for s in SERVIZI_DI_PUSH)
    )


def _byte_della_chiave(chiave: str) -> int:
    """Quanti byte porta una chiave base64url; 0 se non è leggibile."""
    try:
        return len(base64.urlsafe_b64decode(chiave + "=" * (-len(chiave) % 4)))
    except (binascii.Error, ValueError):
        return 0


class PushService:
    """Registra i dispositivi e tiene le scelte su quali avvisi ricevere."""

    @staticmethod
    @transactional(domain="notification")
    def registra(
        user_id: int, endpoint: str, p256dh: str, auth: str
    ) -> PushSubscription:
        """Ricorda che questo dispositivo riceve gli avvisi di ``user_id``.

        Ripeterla non crea doppioni: se il dispositivo c'è già passa a chi lo
        sta usando ora, con le chiavi nuove.

        Raises:
            ValidationError: se l'indirizzo o le chiavi non sono di un browser.
        """
        if (
            not _e_un_servizio_di_push(endpoint)
            or _byte_della_chiave(p256dh) != _LUNGHEZZA_P256DH
            or _byte_della_chiave(auth) != _LUNGHEZZA_AUTH
        ):
            raise ValidationError(_("Questo browser non può ricevere gli avvisi."))

        dispositivo = PushSubscription.query.filter_by(endpoint=endpoint).first()
        if dispositivo is None:
            dispositivo = PushSubscription(endpoint=endpoint)
            db.session.add(dispositivo)
        dispositivo.user_id = user_id
        dispositivo.p256dh = p256dh
        dispositivo.auth = auth
        db.session.flush()
        return dispositivo

    @staticmethod
    @transactional(domain="notification")
    def dimentica(user_id: int, dispositivo_id: int) -> None:
        """Toglie un dispositivo, se è di ``user_id``."""
        PushSubscription.query.filter_by(id=dispositivo_id, user_id=user_id).delete()

    @staticmethod
    def dispositivi_di(user_id: int) -> list[PushSubscription]:
        """I dispositivi su cui ``user_id`` riceve gli avvisi."""
        return PushSubscription.query.filter_by(user_id=user_id).all()

    @staticmethod
    def esclusioni(user_id: int) -> Set[Tuple[str, str]]:
        """Ciò che ``user_id`` ha tolto, come coppie criterio e valore."""
        return {
            (riga.criterio, riga.valore)
            for riga in PushExclusion.query.filter_by(user_id=user_id)
        }

    @staticmethod
    @transactional(domain="notification")
    def scegli(
        user_id: int, criterio: CriterioEsclusione, valore: str, voluto: bool
    ) -> None:
        """Toglie dal telefono gli avvisi con questo tratto, o li rimette.

        Riguarda solo il telefono: nell'app le notifiche arrivano comunque.
        Ripeterla non cambia niente.
        """
        scelta = {"user_id": user_id, "criterio": criterio.value, "valore": valore}
        riga = PushExclusion.query.filter_by(**scelta).first()
        if voluto and riga is not None:
            db.session.delete(riga)
        elif not voluto and riga is None:
            db.session.add(PushExclusion(**scelta))

    @staticmethod
    def vuole(notifica: Notification) -> bool:
        """Se chi riceve la notifica la vuole anche sul telefono.

        Basta un tratto tolto perché l'avviso non parta. I tratti li scrive
        sulla notifica chi la crea; senza, conta solo il gruppo.
        """
        gruppo = gruppo_di(notifica.notification_type)
        tratti = notifica.get_related_entities().get("tratti", {})
        return PushService.esclusioni(notifica.user_id).isdisjoint(
            {(CriterioEsclusione.GRUPPO.value, gruppo.chiave), *tratti.items()}
        )
