"""
Event handlers for notification generation.

This module contains event handlers that listen to domain events and
generate appropriate notifications using the NotificationService.
This decouples domains from direct notification dependencies.

I testi si compongono nella lingua del destinatario (ADR-062): titoli e
pulsanti sono pigri, i messaggi fatti di pezzi sono funzioni che il servizio
delle notifiche chiama dentro quella lingua. Un orario si mostra nel fuso del
destinatario (ADR-043).
"""

from __future__ import annotations

import logging

from flask_babel import gettext as _, lazy_gettext as _l

from ..notification.services import NotificationService
from ..notification.models import NotificationType, NotificationPriority
from .base import EventBus
from .user_events import (
    DirectorRequestCreatedEvent,
    DirectorRequestProcessedEvent,
    VenueManagerRequestCreatedEvent,
    VenueManagerRequestProcessedEvent,
)
from .competition_events import (
    CompetitionCompletedEvent,
    DirectorAssignmentAddedEvent,
    DirectorAssignmentRemovedEvent,
)

logger = logging.getLogger(__name__)


class NotificationEventHandlers:
    """
    Event handlers for generating notifications from domain events.

    This class centralizes all notification logic and removes the need
    for individual services to directly import NotificationService.
    """

    @staticmethod
    def register_all_handlers() -> None:
        """Register all notification event handlers with the EventBus."""
        # User domain handlers
        EventBus.register_handler(
            DirectorRequestCreatedEvent,
            NotificationEventHandlers.handle_director_request_created,
            priority=10,
        )
        EventBus.register_handler(
            DirectorRequestProcessedEvent,
            NotificationEventHandlers.handle_director_request_processed,
            priority=10,
        )
        EventBus.register_handler(
            VenueManagerRequestCreatedEvent,
            NotificationEventHandlers.handle_venue_manager_request_created,
            priority=10,
        )
        EventBus.register_handler(
            VenueManagerRequestProcessedEvent,
            NotificationEventHandlers.handle_venue_manager_request_processed,
            priority=10,
        )

        # Competition domain handlers
        EventBus.register_handler(
            DirectorAssignmentAddedEvent,
            NotificationEventHandlers.handle_director_assignment_added,
            priority=10,
        )
        EventBus.register_handler(
            DirectorAssignmentRemovedEvent,
            NotificationEventHandlers.handle_director_assignment_removed,
            priority=10,
        )

        # Il giudizio dopo la gara (ADR-091): a gara conclusa, un avviso a
        # chi l'ha giocata.
        EventBus.register_handler(
            CompetitionCompletedEvent,
            NotificationEventHandlers.handle_competition_completed_giudizio,
            priority=10,
        )

        logger.info("Registered all notification event handlers")

    # User domain notification handlers

    @staticmethod
    def handle_director_request_created(event: DirectorRequestCreatedEvent) -> None:
        """Handle director request created by notifying admins."""
        try:
            # Notify all admins about the new director request
            for admin_id in event.admin_user_ids:
                NotificationService.create_notification(
                    user_id=admin_id,
                    notification_type=NotificationType.SYSTEM_ANNOUNCEMENT,
                    title=_l("Nuova Richiesta Direttore"),
                    message=_l(
                        "L'utente %(username)s ha richiesto di diventare direttore.",
                        username=event.username,
                    ),
                    priority=NotificationPriority.HIGH,
                    related_entities={
                        "request_id": event.request_id,
                        "user_id": event.user_id,
                        "username": event.username,
                    },
                    action_url="/admin/director_requests",
                    action_text=_l("Gestisci Richiesta"),
                )
            logger.info(
                f"Sent director request notifications for request {event.request_id}"
            )
        except Exception as e:
            logger.error(
                f"Error handling director request created event: {e}", exc_info=True
            )

    @staticmethod
    def handle_director_request_processed(event: DirectorRequestProcessedEvent) -> None:
        """Handle director request processed by notifying the requester."""
        try:
            from models.status_enum import DirectorRequestStatus

            approvata = event.status == DirectorRequestStatus.APPROVED.value
            if approvata:
                title = _l("Richiesta Direttore Approvata")
                priority = NotificationPriority.HIGH
            else:  # rejected
                title = _l("Richiesta Direttore Rifiutata")
                priority = NotificationPriority.NORMAL

            def message() -> str:
                if approvata:
                    testo = _(
                        "Congratulazioni! La tua richiesta di diventare "
                        "direttore è stata approvata."
                    )
                    if event.notes:
                        testo += " " + _("Note: %(note)s", note=event.notes)
                    return testo
                testo = _("La tua richiesta di diventare direttore è stata rifiutata.")
                if event.notes:
                    testo += " " + _("Motivo: %(motivo)s", motivo=event.notes)
                return (
                    testo
                    + " "
                    + _("Per maggiori informazioni, contatta l'amministratore.")
                )

            NotificationService.create_notification(
                user_id=event.user_id,
                notification_type=NotificationType.ACCOUNT_UPDATE,
                title=title,
                message=message,
                priority=priority,
                related_entities={
                    "request_id": event.request_id,
                    "status": event.status,
                    "processed_by_id": event.processed_by_id,
                },
            )
            logger.info(
                f"Sent director request {event.status} notification "
                f"to user {event.user_id}"
            )
        except Exception as e:
            logger.error(
                f"Error handling director request processed event: {e}", exc_info=True
            )

    @staticmethod
    def handle_venue_manager_request_created(
        event: VenueManagerRequestCreatedEvent,
    ) -> None:
        """Handle venue manager request created by notifying admins."""
        try:
            priority = (
                NotificationPriority.HIGH
                if event.is_contested
                else NotificationPriority.NORMAL
            )
            title = (
                _l("Nuova Richiesta Gestore (CONTESA)")
                if event.is_contested
                else _l("Nuova Richiesta Gestore")
            )

            def message() -> str:
                testo = _(
                    "L'utente %(username)s ha richiesto di gestire la sede "
                    "'%(sede)s'.",
                    username=event.username,
                    sede=event.venue_name,
                )
                testo += " " + _(
                    "Motivazione: %(motivazione)s", motivazione=event.motivation
                )
                if event.is_contested:
                    testo += " " + _(
                        "ATTENZIONE: Questa richiesta è contesa da altri "
                        "gestori esistenti."
                    )
                return testo

            # Notify all admins about the new venue manager request
            for admin_id in event.admin_user_ids:
                NotificationService.create_notification(
                    user_id=admin_id,
                    notification_type=NotificationType.SYSTEM_ANNOUNCEMENT,
                    title=title,
                    message=message,
                    priority=priority,
                    related_entities={
                        "request_id": event.request_id,
                        "user_id": event.user_id,
                        "username": event.username,
                        "venue_id": event.venue_id,
                        "venue_name": event.venue_name,
                        "is_contested": event.is_contested,
                    },
                    action_url="/admin/manager-requests",
                    action_text=_l("Gestisci Richiesta"),
                )
            logger.info(
                f"Sent venue manager request notifications for request "
                f"{event.request_id}"
            )
        except Exception as e:
            logger.error(
                f"Error handling venue manager request created event: {e}",
                exc_info=True,
            )

    @staticmethod
    def handle_venue_manager_request_processed(
        event: VenueManagerRequestProcessedEvent,
    ) -> None:
        """Handle venue manager request processed by notifying the requester."""
        try:
            sede = event.venue_name
            if event.status == "approved":
                title = _l("Richiesta Gestore '%(sede)s' Approvata", sede=sede)
                priority = NotificationPriority.HIGH
            elif event.status == "revoked":
                # Revoca di una gestione già attiva (non un rifiuto di richiesta):
                # VenueManagerService.revoke_venue_manager pubblica
                # status="revoked". Prima cadeva nell'else "rejected" → messaggio
                # fuorviante "richiesta ... rifiutata".
                title = _l("Gestione Sede '%(sede)s' Revocata", sede=sede)
                priority = NotificationPriority.NORMAL
            else:  # rejected
                title = _l("Richiesta Gestore '%(sede)s' Rifiutata", sede=sede)
                priority = NotificationPriority.NORMAL

            def message() -> str:
                contatta = _("Per maggiori informazioni, contatta l'amministratore.")
                if event.status == "approved":
                    testo = _(
                        "Congratulazioni! La tua richiesta di gestire la sede "
                        "'%(sede)s' è stata approvata.",
                        sede=sede,
                    )
                    if event.notes:
                        testo += " " + _("Note: %(note)s", note=event.notes)
                    return testo
                if event.status == "revoked":
                    testo = _(
                        "La gestione della sede '%(sede)s' ti è stata revocata.",
                        sede=sede,
                    )
                else:
                    testo = _(
                        "La tua richiesta di gestire la sede '%(sede)s' è stata "
                        "rifiutata.",
                        sede=sede,
                    )
                if event.notes:
                    testo += " " + _("Motivo: %(motivo)s", motivo=event.notes)
                return testo + " " + contatta

            NotificationService.create_notification(
                user_id=event.user_id,
                notification_type=NotificationType.ACCOUNT_UPDATE,
                title=title,
                message=message,
                priority=priority,
                related_entities={
                    "request_id": event.request_id,
                    "venue_id": event.venue_id,
                    "venue_name": event.venue_name,
                    "status": event.status,
                    "processed_by_id": event.processed_by_id,
                },
            )
            logger.info(
                f"Sent venue manager request {event.status} notification "
                f"to user {event.user_id}"
            )
        except Exception as e:
            logger.error(
                f"Error handling venue manager request processed event: {e}",
                exc_info=True,
            )

    # Competition domain notification handlers

    # Competition domain notification handlers (continued)

    @staticmethod
    def handle_director_assignment_added(event: DirectorAssignmentAddedEvent) -> None:
        """Handle director assignment added by notifying the director."""
        try:
            # Due frasi e non un'etichetta inserita: «della gara», ma «del
            # campionato». Prima usciva «della campionato».
            if event.entity_type == "gara":
                message = _l(
                    "Sei stato nominato co-direttore della gara '%(nome)s'",
                    nome=event.entity_name,
                )
                # Co-directors have admin access, so link to admin routes
                action_url = f"/admin/gara/{event.entity_id}"
                action_text = _l("Gestisci Gara")
            else:
                message = _l(
                    "Sei stato nominato co-direttore del campionato '%(nome)s'",
                    nome=event.entity_name,
                )
                action_url = f"/admin/campionato/{event.entity_id}"
                action_text = _l("Gestisci Campionato")

            NotificationService.create_notification(
                user_id=event.user_id,
                notification_type=NotificationType.ACCOUNT_UPDATE,
                title=_l("Nominato co-direttore"),
                message=message,
                priority=NotificationPriority.NORMAL,
                related_entities={
                    "entity_type": event.entity_type,
                    "entity_id": event.entity_id,
                    "entity_name": event.entity_name,
                    "assigned_by_id": event.assigned_by_id,
                },
                action_url=action_url,
                action_text=action_text,
            )
            logger.info(
                f"Sent director assignment added notification "
                f"to user {event.user_id}"
            )
        except Exception as e:
            logger.error(
                f"Error handling director assignment added event: {e}", exc_info=True
            )

    @staticmethod
    def handle_director_assignment_removed(
        event: DirectorAssignmentRemovedEvent,
    ) -> None:
        """Handle director assignment removed by notifying the director."""
        try:
            if event.entity_type == "gara":
                message = _l(
                    "Sei stato rimosso dal ruolo di co-direttore della gara '%(nome)s'",
                    nome=event.entity_name,
                )
                # Link to public view since user no longer has admin access
                action_url = f"/gara/{event.entity_id}"
                action_text = _l("Visualizza Gara")
            else:
                message = _l(
                    "Sei stato rimosso dal ruolo di co-direttore del campionato "
                    "'%(nome)s'",
                    nome=event.entity_name,
                )
                action_url = f"/campionato/{event.entity_id}"
                action_text = _l("Visualizza Campionato")

            NotificationService.create_notification(
                user_id=event.user_id,
                notification_type=NotificationType.ACCOUNT_UPDATE,
                title=_l("Rimosso da co-direttore"),
                message=message,
                priority=NotificationPriority.NORMAL,
                related_entities={
                    "entity_type": event.entity_type,
                    "entity_id": event.entity_id,
                    "entity_name": event.entity_name,
                    "removed_by_id": event.removed_by_id,
                },
                action_url=action_url,
                action_text=action_text,
            )
            logger.info(
                f"Sent director assignment removed notification "
                f"to user {event.user_id}"
            )
        except Exception as e:
            logger.error(
                f"Error handling director assignment removed event: {e}", exc_info=True
            )

    # Il giudizio dopo la gara (ADR-091)

    @staticmethod
    def handle_competition_completed_giudizio(
        event: CompetitionCompletedEvent,
    ) -> None:
        """A gara conclusa, chi l'ha giocata riceve «Com'è andata?».

        Chi riceve lo decide `chi_puo_giudicare`, la stessa funzione che dà
        il permesso alla route: un avviso a chi poi non può giudicare sarebbe
        un difetto che nessun test di un lato solo vede. Le gare di prova non
        si giudicano, e lì non parte niente.
        """
        try:
            from models.giudizio.service import avvisa_chi_puo_giudicare

            avvisa_chi_puo_giudicare(event.gara_id)
        except Exception as e:
            logger.error(
                f"Error handling competition completed event for giudizio: {e}",
                exc_info=True,
            )


# Auto-register handlers when module is imported
NotificationEventHandlers.register_all_handlers()
