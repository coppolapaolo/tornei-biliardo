"""Event handler del segnale-domanda (ADR-036).

Chiude il loop domanda→offerta: quando qualcuno diventa director gli dice se la
sua zona chiede gare; quando un director apre una gara con una sala dotata di
coordinate, consuma i segnali di domanda attivi nella zona e notifica i
giocatori. Decoupled via EventBus (errori isolati per-handler).
"""

from __future__ import annotations

import logging

from models.events.base import EventBus
from models.events.competition_events import CompetitionCreatedEvent
from models.events.user_events import DirectorPromotedEvent

logger = logging.getLogger(__name__)


class DemandSignalEventHandlers:
    """Registra gli handler del dominio demand con l'EventBus."""

    @staticmethod
    def register_all_handlers() -> None:
        EventBus.register_handler(
            CompetitionCreatedEvent,
            DemandSignalEventHandlers.handle_gara_created_consume_signals,
        )
        EventBus.register_handler(
            DirectorPromotedEvent,
            DemandSignalEventHandlers.handle_director_promoted,
        )

    @staticmethod
    def handle_director_promoted(event: DirectorPromotedEvent) -> None:
        """Al direttore nuovo si dice subito se la sua zona chiede gare.

        Un guasto annulla solo il savepoint della valutazione, non la
        promozione che ha pubblicato l'evento (ADR-061).
        """
        from models.demand.service import DemandSignalService

        DemandSignalService.evaluate_zone_for_new_director(event.user_id)

    @staticmethod
    def handle_gara_created_consume_signals(event: CompetitionCreatedEvent) -> None:
        """Consuma i segnali vicini alla sala della gara appena creata."""
        if not event.location_id:
            return

        from models.base import db
        from models.location.models import BilliardHall
        from models.demand.service import DemandSignalService

        venue = db.session.get(BilliardHall, event.location_id)
        if not venue or venue.latitude is None or venue.longitude is None:
            # Senza coordinate sala non c'è prossimità: niente da consumare.
            return

        consumed = DemandSignalService.consume_signals_for_gara(
            gara_id=event.gara_id,
            venue_lat=venue.latitude,
            venue_lng=venue.longitude,
        )
        if consumed:
            logger.info(
                "Demand: consumati %s segnali per la gara %s",
                consumed,
                event.gara_id,
            )


# Auto-registrazione all'import del modulo (cfr. gamification).
DemandSignalEventHandlers.register_all_handlers()
