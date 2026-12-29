"""
Module: models/user/privacy_models.py
Purpose: User privacy settings and hidden elements models
Requirements: Allow users to control visibility of profile data and hide specific
elements
"""

from __future__ import annotations

from typing import Any, Dict

from ..base import db, BaseModel, utc_now
from .visibilita import CAMPI, Visibilita


def _colonna(campo: str) -> Any:
    return db.Column(
        db.String(20), nullable=False, default=CAMPI[campo].predefinito.value
    )


class UserPrivacySetting(BaseModel):
    """Fin dove una persona apre ogni campo del suo profilo (ADR-116).

    Una colonna ``<campo>_visibility`` per ogni voce di `CAMPI`, che ne dice
    predefinito e massimo. Chi non ha mai scelto non ha una riga: per sapere
    che cosa si vede si passa da `PrivacyService`, mai da qui.
    """

    __tablename__ = "user_privacy_setting"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # One-to-one relationship
    )

    email_visibility = _colonna("email")
    phone_visibility = _colonna("phone")
    statistics_visibility = _colonna("statistics")
    recent_matches_visibility = _colonna("recent_matches")
    classifications_visibility = _colonna("classifications")
    elo_visibility = _colonna("elo")
    challenge_stats_visibility = _colonna("challenge_stats")

    # Relationship
    user = db.relationship(
        "User",
        foreign_keys=[user_id],
        backref=db.backref("privacy_setting", uselist=False),
    )

    @classmethod
    def get_or_create(cls, user_id: int) -> "UserPrivacySetting":
        """Get existing settings or create with defaults.

        Handles race conditions during concurrent creation.

        Args:
            user_id: User ID to get/create settings for

        Returns:
            UserPrivacySetting instance
        """
        setting = cls.query.filter_by(user_id=user_id).first()
        if not setting:
            from sqlalchemy.exc import IntegrityError
            from ..transaction.manager import savepoint

            # Use a savepoint to protect the outer transaction from the IntegrityError
            try:
                with savepoint():
                    setting = cls(user_id=user_id)
                    db.session.add(setting)
            except IntegrityError:
                # If someone else created it in the meantime, fetch it
                setting = cls.query.filter_by(user_id=user_id).first()
                if not setting:
                    # Should not happen if it was an IntegrityError on user_id
                    raise
        return setting

    @property
    def livelli(self) -> Dict[str, Visibilita]:
        return {c: Visibilita(getattr(self, f"{c}_visibility")) for c in CAMPI}

    def imposta(self, campo: str, livello: Visibilita) -> None:
        setattr(self, f"{campo}_visibility", livello.value)


class HiddenMatch(BaseModel):
    """Tracks matches hidden by a user from their public profile.

    Users can hide specific matches they participated in.
    The match is still visible to admins and in tournament results,
    but won't appear on the user's public profile.
    """

    __tablename__ = "hidden_match"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
    )
    match_id = db.Column(
        db.Integer,
        db.ForeignKey("match.id", ondelete="CASCADE"),
        nullable=False,
    )
    hidden_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    __table_args__ = (
        db.UniqueConstraint("user_id", "match_id", name="uq_hidden_match_user_match"),
    )

    # Relationships
    user = db.relationship("User", foreign_keys=[user_id])
    match = db.relationship("Match", foreign_keys=[match_id])


class HiddenInscription(BaseModel):
    """Tracks inscriptions (gare) hidden by a user from their public profile.

    Users can hide their participation in specific gare.
    The inscription is still visible to directors and in tournament results,
    but won't appear on the user's public profile.
    """

    __tablename__ = "hidden_inscription"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
    )
    inscription_id = db.Column(
        db.Integer,
        db.ForeignKey("inscription.id", ondelete="CASCADE"),
        nullable=False,
    )
    hidden_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "inscription_id", name="uq_hidden_inscription_user_inscription"
        ),
    )

    # Relationships
    user = db.relationship("User", foreign_keys=[user_id])
    inscription = db.relationship("Inscription", foreign_keys=[inscription_id])


class HiddenCampionato(BaseModel):
    """Tracks campionati hidden by a user from their public profile.

    Users can hide their participation in entire campionati.
    All gare and matches within the campionato will be hidden
    from the user's public profile.
    """

    __tablename__ = "hidden_campionato"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
    )
    campionato_id = db.Column(
        db.Integer,
        db.ForeignKey("campionato.id", ondelete="CASCADE"),
        nullable=False,
    )
    hidden_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "campionato_id", name="uq_hidden_campionato_user_campionato"
        ),
    )

    # Relationships
    user = db.relationship("User", foreign_keys=[user_id])
    campionato = db.relationship("Campionato", foreign_keys=[campionato_id])
