"""
Event system for domain decoupling.

This module provides the event-driven architecture to decouple business domains
and replace direct service dependencies with publish-subscribe patterns.

Usage:
    from models.events import EventBus, DomainEvent

    # Publish an event
    EventBus.publish(MatchReopenedEvent(match_id=123))

    # Subscribe to events
    @EventBus.subscribe(MatchReopenedEvent)
    def handle_match_reopened(event):
        # Handle the event
        pass
"""

from .base import DomainEvent, EventBus
from .user_events import (
    DirectorPromotedEvent,
    DirectorRequestCreatedEvent,
    DirectorRequestProcessedEvent,
    VenueManagerRequestCreatedEvent,
    VenueManagerRequestProcessedEvent,
)
from .match_events import (
    MatchCompletedEvent,
    MatchReopenedEvent,
    IndividualMatchCompletedEvent,
)
from .competition_events import (
    CompetitionCreatedEvent,
    CompetitionCompletedEvent,
    InscriptionCreatedEvent,
)

# Import notification handlers to auto-register them
from . import notification_handlers  # noqa: F401

__all__ = [
    # Core event system
    "DomainEvent",
    "EventBus",
    # User domain events
    "DirectorPromotedEvent",
    "DirectorRequestCreatedEvent",
    "DirectorRequestProcessedEvent",
    "VenueManagerRequestCreatedEvent",
    "VenueManagerRequestProcessedEvent",
    # Match domain events
    "MatchCompletedEvent",
    "MatchReopenedEvent",
    "IndividualMatchCompletedEvent",
    # Competition domain events
    "CompetitionCreatedEvent",
    "CompetitionCompletedEvent",
    "InscriptionCreatedEvent",
]
