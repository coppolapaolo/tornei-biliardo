# routes/player/__init__.py
"""Player routes package.

This package contains all player-related routes decomposed into logical modules:
- profile: User profile, privacy settings, account management
- amici: Gli amici e le richieste (ADR-122)
- competitions: Gara inscriptions, history
- matches: Match operations, rack management
- notifications: Notifications, venue manager requests
- avvisi: Gli avvisi sul telefono (ADR-114)
- challenges: Challenge system integration
- percorsi: I percorsi di scoperta (ADR-107)
- statistiche: Le statistiche personali (ADR-111)
"""

from flask import Blueprint

player_bp = Blueprint("player", __name__)

# Import all route modules to register their routes with the blueprint.
# Servono per l'effetto collaterale (registrano le route sul blueprint),
# non per il nome che legano: F401 qui e' atteso.
from . import (  # noqa: F401,E402
    profile,
    privacy,
    amici,
    account,
    exports,
    competitions,
    matches,
    notifications,
    avvisi,
    challenges,
    geo,
    percorsi,
    statistiche,
    playoff,
    giudizio,
)

__all__ = ["player_bp"]
