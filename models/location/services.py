"""
Module: models/location/services.py
Purpose: Location domain services for billiard hall management
Requirements: SPECIFICHE.md - Location-based match organization
"""

from __future__ import annotations

from typing import List, Optional, Dict, Any
from datetime import datetime

from ..base import db
from ..transaction.manager import transactional
from .models import BilliardHall, UserLocationAvailability, DayOfWeek


class LocationService:
    """Service for location and availability management."""

    @staticmethod
    @transactional(domain="location")
    def create_billiard_hall(
        name: str,
        address: Optional[str] = None,
        city: Optional[str] = None,
        postal_code: Optional[str] = None,
        country: str = "Italy",
        phone: Optional[str] = None,
        email: Optional[str] = None,
        website: Optional[str] = None,
        number_of_tables: Optional[int] = None,
        table_types: Optional[List[str]] = None,
        amenities: Optional[List[str]] = None,
        hourly_rate: Optional[float] = None,
        added_by_id: Optional[int] = None,
        business_hours: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        is_active: bool = True,
        verified: bool = False,
        table_names: Optional[List[str]] = None,
    ) -> BilliardHall:
        """Create a new billiard hall.

        ``is_active``/``verified``/``table_names`` vanno passati QUI così da
        essere persistiti nello stesso commit di ``@transactional``: mutarli
        dopo il ritorno (a transaction già chiusa) lascia le modifiche pendenti
        e a rischio di scarto al teardown.
        """

        hall = BilliardHall(
            name=name,
            address=address,
            city=city,
            postal_code=postal_code,
            country=country,
            phone=phone,
            email=email,
            website=website,
            number_of_tables=number_of_tables,
            hourly_rate=hourly_rate,
            added_by_id=added_by_id,
            latitude=latitude,
            longitude=longitude,
        )
        hall.is_active = is_active
        hall.verified = verified

        if business_hours:
            hall.business_hours = business_hours

        if table_types:
            hall.set_table_types(table_types)

        if amenities:
            hall.set_amenities(amenities)

        if table_names:
            hall.set_table_names(table_names)

        db.session.add(hall)

        return hall

    @staticmethod
    @transactional(domain="location")
    def set_user_availability(
        user_id: int,
        billiard_hall_id: int,
        is_available: bool = True,
        available_days: Optional[List[DayOfWeek]] = None,
        preferred_time_start: Optional[str] = None,
        preferred_time_end: Optional[str] = None,
        advance_notice_hours: int = 24,
        notify_on_proposals: bool = True,
    ) -> UserLocationAvailability:
        """Set or update user availability for a billiard hall."""

        availability = UserLocationAvailability.query.filter_by(
            user_id=user_id, billiard_hall_id=billiard_hall_id
        ).first()

        if availability:
            availability.is_available = is_available
            availability.advance_notice_hours = advance_notice_hours
            availability.notify_on_proposals = notify_on_proposals
        else:
            availability = UserLocationAvailability(
                user_id=user_id,
                billiard_hall_id=billiard_hall_id,
                is_available=is_available,
                advance_notice_hours=advance_notice_hours,
                notify_on_proposals=notify_on_proposals,
            )
            db.session.add(availability)

        # Set available days
        if available_days:
            availability.set_available_days(available_days)

        # Parse time preferences
        if preferred_time_start:
            try:
                availability.preferred_time_start = datetime.strptime(
                    preferred_time_start, "%H:%M"
                ).time()
            except ValueError:
                pass

        if preferred_time_end:
            try:
                availability.preferred_time_end = datetime.strptime(
                    preferred_time_end, "%H:%M"
                ).time()
            except ValueError:
                pass

        return availability

    @staticmethod
    def get_user_locations(user_id: int) -> List[Dict[str, Any]]:
        """Get all locations where user is available."""

        availabilities = (
            UserLocationAvailability.query.filter_by(user_id=user_id, is_available=True)
            .join(BilliardHall)
            .filter(BilliardHall.is_active.is_(True))
            .all()
        )

        locations = []
        for availability in availabilities:
            locations.append(
                {
                    "billiard_hall": availability.billiard_hall,
                    "availability": availability.get_availability_summary(),
                }
            )

        return locations

    @staticmethod
    def find_available_players(
        billiard_hall_id: int,
        proposed_datetime: datetime,
        exclude_user_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Find players available at a specific hall and time."""

        availabilities = (
            UserLocationAvailability.query.filter_by(
                billiard_hall_id=billiard_hall_id, is_available=True
            )
            .join(BilliardHall)
            .filter(BilliardHall.is_active.is_(True))
            .all()
        )

        available_players = []

        for availability in availabilities:
            if exclude_user_id and availability.user_id == exclude_user_id:
                continue

            # Il filtro soft-delete unificato (app.py) esclude gli utenti
            # anonimizzati: la relationship .user si risolve a None per loro.
            # Saltali per non esporre account cancellati ne' inserire None.
            user = availability.user
            if user is None:
                continue

            if availability.is_available_at(proposed_datetime):
                available_players.append(
                    {
                        "user": user,
                        "availability": availability,
                        "matches_played_here": availability.matches_played_here,
                        "last_played_at": availability.last_played_at,
                    }
                )

        # Sort by experience at this location (more experienced first)
        available_players.sort(key=lambda x: x["matches_played_here"], reverse=True)

        return available_players

    @staticmethod
    def get_location_statistics(halls: List[BilliardHall]) -> Dict[int, Dict[str, Any]]:
        """Giocatori disponibili e sfide giocate di ogni sala, per id.

        Due query per tutte le sale. Contano le sole sfide confermate
        (ADR-083); quelle senza il collegamento alla sala, che sono le più
        vecchie, si riconoscono dal nome.
        """
        from sqlalchemy import func

        from ..certificazione import VISTA_PREDEFINITA, sfide_della_vista
        from ..individual_match.models import IndividualMatch

        attivi: Dict[int, int] = dict(
            db.session.query(UserLocationAvailability.billiard_hall_id, func.count())
            .filter(UserLocationAvailability.is_available.is_(True))
            .group_by(UserLocationAvailability.billiard_hall_id)
            .all()
        )
        per_id: Dict[int, int] = {}
        per_nome: Dict[str, int] = {}
        sfide = (
            db.session.query(
                IndividualMatch.billiard_hall_id,
                IndividualMatch.location,
                func.count(),
            )
            .filter(sfide_della_vista(VISTA_PREDEFINITA))
            .group_by(IndividualMatch.billiard_hall_id, IndividualMatch.location)
        )
        for hall_id, nome, quante in sfide:
            if hall_id is not None:
                per_id[hall_id] = per_id.get(hall_id, 0) + quante
            elif nome:
                per_nome[nome] = per_nome.get(nome, 0) + quante

        return {
            hall.id: {
                "active_users_count": attivi.get(hall.id, 0),
                "total_matches_played": per_id.get(hall.id, 0)
                + per_nome.get(hall.name, 0),
            }
            for hall in halls
        }

    @staticmethod
    @transactional(domain="location")
    def update_billiard_hall(hall_id: int, **kwargs) -> BilliardHall:
        """Update billiard hall information."""

        hall = db.session.get(BilliardHall, hall_id)
        if hall is None:
            raise ValueError("Sala biliardo non trovata")

        from .sale import verifica_nome_e_citta

        verifica_nome_e_citta(
            kwargs.get("name", hall.name), kwargs.get("city", hall.city), hall
        )

        # Update simple fields
        simple_fields = [
            "name",
            "address",
            "city",
            "postal_code",
            "country",
            "phone",
            "email",
            "website",
            "number_of_tables",
            "hourly_rate",
            "is_active",
            "verified",
            "latitude",
            "longitude",
        ]

        for field in simple_fields:
            if field in kwargs:
                setattr(hall, field, kwargs[field])

        # Update complex fields
        if "table_types" in kwargs:
            hall.set_table_types(kwargs["table_types"])

        if "amenities" in kwargs:
            hall.set_amenities(kwargs["amenities"])

        if "business_hours" in kwargs:
            hall.set_business_hours(kwargs["business_hours"])

        return hall

    @staticmethod
    @transactional(domain="location")
    def set_venue_active(venue_id: int, active: bool) -> BilliardHall:
        """Activate or deactivate a venue."""
        venue = db.session.get(BilliardHall, venue_id)
        if not venue:
            raise ValueError(f"Sala con id {venue_id} non trovata")
        venue.is_active = active
        return venue

    @staticmethod
    @transactional(domain="location")
    def set_venue_verified(venue_id: int, verified: bool) -> BilliardHall:
        """Set venue verification status."""
        venue = db.session.get(BilliardHall, venue_id)
        if not venue:
            raise ValueError(f"Sala con id {venue_id} non trovata")
        venue.verified = verified
        return venue

    @staticmethod
    @transactional(domain="location")
    def update_venue_table_numbers(venue_id: int, table_numbers: str) -> BilliardHall:
        """Update venue table numbers stored in amenities."""
        venue = db.session.get(BilliardHall, venue_id)
        if not venue:
            raise ValueError(f"Sala con id {venue_id} non trovata")

        current_amenities = venue.get_amenities()
        # Remove existing table number entries
        current_amenities = [
            a for a in current_amenities if not a.startswith("Tavoli:")
        ]
        # Add new table numbers
        if table_numbers.strip():
            current_amenities.append(f"Tavoli: {table_numbers}")
        venue.set_amenities(current_amenities)
        return venue

    @staticmethod
    @transactional(domain="location")
    def update_venue_photo(venue_id: int, photo_db_path: str) -> BilliardHall:
        """Update venue photo path in amenities."""
        venue = db.session.get(BilliardHall, venue_id)
        if not venue:
            raise ValueError(f"Sala con id {venue_id} non trovata")

        current_amenities = venue.get_amenities()
        # Remove existing photo entries
        current_amenities = [a for a in current_amenities if not a.startswith("Foto:")]
        current_amenities.append(f"Foto: {photo_db_path}")
        venue.set_amenities(current_amenities)
        return venue
