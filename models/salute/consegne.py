"""Le consegne che non sono riuscite: senza una riga, non lo saprebbe nessuno.

Si scrivono solo quelle mancate, che sono rare: una riga per ogni avviso
partito terrebbe occupato il database a ogni notifica (ADR-106).
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Sequence

from models.base import db
from models.salute.models import MancataConsegna
from models.transaction.manager import transactional

logger = logging.getLogger(__name__)


class Canale(Enum):
    PUSH = "push"
    EMAIL = "email"


def annota_mancate(canale: Canale, motivi: Sequence[str]) -> None:
    """Non solleva mai: chi chiama ha già un guasto da raccontare."""
    if not motivi:
        return
    try:
        _scrivi(canale, motivi)
    except Exception as errore:  # noqa: BLE001 - vedi sopra
        logger.warning("Consegna mancata non annotata: %s", type(errore).__name__)


@transactional(domain="salute")
def _scrivi(canale: Canale, motivi: Sequence[str]) -> None:
    db.session.add_all(
        MancataConsegna(canale=canale.value, motivo=motivo[:80]) for motivo in motivi
    )
