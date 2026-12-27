"""Quali esercizi si mostrano nel catalogo e dove se ne sceglie uno (ADR-109)."""

from __future__ import annotations

from typing import Any, Optional

from ..base import db
from ..segnalazione.models import TipoContenuto
from ..segnalazione.visibilita import in_elenco
from .models import Challenge


def esercizi_in_elenco(user_id: Optional[int] = None) -> Any:
    """La query degli esercizi attivi e non nascosti.

    Chi ne ha creato uno segnalato lo ritrova fra i suoi: deve correggerlo.
    """
    visibile = in_elenco(TipoContenuto.ESERCIZIO, Challenge.id)
    if user_id is not None:
        visibile = db.or_(visibile, Challenge.created_by_id == user_id)
    return db.session.query(Challenge).filter(Challenge.is_active.is_(True), visibile)
