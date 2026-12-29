"""
Notification Factory for standardizing notification creation patterns.

This module provides a centralized factory for creating notifications with
standardized error handling, logging, and common patterns used throughout
the application.

I testi arrivano **da comporre** (ADR-062): stringhe pigre (``lazy_gettext``)
o funzioni senza argomenti, che ``NotificationService.create_notification``
risolve nella lingua di ciascun destinatario. Un testo solo per N destinatari
produce così N traduzioni, e nessuno legge nella lingua di chi ha premuto il
pulsante.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional, Dict, Any, Union, TYPE_CHECKING

from flask_babel import gettext as _, lazy_gettext as _l

from utils.lingua import TestoNotifica, data_ora_per

from .services import NotificationService
from .models import NotificationType, NotificationPriority

if TYPE_CHECKING:
    from .models import Notification

logger = logging.getLogger(__name__)


class NotificationFactory:
    """
    Factory for creating notifications with standardized patterns.

    This factory centralizes notification creation logic and provides
    standardized error handling, logging, and bulk operation support
    to reduce code duplication across the application.
    """

    @staticmethod
    def create_admin_notification(
        admin_user_ids: List[int],
        title: TestoNotifica,
        message: TestoNotifica,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        related_entities: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
        action_text: Optional[TestoNotifica] = None,
    ) -> List[Optional[Notification]]:
        """
        Create notifications for multiple admin users.

        Args:
            admin_user_ids: List of admin user IDs to notify
            title: Notification title, da comporre per ciascun destinatario
            message: Notification message, da comporre per ciascun destinatario
            priority: Notification priority level
            related_entities: Optional related data
            action_url: Optional action URL
            action_text: Optional action button text

        Returns:
            List of created notifications (or None for failed notifications)
        """
        notifications = []

        for admin_id in admin_user_ids:
            try:
                notification = NotificationService.create_notification(
                    user_id=admin_id,
                    notification_type=NotificationType.SYSTEM_ANNOUNCEMENT,
                    title=title,
                    message=message,
                    priority=priority,
                    related_entities=related_entities,
                    action_url=action_url,
                    action_text=action_text,
                )
                notifications.append(notification)
                logger.debug("Created admin notification for user %s", admin_id)
            except Exception as e:
                logger.error(
                    f"Failed to create admin notification for user {admin_id}: {e}",
                    exc_info=True,
                )
                notifications.append(None)

        return notifications

    @staticmethod
    def create_bulk_notification(
        user_ids: List[int],
        notification_type: NotificationType,
        title: TestoNotifica,
        message: TestoNotifica,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        related_entities: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
        action_text: Optional[TestoNotifica] = None,
        continue_on_error: bool = True,
    ) -> List[Optional[Notification]]:
        """
        Create notifications for multiple users with error handling.

        Args:
            user_ids: List of user IDs to notify
            notification_type: Type of notification
            title: Notification title, da comporre per ciascun destinatario
            message: Notification message, da comporre per ciascun destinatario
            priority: Notification priority level
            related_entities: Optional related data
            action_url: Optional action URL
            action_text: Optional action button text
            continue_on_error: Whether to continue if individual notifications fail

        Returns:
            List of created notifications (or None for failed notifications)
        """
        notifications = []
        failed_count = 0

        for user_id in user_ids:
            try:
                notification = NotificationService.create_notification(
                    user_id=user_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    priority=priority,
                    related_entities=related_entities,
                    action_url=action_url,
                    action_text=action_text,
                )
                notifications.append(notification)
                logger.debug(
                    "Created %s notification for user %s", notification_type, user_id
                )
            except Exception as e:
                failed_count += 1
                logger.error(
                    f"Failed to create notification for user {user_id}: {e}",
                    exc_info=True,
                )
                notifications.append(None)

                if not continue_on_error:
                    logger.error(
                        (
                            f"Stopping bulk notification creation after error for user "
                            f"{user_id}"
                        )
                    )
                    break

        if failed_count > 0:
            logger.warning(
                (
                    f"Bulk notification completed with {failed_count} failures out of "
                    f"{len(user_ids)} users"
                )
            )
        else:
            logger.info(
                f"Successfully created notifications for all {len(user_ids)} users"
            )

        return notifications

    @staticmethod
    def create_tournament_notification(
        user_ids: List[int],
        tournament_name: str,
        message_template: TestoNotifica,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        tournament_id: Optional[int] = None,
    ) -> List[Optional[Notification]]:
        """
        Create tournament-related notifications for multiple users.

        Args:
            user_ids: List of user IDs to notify
            tournament_name: Name of the tournament
            message_template: il messaggio. Una stringa semplice con
                ``{tournament_name}`` viene formattata col nome della gara; un
                testo pigro o una funzione porta già i suoi parametri e si
                compone nella lingua di ciascun destinatario (ADR-062)
            priority: Notification priority level
            tournament_id: Optional tournament ID for action URL

        Returns:
            List of created notifications
        """
        message: TestoNotifica = message_template
        if isinstance(message_template, str):
            message = message_template.format(tournament_name=tournament_name)
        action_url = f"/gara/{tournament_id}" if tournament_id else None

        return NotificationFactory.create_bulk_notification(
            user_ids=user_ids,
            notification_type=NotificationType.TOURNAMENT_REGISTRATION,
            title=_l("Aggiornamento Gara"),
            message=message,
            priority=priority,
            related_entities=(
                {"tournament_id": tournament_id, "tournament_name": tournament_name}
                if tournament_id
                else None
            ),
            action_url=action_url,
            action_text=_l("Visualizza Gara") if action_url else None,
        )

    @staticmethod
    def create_match_notification(
        user_id: int,
        match_type: str,  # "proposal", "another_date", "accepted", "completed"
        player_names: List[str],
        location_name: Optional[str] = None,
        scheduled_time: Optional[Union[str, datetime]] = None,
        notes: Optional[str] = None,
        match_id: Optional[int] = None,
        proposal_id: Optional[int] = None,
        tratti: Optional[Dict[str, str]] = None,
    ) -> Optional[Notification]:
        """
        Create match-related notification with standardized content.

        Args:
            user_id: User ID to notify
            match_type: Type of match event ("proposal", "accepted", "completed")
            player_names: Names of players involved; un nome vuoto diventa
                «Un giocatore», nella lingua del destinatario
            location_name: Optional location name
            scheduled_time: orario della partita. Un ``datetime`` (naive UTC)
                si mostra nel fuso del destinatario (ADR-043); una stringa passa
                com'è
            notes: Optional additional notes
            match_id: Optional match ID for action URL
            proposal_id: Optional proposal ID for action URL
            tratti: ciò per cui il destinatario può non volerla sul telefono
                (``PushService.vuole``)

        Returns:
            Created notification or None if failed
        """
        # Determine notification type and content based on match_type
        type_map = {
            "proposal": NotificationType.MATCH_PROPOSAL,
            "another_date": NotificationType.MATCH_PROPOSAL,
            "accepted": NotificationType.MATCH_ACCEPTED,
            "completed": NotificationType.TOURNAMENT_RESULTS,  # closest available
        }

        titoli = {
            "proposal": _l("Nuova Proposta di Partita"),
            "another_date": _l("Ti propone un'altra data"),
            "accepted": _l("Proposta Accettata!"),
            "completed": _l("Partita Completata"),
        }

        notification_type = type_map.get(match_type, NotificationType.MATCH_PROPOSAL)
        title = titoli.get(match_type, _l("Aggiornamento Partita"))

        def message() -> str:
            # Si compone per il destinatario: lingua (ADR-062) e fuso (ADR-043).
            nomi = [nome or _("Un giocatore") for nome in player_names] or [
                _("Un giocatore")
            ]
            parti = [" vs ".join(nomi)]
            if location_name:
                parti.append(_("presso %(luogo)s", luogo=location_name))
            if scheduled_time:
                parti.append(
                    _("il %(quando)s", quando=data_ora_per(user_id, scheduled_time))
                )
            testo = " ".join(parti)
            return f"{testo}. {notes}" if notes else testo

        # Determine action URL
        action_url = None
        action_text = None
        if match_id:
            action_url = f"/match/matches/{match_id}"
            action_text = _l("Visualizza Partita")
        elif proposal_id:
            action_url = f"/match/proposals/{proposal_id}"
            action_text = _l("Visualizza Proposta")

        try:
            return NotificationService.create_notification(
                user_id=user_id,
                notification_type=notification_type,
                title=title,
                message=message,
                priority=NotificationPriority.NORMAL,
                related_entities={
                    "match_type": match_type,
                    "player_names": player_names,
                    "location_name": location_name,
                    "match_id": match_id,
                    "proposal_id": proposal_id,
                    "tratti": tratti or {},
                },
                action_url=action_url,
                action_text=action_text,
            )
        except Exception as e:
            logger.error(
                f"Failed to create match notification for user {user_id}: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def create_account_update_notification(
        user_id: int,
        title: TestoNotifica,
        message: TestoNotifica,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        update_type: Optional[str] = None,
        related_entities: Optional[Dict[str, Any]] = None,
    ) -> Optional[Notification]:
        """
        Create account update notification with standardized error handling.

        Args:
            user_id: User ID to notify
            title: Notification title, da comporre per il destinatario
            message: Notification message, da comporre per il destinatario
            priority: Notification priority level
            update_type: Type of account update
            related_entities: Optional related data

        Returns:
            Created notification or None if failed
        """
        try:
            entities = related_entities or {}
            if update_type:
                entities["update_type"] = update_type

            return NotificationService.create_notification(
                user_id=user_id,
                notification_type=NotificationType.ACCOUNT_UPDATE,
                title=title,
                message=message,
                priority=priority,
                related_entities=entities,
            )
        except Exception as e:
            logger.error(
                f"Failed to create account update notification for user {user_id}: {e}",
                exc_info=True,
            )
            return None

    @staticmethod
    def create_system_announcement(
        user_ids: List[int],
        title: TestoNotifica,
        message: TestoNotifica,
        priority: NotificationPriority = NotificationPriority.NORMAL,
        action_url: Optional[str] = None,
        action_text: Optional[TestoNotifica] = None,
    ) -> List[Optional[Notification]]:
        """
        Create system announcement for multiple users.

        Args:
            user_ids: List of user IDs to notify
            title: Announcement title, da comporre per ciascun destinatario
            message: Announcement message, da comporre per ciascun destinatario
            priority: Notification priority level
            action_url: Optional action URL
            action_text: Optional action button text

        Returns:
            List of created notifications
        """
        return NotificationFactory.create_bulk_notification(
            user_ids=user_ids,
            notification_type=NotificationType.SYSTEM_ANNOUNCEMENT,
            title=title,
            message=message,
            priority=priority,
            action_url=action_url,
            action_text=action_text,
        )

    @staticmethod
    def create_gara_inscription_notification(
        user_id: int,
        gara_id: int,
        gara_name: str,
        gara_date: TestoNotifica,
        enrolled_by: str,
    ) -> Optional[Notification]:
        """
        Crea notifica quando un director iscrive un utente a una gara.

        Args:
            user_id: ID dell'utente iscritto
            gara_id: ID della gara
            gara_name: Nome della gara
            gara_date: Data della gara (formattata), o un testo pigro quando
                la data non c'è ancora
            enrolled_by: Nome del director che ha iscritto l'utente

        Returns:
            Notifica creata o None se fallito
        """
        message = _l(
            "%(enrolled_by)s ti ha iscritto alla gara %(gara_name)s del %(gara_date)s",
            enrolled_by=enrolled_by,
            gara_name=gara_name,
            gara_date=gara_date,
        )

        try:
            return NotificationService.create_notification(
                user_id=user_id,
                notification_type=NotificationType.TOURNAMENT_REGISTRATION,
                title=_l("Iscrizione a Gara"),
                message=message,
                priority=NotificationPriority.NORMAL,
                related_entities={
                    "gara_id": gara_id,
                    "gara_name": gara_name,
                    "enrolled_by": enrolled_by,
                },
            )
        except Exception as e:
            logger.error(
                (
                    f"Failed to create gara inscription notification for user "
                    f"{user_id}: {e}"
                ),
                exc_info=True,
            )
            return None

    @staticmethod
    def get_notification_stats(
        notifications: List[Optional[Notification]],
    ) -> Dict[str, Union[int, float]]:
        """
        Get statistics from a list of notification creation results.

        Args:
            notifications: List of notifications (with None for failures)

        Returns:
            Dict with success/failure statistics
        """
        successful = sum(1 for n in notifications if n is not None)
        failed = sum(1 for n in notifications if n is None)

        return {
            "total": len(notifications),
            "successful": successful,
            "failed": failed,
            "success_rate": (
                (successful / len(notifications) * 100) if notifications else 0
            ),
        }
