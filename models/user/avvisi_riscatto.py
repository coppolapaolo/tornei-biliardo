"""Gli avvisi di una richiesta di riscatto (ADR-086).

Li mandano sia ``ClaimService``, quando la richiesta nasce e quando qualcuno la
decide, sia ``AttivazioneService``, quando il giocatore attiva da sé il suo
account e la richiesta si chiude senza che nessuno l'abbia decisa.
"""

from __future__ import annotations

import logging
from typing import Any, List

from flask_babel import lazy_gettext as _l

from models.base import db
from models.notification.models import (
    Notification,
    NotificationPriority,
    NotificationType,
)

from .cancellati import utente_anche_cancellato
from .claim_request import ClaimRequest
from .models import User

logger = logging.getLogger(__name__)


def notifica(user_ids: List[int], **kwargs: Any) -> None:
    """Una notifica del riscatto: se non parte, il riscatto va avanti lo stesso."""
    if not user_ids:
        return
    try:
        from models.notification.factory import NotificationFactory

        NotificationFactory.create_bulk_notification(
            user_ids=list(user_ids), continue_on_error=True, **kwargs
        )
    except Exception:  # pragma: no cover - le notifiche non bloccano mai
        logger.warning("Notifica del riscatto non inviata", exc_info=True)


def avvisa_destinatari(
    richiesta: ClaimRequest, claimant: Any, placeholder: User
) -> None:
    notifica(
        [r.recipient_id for r in richiesta.recipients],
        notification_type=NotificationType.CLAIM_REQUEST_RECEIVED,
        title=_l("Richiesta di riscatto"),
        message=_l(
            "%(chi)s dice di essere %(giocatore)s e chiede le sue partite.",
            chi=claimant.username,
            giocatore=placeholder.username,
        ),
        priority=NotificationPriority.NORMAL,
        action_url=f"/riscatti/{richiesta.id}",
        action_text=_l("Decidi"),
    )


def risolvi_avvisi_ai_destinatari(richiesta: ClaimRequest) -> None:
    """L'avviso «Decidi» ai destinatari non chiede più niente: si segna letto.

    Vale per ogni chiusura — conferma, rifiuto, ritiro — e per **tutti** i
    destinatari, anche quelli che non hanno deciso: con più admin, uno
    decide e gli altri non devono trovarsi un «Decidi» ancora acceso.
    """
    avvisi = Notification.query.filter(
        Notification.user_id.in_(  # type: ignore[attr-defined]
            [r.recipient_id for r in richiesta.recipients]
        ),
        Notification.notification_type == NotificationType.CLAIM_REQUEST_RECEIVED,
        Notification.action_url == f"/riscatti/{richiesta.id}",
    ).all()
    for avviso in avvisi:
        avviso.mark_as_read()
    db.session.flush()


def avvisa_del_ritiro(richiesta: ClaimRequest) -> None:
    """Un avviso leggero a chi doveva decidere: non c'è più niente da fare."""
    claimant = db.session.get(User, richiesta.claimant_id)
    notifica(
        [r.recipient_id for r in richiesta.recipients],
        notification_type=NotificationType.CLAIM_REQUEST_WITHDRAWN,
        title=_l("Riscatto ritirato"),
        message=_l(
            "%(chi)s ha ritirato la richiesta di riscatto di %(giocatore)s: "
            "non c'è più niente da decidere.",
            chi=claimant.username if claimant else "",
            giocatore=richiesta.nome_giocatore,
        ),
        priority=NotificationPriority.LOW,
        action_url=f"/riscatti/{richiesta.id}",
        action_text=_l("Vedi la richiesta"),
    )


def avvisa_chi_ha_chiesto(richiesta: ClaimRequest, approvata: bool) -> None:
    placeholder = utente_anche_cancellato(richiesta.placeholder_id)
    nome = (
        (placeholder.previous_username or placeholder.username) if placeholder else ""
    )
    if approvata:
        messaggio = _l(
            "Riscatto confermato: le partite di %(giocatore)s ora sono tue.",
            giocatore=nome,
        )
    else:
        messaggio = _l(
            "Il riscatto di %(giocatore)s non è stato confermato.",
            giocatore=nome,
        )
    notifica(
        [richiesta.claimant_id],
        notification_type=NotificationType.CLAIM_REQUEST_PROCESSED,
        title=_l("Esito del riscatto"),
        message=messaggio,
        priority=NotificationPriority.HIGH,
        action_url=f"/riscatti/{richiesta.id}",
        action_text=_l("Vedi la richiesta"),
    )


def avvisa_dell_attivazione(richiesta: ClaimRequest, giocatore: User) -> None:
    """A chi aveva chiesto: il giocatore ha attivato da sé il suo account."""
    notifica(
        [richiesta.claimant_id],
        notification_type=NotificationType.CLAIM_REQUEST_PROCESSED,
        title=_l("Esito del riscatto"),
        message=_l(
            "%(giocatore)s ha attivato il suo account dall'indirizzo email "
            "con cui era stato registrato: la tua richiesta di riscatto è "
            "chiusa.",
            giocatore=giocatore.username,
        ),
        priority=NotificationPriority.HIGH,
        action_url=f"/riscatti/{richiesta.id}",
        action_text=_l("Vedi la richiesta"),
    )
