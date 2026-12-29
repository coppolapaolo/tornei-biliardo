"""
Module: models/competition/gara_challenge.py
Purpose: Models for integrating challenges into tournament competitions (Gara)
Requirements: Support for challenge execution during tournaments with classification
tracking
Data Structures: GaraChallenge, GaraChallengeAttempt, GaraChallengeClassification

Design Note (Sprint 11 - December 2025):
    This module was moved from models/challenge/ to models/competition/ to properly
    establish domain boundaries. The Competition domain owns the integration between
    tournaments (Gara) and challenges. The Challenge domain remains a pure domain
    that doesn't know about competitions.

    See ADR-004-challenge-gara-decoupling.md for rationale.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, TYPE_CHECKING
from flask_babel import gettext as _
from sqlalchemy import desc

from ..base import db, BaseModel, utc_now
from ..transaction import transactional

if TYPE_CHECKING:
    pass


class GaraChallenge(BaseModel):
    """Link between a gara (competition) and a challenge.

    This model lives in the Competition domain because the integration
    logic (when to execute challenges, how many attempts, etc.) is
    competition-specific, not challenge-specific.
    """

    __tablename__ = "gara_challenge"

    id = db.Column(db.Integer, primary_key=True)
    gara_id = db.Column(
        db.Integer, db.ForeignKey("gara.id", ondelete="CASCADE"), nullable=False
    )
    challenge_id = db.Column(
        db.Integer, db.ForeignKey("challenge.id", ondelete="CASCADE"), nullable=False
    )

    # Configuration
    round_number = db.Column(db.Integer, nullable=False)  # After which round to execute
    max_attempts = db.Column(
        db.Integer, nullable=False, default=1
    )  # Attempts per player
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    # Metadata
    added_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    # Relationships
    # Stessa cascata di `RoundConfiguration.gara`: vedi li'.
    gara = db.relationship(
        "Gara",
        backref=db.backref(
            "gara_challenges", cascade="all, delete-orphan", passive_deletes=True
        ),
    )
    challenge = db.relationship("Challenge")
    added_by = db.relationship("User", foreign_keys=[added_by_id])
    attempts = db.relationship(
        "GaraChallengeAttempt",
        back_populates="gara_challenge",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )

    # Unique constraint: one challenge per gara per round
    __table_args__ = (
        db.UniqueConstraint(
            "gara_id", "challenge_id", "round_number", name="uq_gara_challenge_round"
        ),
    )

    def get_user_attempts(self, user_id: int) -> List["GaraChallengeAttempt"]:
        """Get all attempts for a specific user in this gara challenge."""
        return (
            self.attempts.filter_by(user_id=user_id)
            .order_by(GaraChallengeAttempt.attempt_number)
            .all()
        )

    def get_user_best_attempt(self, user_id: int) -> Optional["GaraChallengeAttempt"]:
        """Get user's best attempt for this gara challenge."""
        return (
            self.attempts.filter_by(user_id=user_id, completed=True)
            .order_by(desc("score"))
            .first()
        )

    def get_user_attempts_count(self, user_id: int) -> int:
        """Get number of attempts made by user."""
        return self.attempts.filter_by(user_id=user_id, completed=True).count()

    def can_user_attempt(self, user_id: int) -> bool:
        """Check if user can make another attempt."""
        current_attempts = self.get_user_attempts_count(user_id)
        return current_attempts < self.max_attempts

    def is_ready_for_round(self, current_round: int) -> bool:
        """Check if this challenge should be available for the current round."""
        return current_round >= self.round_number and self.is_active

    def __repr__(self) -> str:
        return (
            f"<GaraChallenge gara_id={self.gara_id} challenge_id={self.challenge_id} "
            f"round={self.round_number}>"
        )


class GaraChallengeAttempt(BaseModel):
    """An attempt at a challenge within a specific gara context."""

    __tablename__ = "gara_challenge_attempt"

    id = db.Column(db.Integer, primary_key=True)
    gara_challenge_id = db.Column(
        db.Integer,
        db.ForeignKey("gara_challenge.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )

    # Attempt details
    attempt_number = db.Column(db.Integer, nullable=False)  # 1, 2, 3...
    score = db.Column(db.Integer, nullable=True)  # Null if not completed
    passed = db.Column(db.Boolean, nullable=True)  # For pass/fail challenges
    completed = db.Column(db.Boolean, nullable=False, default=False)
    attempted_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    # Optional: notes or details about the attempt
    notes = db.Column(db.Text, nullable=True)

    # Round context when attempt was made
    round_when_attempted = db.Column(db.Integer, nullable=True)

    # Relationships
    gara_challenge = db.relationship("GaraChallenge", back_populates="attempts")
    user = db.relationship("User")

    # Unique constraint: one attempt per user per attempt number per gara challenge
    __table_args__ = (
        db.UniqueConstraint(
            "gara_challenge_id",
            "user_id",
            "attempt_number",
            name="uq_gara_challenge_user_attempt",
        ),
    )

    def complete_attempt(
        self,
        score: Optional[int] = None,
        passed: Optional[bool] = None,
        gara_challenge: Optional["GaraChallenge"] = None,
    ) -> None:
        """Mark attempt as completed with score/result."""
        self.completed = True
        self.attempted_at = utc_now()

        # Get gara_challenge from parameter or relationship
        gc = gara_challenge or self.gara_challenge
        if not gc:
            # Load from database if not provided and relationship not available
            gc = db.session.get(GaraChallenge, self.gara_challenge_id)

        if not gc:
            raise ValueError(_("Esercizio della gara non trovato"))

        if gc.challenge.pass_fail_only:
            self.passed = passed
            self.score = 1 if passed else 0  # Simple numeric representation
        else:
            # For score-based challenges, just store the score
            self.score = score
            self.passed = passed  # Only set if explicitly provided

    def __repr__(self) -> str:
        return (
            f"<GaraChallengeAttempt gara_challenge_id={self.gara_challenge_id} "
            f"user_id={self.user_id} attempt={self.attempt_number}>"
        )


class GaraChallengeClassification(BaseModel):
    """Challenge-based classification for a gara."""

    __tablename__ = "gara_challenge_classification"

    id = db.Column(db.Integer, primary_key=True)
    gara_id = db.Column(
        db.Integer, db.ForeignKey("gara.id", ondelete="CASCADE"), nullable=False
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )

    # Classification data
    position = db.Column(db.Integer, nullable=False)
    total_best_score = db.Column(
        db.Integer, nullable=False, default=0
    )  # Sum of best attempts across challenges
    total_all_attempts = db.Column(
        db.Integer, nullable=False, default=0
    )  # Sum of all attempts for tiebreaking
    challenges_completed = db.Column(
        db.Integer, nullable=False, default=0
    )  # Number of challenges attempted

    # Metadata
    last_updated = db.Column(db.DateTime, nullable=False, default=utc_now)

    # Relationships
    gara = db.relationship("Gara")
    user = db.relationship("User")

    # Unique constraint: one classification per user per gara
    __table_args__ = (
        db.UniqueConstraint(
            "gara_id", "user_id", name="uq_gara_challenge_classification"
        ),
    )

    @classmethod
    def calcola(cls, gara_id: int) -> List["GaraChallengeClassification"]:
        """La classifica sui tentativi di adesso, in righe **non salvate**.

        Chi la mostra legge e basta: una pagina che la salvasse a ogni apertura
        terrebbe fermi i punteggi degli altri tavoli.
        """
        from models.competition.models import Inscription
        from models.user.models import User

        iscritti = (
            db.session.query(User)
            .join(Inscription, User.id == Inscription.user_id)
            .filter(
                Inscription.gara_id == gara_id,
                Inscription.is_withdrawn.is_(False),
                Inscription.is_waitlist.is_(False),
            )
            .all()
        )
        punteggi = cls._punteggi_per_giocatore_ed_esercizio(gara_id)

        righe = []
        for giocatore in iscritti:
            per_esercizio = punteggi.get(giocatore.id, {}).values()
            righe.append(
                cls(
                    gara_id=gara_id,
                    user_id=giocatore.id,
                    user=giocatore,
                    total_best_score=sum(max(p) for p in per_esercizio),
                    total_all_attempts=sum(sum(p) for p in per_esercizio),
                    challenges_completed=len(per_esercizio),
                )
            )

        # A pari migliori punteggi sta davanti chi ha sommato meno: ci è
        # arrivato con meno tentativi.
        righe.sort(key=lambda r: (-r.total_best_score, r.total_all_attempts))
        for posizione, riga in enumerate(righe, start=1):
            riga.position = posizione
        return righe

    @staticmethod
    def _punteggi_per_giocatore_ed_esercizio(
        gara_id: int,
    ) -> Dict[int, Dict[int, List[int]]]:
        """I punteggi dei tentativi conclusi: giocatore, esercizio, punteggi."""
        tentativi = (
            db.session.query(
                GaraChallengeAttempt.user_id,
                GaraChallengeAttempt.gara_challenge_id,
                GaraChallengeAttempt.score,
            )
            .join(
                GaraChallenge,
                GaraChallenge.id == GaraChallengeAttempt.gara_challenge_id,
            )
            .filter(
                GaraChallenge.gara_id == gara_id,
                GaraChallenge.is_active.is_(True),
                GaraChallengeAttempt.completed.is_(True),
            )
        )
        punteggi: Dict[int, Dict[int, List[int]]] = {}
        for user_id, esercizio_id, punteggio in tentativi:
            del_giocatore = punteggi.setdefault(user_id, {})
            del_giocatore.setdefault(esercizio_id, []).append(punteggio or 0)
        return punteggi

    @classmethod
    @transactional()
    def calculate_for_gara(cls, gara_id: int) -> List["GaraChallengeClassification"]:
        """Calcola la classifica e la salva."""
        salvate = {r.user_id: r for r in cls.query.filter_by(gara_id=gara_id)}
        classifica = []
        for calcolata in cls.calcola(gara_id):
            riga = salvate.get(calcolata.user_id)
            if riga is None:
                riga = calcolata
                db.session.add(riga)
            else:
                riga.position = calcolata.position
                riga.total_best_score = calcolata.total_best_score
                riga.total_all_attempts = calcolata.total_all_attempts
                riga.challenges_completed = calcolata.challenges_completed
            riga.last_updated = utc_now()
            classifica.append(riga)
        return classifica

    def get_user_challenge_details(self) -> List[Dict[str, Any]]:
        """Get detailed breakdown of user's performance across all challenges in this
        gara.
        """
        gara_challenges = GaraChallenge.query.filter_by(
            gara_id=self.gara_id, is_active=True
        ).all()
        details = []

        for gara_challenge in gara_challenges:
            attempts = gara_challenge.get_user_attempts(self.user_id)
            completed_attempts = [attempt for attempt in attempts if attempt.completed]

            best_score = max(
                (attempt.score or 0 for attempt in completed_attempts), default=0
            )
            total_score = sum(attempt.score or 0 for attempt in completed_attempts)
            attempt_count = len(completed_attempts)

            details.append(
                {
                    "challenge": gara_challenge.challenge,
                    "gara_challenge": gara_challenge,
                    "best_score": best_score,
                    "total_score": total_score,
                    "attempt_count": attempt_count,
                    "max_attempts": gara_challenge.max_attempts,
                    "attempts": completed_attempts,
                }
            )

        return details

    def __repr__(self) -> str:
        return (
            f"<GaraChallengeClassification gara_id={self.gara_id} "
            f"user_id={self.user_id} pos={self.position}>"
        )
