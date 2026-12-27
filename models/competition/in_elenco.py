"""Quali gare si mostrano negli elenchi (ADR-109)."""

from __future__ import annotations

from typing import Any, Optional

from models.base import db
from models.competition.models import Gara, Inscription
from models.segnalazione.models import TipoContenuto
from models.segnalazione.visibilita import in_elenco


def gara_in_elenco(user_id: Optional[int] = None) -> Any:
    """Condizione SQL: la gara non è nascosta, o ``user_id`` è iscritto o la
    dirige, e allora la vede come prima."""
    visibile = in_elenco(TipoContenuto.GARA, Gara.id)
    if user_id is None:
        return visibile
    sue = db.select(Inscription.gara_id).where(Inscription.user_id == user_id)
    return db.or_(visibile, Gara.director_id == user_id, Gara.id.in_(sue))
