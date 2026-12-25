"""Leggere un utente anche dopo che è stato anonimizzato."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select

from models.base import db

from .models import User


def utente_anche_cancellato(user_id: Optional[int]) -> Optional[User]:
    """L'utente con questo id, anche se anonimizzato.

    Un giocatore riscattato è la sorgente di un'unione, quindi anonimizzato: il
    filtro della soft delete lo nasconde anche a ``db.session.get`` appena non
    è più nella sessione. Le richieste devono però continuare a dire chi era.
    """
    if user_id is None:
        return None
    return db.session.execute(
        select(User).where(User.id == user_id).execution_options(include_deleted=True)
    ).scalar_one_or_none()
