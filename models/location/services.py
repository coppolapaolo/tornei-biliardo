"""
Module: models/location/services.py
Purpose: Location domain services for billiard hall management
Requirements: SPECIFICHE.md - Location-based match organization
"""

from __future__ import annotations

from typing import List, Optional, Dict, Any
from datetime import datetime

from flask_babel import gettext as _

from ..base import db
from ..exceptions import NotFoundError
from ..transaction.manager import transactional
from .models import BilliardHall, UserLocationAvailability, DayOfWeek


def _sala_o_errore(venue_id: int) -> BilliardHall:
    sala = db.session.get(BilliardHall, venue_id)
    if sala is None:
        raise NotFoundError(_("Sala non trovata"))
    return sala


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
    def update_billiard_hall(
        hall_id: int, *, autore: Any = None, **campi: Any
    ) -> BilliardHall:
        """Corregge la scheda e lo scrive nella sua storia (ADR-102).

        ``campi`` sono colonne della scheda, più ``table_types`` e ``servizi``
        che sono liste. Ciò che non è nominato non cambia; None lo svuota.
        """
        from .sale import verifica_nome_e_citta
        from .scheda import COLONNE, modifica_tracciata

        hall = _sala_o_errore(hall_id)
        verifica_nome_e_citta(
            campi.get("name", hall.name), campi.get("city", hall.city), hall
        )

        with modifica_tracciata(hall, autore):
            for colonna in (*COLONNE, "business_hours"):
                if colonna in campi:
                    setattr(hall, colonna, campi[colonna])
            if "table_types" in campi:
                hall.set_table_types(campi["table_types"])
            if "servizi" in campi:
                hall.set_servizi(campi["servizi"])
        return hall

    @staticmethod
    def set_venue_active(venue_id: int, active: bool, autore: Any) -> BilliardHall:
        """Accende o spegne una sala."""
        return LocationService.update_billiard_hall(
            venue_id, autore=autore, is_active=active
        )

    @staticmethod
    def set_venue_verified(venue_id: int, verified: bool, autore: Any) -> BilliardHall:
        """Segna una sala come verificata, o no."""
        return LocationService.update_billiard_hall(
            venue_id, autore=autore, verified=verified
        )

    @staticmethod
    @transactional(domain="location")
    def update_venue_table_numbers(
        venue_id: int, table_numbers: str, autore: Any
    ) -> BilliardHall:
        """Cambia la numerazione dei tavoli scritta sulla scheda."""
        from .scheda import modifica_tracciata

        venue = _sala_o_errore(venue_id)
        with modifica_tracciata(venue, autore):
            venue.set_numeri_tavoli(table_numbers)
        return venue

    @staticmethod
    @transactional(domain="location")
    def update_venue_photo(
        venue_id: int, photo_db_path: str, autore: Any
    ) -> BilliardHall:
        """Mette una foto nuova sulla scheda."""
        from .scheda import registra_foto

        venue = _sala_o_errore(venue_id)
        venue.set_foto(photo_db_path)
        registra_foto(venue, autore)
        return venue
