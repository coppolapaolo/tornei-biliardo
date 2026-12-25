"""
Module: models/user/privacy_service.py
Purpose: Service layer for user privacy settings with @transactional decorator
"""

from __future__ import annotations

from typing import Optional

from ..transaction.manager import transactional
from .privacy_models import UserPrivacySetting


class PrivacyService:
    """Le impostazioni di privacy del profilo.

    Le singole voci nascoste (partite, iscrizioni, campionati) stanno in
    `models/player/visibility_service.py`.

    All methods use @transactional for automatic commit/rollback.
    """

    #: I campi che si vedono finche' non li si spegne. Sono l'eccezione, e
    #: stanno scritti in un posto solo: due letture diverse dello stesso
    #: default sono il modo piu' facile di far sparire un dato a meta'.
    OPT_OUT_FIELDS = frozenset({"elo"})

    # ========== Privacy Settings CRUD ==========

    @staticmethod
    @transactional(domain="user")
    def get_privacy_settings(user_id: int) -> UserPrivacySetting:
        """Get or create privacy settings for user.

        Args:
            user_id: User ID to get settings for

        Returns:
            UserPrivacySetting instance
        """
        return UserPrivacySetting.get_or_create(user_id)

    @staticmethod
    @transactional(domain="user")
    def update_privacy_settings(
        user_id: int,
        show_email: Optional[bool] = None,
        show_phone: Optional[bool] = None,
        show_statistics: Optional[bool] = None,
        show_recent_matches: Optional[bool] = None,
        show_classifications: Optional[bool] = None,
        show_challenge_stats: Optional[bool] = None,
        show_elo: Optional[bool] = None,
    ) -> UserPrivacySetting:
        """Update privacy settings for user.

        Only updates fields that are explicitly passed (not None).
        When user shares gaming data publicly for the first time,
        awards the 'open_player' achievement.

        Args:
            user_id: User ID to update settings for
            show_*: Boolean flags for each privacy setting

        Returns:
            Updated UserPrivacySetting instance
        """
        settings = UserPrivacySetting.get_or_create(user_id)

        if show_email is not None:
            settings.show_email = show_email
        if show_phone is not None:
            settings.show_phone = show_phone
        if show_statistics is not None:
            settings.show_statistics = show_statistics
        if show_recent_matches is not None:
            settings.show_recent_matches = show_recent_matches
        if show_classifications is not None:
            settings.show_classifications = show_classifications
        if show_challenge_stats is not None:
            settings.show_challenge_stats = show_challenge_stats
        if show_elo is not None:
            settings.show_elo = show_elo

        # Check if user is now sharing any gaming data (for achievement)
        # Gaming data fields (excluding personal contact info).
        # `show_elo` resta **fuori**: nasce acceso, quindi contarlo regalerebbe
        # l'achievement a chiunque salvi questa pagina senza aver condiviso
        # niente di suo.
        is_sharing_gaming_data = any(
            [
                settings.show_statistics,
                settings.show_recent_matches,
                settings.show_classifications,
                settings.show_challenge_stats,
            ]
        )

        if is_sharing_gaming_data:
            # Award "open_player" achievement if not already unlocked
            from models.gamification.achievement_service import AchievementService

            AchievementService.check_and_award_achievement(
                user_id=user_id, achievement_slug="open_player"
            )

        return settings

    @staticmethod
    def can_view_field(
        viewer_user_id: Optional[int], target_user_id: int, field: str
    ) -> bool:
        """Check if viewer can see a specific field on target's profile.

        Rules:
        - User can always see their own data
        - Others respect privacy settings
        - No settings = default to private (GDPR compliance - opt-in required),
          **tranne** i campi opt-out di ``OPT_OUT_FIELDS``

        Args:
            viewer_user_id: ID of user viewing (None for anonymous/guest)
            target_user_id: ID of user whose profile is being viewed
            field: Field name to check (email, phone, statistics, etc.)

        Returns:
            True if viewer can see the field
        """
        # Self-view: always allowed
        if viewer_user_id is not None and viewer_user_id == target_user_id:
            return True

        # Get privacy settings
        settings = UserPrivacySetting.query.filter_by(user_id=target_user_id).first()

        # Senza riga di impostazioni l'utente non ha scelto niente. Per i campi
        # opt-in questo vuol dire «privato»; per quelli opt-out vuol dire
        # «visibile» — ed e' il caso di quasi tutti gli utenti, che questa
        # pagina non l'hanno mai aperta. Sbagliare qui spegnerebbe l'Elo per
        # tutti, cioe' il contrario esatto di quel che dice il campo.
        if not settings:
            return field in PrivacyService.OPT_OUT_FIELDS

        field_map = {
            "email": settings.show_email,
            "phone": settings.show_phone,
            "statistics": settings.show_statistics,
            "recent_matches": settings.show_recent_matches,
            "classifications": settings.show_classifications,
            "challenge_stats": settings.show_challenge_stats,
            "elo": settings.show_elo,
        }

        return field_map.get(field, False)
