"""Che cosa un giocatore nasconde dal suo profilo pubblico, voce per voce.

Le impostazioni generali (email, telefono, Elo) stanno in `PrivacyService`, in
`models/user`. Qui si nascondono una partita, un'iscrizione o un campionato, e
per farlo bisogna sapere se il giocatore c'era (ADR-098).
"""

from __future__ import annotations

from typing import Dict, List, Optional, Set

from models.base import db
from models.campionato.models import Campionato
from models.competition.models import Inscription
from models.match.models import Match
from models.transaction.manager import transactional
from models.user.privacy_models import (
    HiddenCampionato,
    HiddenInscription,
    HiddenMatch,
)


class PlayerVisibilityService:
    """Nascondere e mostrare le singole voci del profilo."""

    # ========== Hidden Match Methods ==========

    @staticmethod
    @transactional(domain="user")
    def hide_match(user_id: int, match_id: int) -> HiddenMatch:
        """Hide a match from user's public profile.

        Args:
            user_id: User ID hiding the match (must be participant)
            match_id: Match ID to hide

        Returns:
            HiddenMatch instance

        Raises:
            ValueError: If user is not a participant in the match
        """
        match = db.session.get(Match, match_id)
        if not match:
            raise ValueError(f"Match {match_id} not found")

        # Verify user is a participant
        if match.player1_id != user_id and match.player2_id != user_id:
            raise ValueError("Only match participants can hide a match")

        # Check if already hidden
        existing = HiddenMatch.query.filter_by(
            user_id=user_id, match_id=match_id
        ).first()
        if existing:
            return existing

        hidden = HiddenMatch(user_id=user_id, match_id=match_id)
        db.session.add(hidden)
        return hidden

    @staticmethod
    @transactional(domain="user")
    def show_match(user_id: int, match_id: int) -> bool:
        """Unhide a match from user's public profile.

        Args:
            user_id: User ID showing the match
            match_id: Match ID to show

        Returns:
            True if match was unhidden, False if it wasn't hidden
        """
        hidden = HiddenMatch.query.filter_by(user_id=user_id, match_id=match_id).first()
        if hidden:
            db.session.delete(hidden)
            return True
        return False

    # ========== Hidden Inscription Methods ==========

    @staticmethod
    @transactional(domain="user")
    def hide_inscription(user_id: int, inscription_id: int) -> HiddenInscription:
        """Hide an inscription (gara) from user's public profile.

        Args:
            user_id: User ID hiding the inscription (must be the inscribed user)
            inscription_id: Inscription ID to hide

        Returns:
            HiddenInscription instance

        Raises:
            ValueError: If user doesn't own this inscription
        """
        inscription = db.session.get(Inscription, inscription_id)
        if not inscription:
            raise ValueError(f"Inscription {inscription_id} not found")

        # Verify user owns this inscription
        if inscription.user_id != user_id:
            raise ValueError("Only the inscribed user can hide an inscription")

        # Check if already hidden
        existing = HiddenInscription.query.filter_by(
            user_id=user_id, inscription_id=inscription_id
        ).first()
        if existing:
            return existing

        hidden = HiddenInscription(user_id=user_id, inscription_id=inscription_id)
        db.session.add(hidden)
        return hidden

    @staticmethod
    @transactional(domain="user")
    def show_inscription(user_id: int, inscription_id: int) -> bool:
        """Unhide an inscription from user's public profile.

        Args:
            user_id: User ID showing the inscription
            inscription_id: Inscription ID to show

        Returns:
            True if inscription was unhidden, False if it wasn't hidden
        """
        hidden = HiddenInscription.query.filter_by(
            user_id=user_id, inscription_id=inscription_id
        ).first()
        if hidden:
            db.session.delete(hidden)
            return True
        return False

    # ========== Hidden Campionato Methods ==========

    @staticmethod
    @transactional(domain="user")
    def hide_campionato(user_id: int, campionato_id: int) -> HiddenCampionato:
        """Hide a campionato from user's public profile.

        Hides all gare and matches within the campionato for this user.

        Args:
            user_id: User ID hiding the campionato (must have participated)
            campionato_id: Campionato ID to hide

        Returns:
            HiddenCampionato instance

        Raises:
            ValueError: If campionato not found
        """
        campionato = db.session.get(Campionato, campionato_id)
        if not campionato:
            raise ValueError(f"Campionato {campionato_id} not found")

        # Check if already hidden
        existing = HiddenCampionato.query.filter_by(
            user_id=user_id, campionato_id=campionato_id
        ).first()
        if existing:
            return existing

        hidden = HiddenCampionato(user_id=user_id, campionato_id=campionato_id)
        db.session.add(hidden)
        return hidden

    @staticmethod
    @transactional(domain="user")
    def show_campionato(user_id: int, campionato_id: int) -> bool:
        """Unhide a campionato from user's public profile.

        Args:
            user_id: User ID showing the campionato
            campionato_id: Campionato ID to show

        Returns:
            True if campionato was unhidden, False if it wasn't hidden
        """
        hidden = HiddenCampionato.query.filter_by(
            user_id=user_id, campionato_id=campionato_id
        ).first()
        if hidden:
            db.session.delete(hidden)
            return True
        return False

    # ========== Query Methods ==========

    @staticmethod
    def get_hidden_ids(user_id: int) -> Dict[str, Set[int]]:
        """Get all hidden element IDs for a user.

        Args:
            user_id: User ID to get hidden elements for

        Returns:
            Dict with keys 'matches', 'inscriptions', 'campionati'
            containing sets of hidden IDs
        """
        hidden_matches = HiddenMatch.query.filter_by(user_id=user_id).all()
        hidden_inscriptions = HiddenInscription.query.filter_by(user_id=user_id).all()
        hidden_campionati = HiddenCampionato.query.filter_by(user_id=user_id).all()

        return {
            "matches": {h.match_id for h in hidden_matches},
            "inscriptions": {h.inscription_id for h in hidden_inscriptions},
            "campionati": {h.campionato_id for h in hidden_campionati},
        }

    @staticmethod
    def is_match_hidden(user_id: int, match_id: int) -> bool:
        """Check if a match is hidden by user.

        Args:
            user_id: User ID to check
            match_id: Match ID to check

        Returns:
            True if match is hidden
        """
        return (
            HiddenMatch.query.filter_by(user_id=user_id, match_id=match_id).first()
            is not None
        )

    @staticmethod
    def is_inscription_hidden(user_id: int, inscription_id: int) -> bool:
        """Check if an inscription is hidden by user.

        Args:
            user_id: User ID to check
            inscription_id: Inscription ID to check

        Returns:
            True if inscription is hidden
        """
        return (
            HiddenInscription.query.filter_by(
                user_id=user_id, inscription_id=inscription_id
            ).first()
            is not None
        )

    @staticmethod
    def is_campionato_hidden(user_id: int, campionato_id: int) -> bool:
        """Check if a campionato is hidden by user.

        Args:
            user_id: User ID to check
            campionato_id: Campionato ID to check

        Returns:
            True if campionato is hidden
        """
        return (
            HiddenCampionato.query.filter_by(
                user_id=user_id, campionato_id=campionato_id
            ).first()
            is not None
        )

    @staticmethod
    def filter_visible_inscriptions(
        user_id: int,
        viewer_id: Optional[int],
        inscriptions: List["Inscription"],
        is_admin: bool = False,
    ) -> List["Inscription"]:
        """Filter inscriptions to only those visible to the viewer.

        Args:
            user_id: User whose profile is being viewed
            viewer_id: User viewing the profile (None for guest)
            inscriptions: List of inscriptions to filter
            is_admin: If True, bypass hiding (show all)

        Returns:
            Filtered list of visible inscriptions
        """
        # Admin sees everything
        if is_admin:
            return inscriptions

        # Owner sees everything
        if viewer_id == user_id:
            return inscriptions

        # Get hidden IDs
        hidden_ids = PlayerVisibilityService.get_hidden_ids(user_id)
        hidden_inscription_ids = hidden_ids["inscriptions"]
        hidden_campionato_ids = hidden_ids["campionati"]

        # Filter out hidden inscriptions
        visible = []
        for inscription in inscriptions:
            # Skip if inscription is directly hidden
            if inscription.id in hidden_inscription_ids:
                continue

            # Skip if inscription belongs to hidden campionato
            if (
                inscription.gara
                and inscription.gara.campionato_id in hidden_campionato_ids
            ):
                continue

            visible.append(inscription)

        return visible
