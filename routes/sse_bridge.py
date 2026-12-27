# routes/sse_bridge.py
"""SSE Event Bridge - Connects Domain Events to SSE.

This module subscribes to EventBus domain events and routes them to the
appropriate SSE scopes (gara, user, trio).

Architecture:
    Domain Events (EventBus) → SSE Bridge (this module) → live_event store
        (models/live_event.py)

Usage:
    Import this module in app.py to register handlers:
        from routes import sse_bridge  # noqa: F401

Events Routed:
    - MatchCompletedEvent → gara scope (match_completed), user scope
        (my_match_completed)
    - CompetitionCompletedEvent → gara scope (gara_completed)
    - InscriptionCreatedEvent → gara scope (inscription_added)
"""

import logging

from models.events.base import EventBus
from models.events.match_events import MatchCompletedEvent
from models.events.competition_events import (
    CompetitionCompletedEvent,
    InscriptionCreatedEvent,
)
from models.live_event import emit_gara_event, emit_user_event

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════════
# Match Events → Gara + User SSE
# ═══════════════════════════════════════════════════════════════════════════


@EventBus.subscribe(MatchCompletedEvent)
def on_match_completed(event: MatchCompletedEvent) -> None:
    """Route match completed event to SSE.

    Routes to:
        - gara scope: match_completed (if gara_id present)
        - user scope: my_match_completed (for both players)
    """
    logger.debug(f"SSE Bridge: MatchCompletedEvent match_id={event.match_id}")

    # Route to gara scope (for gara detail page viewers)
    if event.gara_id:
        emit_gara_event(
            event.gara_id,
            "match_completed",
            {
                "match_id": event.match_id,
                "winner_id": event.winner_id,
                "winner_name": event.winner_name,
                "score": event.score,
                "player1_id": event.player1_id,
                "player2_id": event.player2_id,
            },
        )

    # Route to user scope (for player dashboards)
    for player_id in [event.player1_id, event.player2_id]:
        if player_id:
            emit_user_event(
                player_id,
                "my_match_completed",
                {
                    "match_id": event.match_id,
                    "is_winner": player_id == event.winner_id,
                    "score": event.score,
                },
            )


# ═══════════════════════════════════════════════════════════════════════════
# Competition Events → Gara SSE
# ═══════════════════════════════════════════════════════════════════════════


@EventBus.subscribe(CompetitionCompletedEvent)
def on_competition_completed(event: CompetitionCompletedEvent) -> None:
    """Route competition completed event to SSE."""
    logger.debug(f"SSE Bridge: CompetitionCompletedEvent gara_id={event.gara_id}")

    emit_gara_event(
        event.gara_id,
        "gara_completed",
        {
            "gara_id": event.gara_id,
            "winner_id": event.winner_id,
            "winner_name": event.winner_name,
            "total_rounds": event.total_rounds,
        },
    )


@EventBus.subscribe(InscriptionCreatedEvent)
def on_inscription_created(event: InscriptionCreatedEvent) -> None:
    """Route inscription created event to SSE."""
    logger.debug(f"SSE Bridge: InscriptionCreatedEvent gara_id={event.gara_id}")

    emit_gara_event(
        event.gara_id,
        "inscription_added",
        {
            "gara_id": event.gara_id,
            "user_id": event.user_id,
            "username": event.username,
            "inscription_status": event.inscription_status,
        },
    )
