"""
Module: models/location/models.py
Purpose: Location domain models for billiard halls and player availability
Requirements: SPECIFICHE.md - Location-based match proposals and availability
Data Structures: BilliardHall, UserLocationAvailability
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional, TYPE_CHECKING
from enum import Enum


from ..base import db, BaseModel, utc_now

if TYPE_CHECKING:
    from ..user.models import User


class DayOfWeek(Enum):
    """Days of the week."""

    MONDAY = 1
    TUESDAY = 2
    WEDNESDAY = 3
    THURSDAY = 4
    FRIDAY = 5
    SATURDAY = 6
    SUNDAY = 7


class BilliardHall(BaseModel):
    """A billiard hall where matches can be played."""

    __tablename__ = "billiard_hall"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    address = db.Column(db.Text, nullable=True)
    city = db.Column(db.String(100), nullable=True)
    province = db.Column(
        db.String(2), nullable=True
    )  # Italian province code (e.g., "RM", "MI")
    postal_code = db.Column(db.String(20), nullable=True)
    country = db.Column(db.String(100), nullable=False, default="Italy")

    # Contact information
    phone = db.Column(db.String(50), nullable=True)
    email = db.Column(db.String(255), nullable=True)
    website = db.Column(db.String(255), nullable=True)

    # Facility details
    number_of_tables = db.Column(db.Integer, nullable=True)
    # JSON list of table names ["1", "2", "Sala Rossa", etc.]
    table_names = db.Column(db.Text, nullable=True)
    table_types = db.Column(db.Text, nullable=True)  # JSON string
    amenities = db.Column(db.Text, nullable=True)  # JSON string

    # Business hours (JSON format for flexibility)
    business_hours = db.Column(db.Text, nullable=True)  # testo libero: `orari`

    # Pricing
    hourly_rate = db.Column(db.Numeric(10, 2), nullable=True)
    currency = db.Column(db.String(3), nullable=False, default="EUR")

    # Status
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    verified = db.Column(db.Boolean, nullable=False, default=False)
    added_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    # Location coordinates (for future mapping features)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)

    # Relationships
    added_by = db.relationship("User", foreign_keys=[added_by_id])

    # User availability at this location
    user_availabilities = db.relationship(
        "UserLocationAvailability",
        back_populates="billiard_hall",
        cascade="all, delete-orphan",
    )

    #: Numerazione dei tavoli e foto stanno nella colonna dei servizi, con un
    #: prefisso: chi mostra i servizi legge `servizi`, non `get_amenities`.
    PREFISSO_TAVOLI = "Tavoli:"
    PREFISSO_FOTO = "Foto:"

    def get_table_types(self) -> List[str]:
        """Get table types as list."""
        if not self.table_types:
            return []
        try:
            return json.loads(self.table_types)
        except (json.JSONDecodeError, TypeError):
            return []

    def set_table_types(self, types: List[str]) -> None:
        """Set table types as JSON."""
        self.table_types = json.dumps(types) if types else None

    def get_table_names(self) -> List[str]:
        """Get table names as list.

        If table_names is not set, generates default names ["1", "2", ...]
        based on number_of_tables.
        """
        from models.shared.utils import tavoli_da_json

        # Un dato scritto due volte si legge; uno illeggibile ripiega sul numero.
        nomi = tavoli_da_json(self.table_names)
        if nomi:
            return nomi

        # Generate default table names if not set
        if self.number_of_tables:
            return [str(i) for i in range(1, self.number_of_tables + 1)]
        return []

    def set_table_names(self, names: Any) -> None:
        """Salva i nomi dei tavoli; vuoto o None li azzera.

        Stesso contratto di `Gara.set_available_tables`: lista di nomi o stringa
        che è una lista JSON, altrimenti `TypeError` (`tavoli_in_json`).
        """
        from models.shared.utils import tavoli_in_json

        self.table_names = tavoli_in_json(names)

    def get_amenities(self) -> List[str]:
        """Get amenities as list."""
        if not self.amenities:
            return []
        try:
            return json.loads(self.amenities)
        except (json.JSONDecodeError, TypeError):
            return []

    def set_amenities(self, amenities: List[str]) -> None:
        """Set amenities as JSON."""
        self.amenities = json.dumps(amenities) if amenities else None

    def _note_tecniche(self) -> List[str]:
        """Le voci che stanno fra i servizi ma non lo sono: tavoli e foto."""
        return [
            v
            for v in self.get_amenities()
            if v.startswith((self.PREFISSO_TAVOLI, self.PREFISSO_FOTO))
        ]

    def _nota_tecnica(self, prefisso: str) -> Optional[str]:
        for voce in self._note_tecniche():
            if voce.startswith(prefisso):
                return voce.removeprefix(prefisso).strip() or None
        return None

    def _set_nota_tecnica(self, prefisso: str, valore: Optional[str]) -> None:
        voci = [v for v in self.get_amenities() if not v.startswith(prefisso)]
        if valore and valore.strip():
            voci.append(f"{prefisso} {valore.strip()}")
        self.set_amenities(voci)

    @property
    def servizi(self) -> List[str]:
        """I servizi della sala, senza le note tecniche salvate con loro."""
        tecniche = self._note_tecniche()
        return [v for v in self.get_amenities() if v not in tecniche]

    def set_servizi(self, servizi: List[str]) -> None:
        """Cambia i servizi e lascia stare numerazione dei tavoli e foto."""
        self.set_amenities([*servizi, *self._note_tecniche()])

    @property
    def numeri_tavoli(self) -> Optional[str]:
        return self._nota_tecnica(self.PREFISSO_TAVOLI)

    def set_numeri_tavoli(self, numeri: Optional[str]) -> None:
        self._set_nota_tecnica(self.PREFISSO_TAVOLI, numeri)

    @property
    def foto(self) -> Optional[str]:
        """Il percorso della foto, relativo a `static/`."""
        percorso = self._nota_tecnica(self.PREFISSO_FOTO)
        return percorso.removeprefix("static/") if percorso else None

    def set_foto(self, percorso: str) -> None:
        self._set_nota_tecnica(self.PREFISSO_FOTO, percorso)

    @property
    def orari(self) -> Optional[str]:
        """Gli orari come li ha scritti chi cura la scheda: testo libero.

        Fino al 2026-12-28 ogni salvataggio della scheda li avvolgeva in una
        stringa JSON in più: qui si tolgono tutti gli involucri.
        """
        testo = self.business_hours
        while testo and testo.startswith('"'):
            try:
                testo = json.loads(testo)
            except json.JSONDecodeError:
                break
        return testo or None

    def get_available_users(self, day: Optional[DayOfWeek] = None) -> List["User"]:
        """Get users available at this location."""
        from ..user.models import User

        query = User.query.join(UserLocationAvailability).filter(
            UserLocationAvailability.billiard_hall_id == self.id,
            UserLocationAvailability.is_available.is_(True),
        )

        # Get all available users first, then filter by day in application code if
        # needed
        all_users = query.all()

        if day:
            # Filter by day availability at application level
            filtered_users = []
            for user in all_users:
                # Query the user's availability record for this location directly
                availability = UserLocationAvailability.query.filter_by(
                    user_id=user.id, billiard_hall_id=self.id
                ).first()

                if availability:
                    available_days = availability.get_available_days()
                    if day in available_days:
                        filtered_users.append(user)
            return filtered_users

        return all_users

    def get_full_address(self) -> str:
        """Get formatted full address."""
        parts = []
        if self.address:
            parts.append(self.address)
        if self.city:
            parts.append(self.city)
        if self.postal_code:
            parts.append(self.postal_code)
        if self.country:
            parts.append(self.country)

        return ", ".join(parts)

    def can_be_verified(self) -> bool:
        """Check if hall meets minimum requirements for verification."""
        # Minimum requirements: name (always present) and number of tables
        return self.number_of_tables is not None and self.number_of_tables > 0

    def is_complete_for_verification(self) -> bool:
        """Check if hall has all required data for verification."""
        return self.can_be_verified()

    def __repr__(self) -> str:
        return f"<BilliardHall {self.name}>"


class UserLocationAvailability(BaseModel):
    """User availability preferences for specific billiard halls."""

    __tablename__ = "user_location_availability"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    billiard_hall_id = db.Column(
        db.Integer,
        db.ForeignKey("billiard_hall.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Availability settings
    is_available = db.Column(db.Boolean, nullable=False, default=True)
    available_days = db.Column(
        db.String(20), nullable=True
    )  # JSON array of day numbers

    # Time preferences
    preferred_time_start = db.Column(db.Time, nullable=True)
    preferred_time_end = db.Column(db.Time, nullable=True)

    # Notification preferences for this location
    notify_on_proposals = db.Column(db.Boolean, nullable=False, default=True)
    notify_on_cancellations = db.Column(db.Boolean, nullable=False, default=True)

    # Scheduling preferences
    advance_notice_hours = db.Column(
        db.Integer, nullable=False, default=24
    )  # Minimum advance notice
    max_distance_km = db.Column(db.Float, nullable=True)  # Future: distance filtering

    # Experience tracking
    matches_played_here = db.Column(db.Integer, nullable=False, default=0)
    last_played_at = db.Column(db.DateTime, nullable=True)

    # Relationships
    user = db.relationship("User", foreign_keys=[user_id])
    billiard_hall = db.relationship(
        "BilliardHall", back_populates="user_availabilities"
    )

    # Unique constraint: one availability record per user per location
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "billiard_hall_id", name="uq_user_location_availability"
        ),
    )

    def get_available_days(self) -> List[DayOfWeek]:
        """Get available days as enum list."""
        if not self.available_days:
            return []

        try:
            day_numbers = json.loads(self.available_days)
            return [DayOfWeek(num) for num in day_numbers if 1 <= num <= 7]
        except (json.JSONDecodeError, TypeError, ValueError):
            return []

    def set_available_days(self, days: List[DayOfWeek]) -> None:
        """Set available days from enum list."""
        day_numbers = [day.value for day in days]
        self.available_days = json.dumps(day_numbers) if day_numbers else None

    def is_available_at(self, check_datetime: datetime) -> bool:
        """Check if user is available at specific datetime."""
        if not self.is_available:
            return False

        # Check advance notice requirement
        notice_hours = (check_datetime - utc_now()).total_seconds() / 3600
        if notice_hours < self.advance_notice_hours:
            return False

        # Check day availability
        weekday = DayOfWeek(check_datetime.weekday() + 1)  # Convert 0-6 to 1-7
        available_days = self.get_available_days()
        if available_days and weekday not in available_days:
            return False

        # Check time preferences
        if self.preferred_time_start and self.preferred_time_end:
            check_time = check_datetime.time()

            if self.preferred_time_start <= self.preferred_time_end:
                # Normal time range
                if not (
                    self.preferred_time_start <= check_time <= self.preferred_time_end
                ):
                    return False
            else:
                # Overnight time range
                if not (
                    check_time >= self.preferred_time_start
                    or check_time <= self.preferred_time_end
                ):
                    return False

        return True

    def record_match_played(self) -> None:
        """Record that a match was played at this location."""
        self.matches_played_here += 1
        self.last_played_at = utc_now()

    def get_availability_summary(self) -> Dict[str, Any]:
        """Get availability summary for this location."""
        available_days = self.get_available_days()

        return {
            "is_available": self.is_available,
            "available_days": [day.name for day in available_days],
            "preferred_time_start": (
                self.preferred_time_start.strftime("%H:%M")
                if self.preferred_time_start
                else None
            ),
            "preferred_time_end": (
                self.preferred_time_end.strftime("%H:%M")
                if self.preferred_time_end
                else None
            ),
            "advance_notice_hours": self.advance_notice_hours,
            "matches_played_here": self.matches_played_here,
            "last_played_at": (
                self.last_played_at.isoformat() if self.last_played_at else None
            ),
            "notify_on_proposals": self.notify_on_proposals,
        }

    def __repr__(self) -> str:
        return f"<UserLocationAvailability {self.user_id} @ {self.billiard_hall.name}>"
