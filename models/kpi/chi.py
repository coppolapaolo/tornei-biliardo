"""I nomi dietro un numero (ADR-125)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Set, Tuple

from sqlalchemy import select

from models.base import db
from models.kpi.calendario import giorno_locale
from models.user.models import User


@dataclass(frozen=True)
class RigaPersona:
    """Una persona, quante volte e quando l'ultima."""

    user: User
    volte: int
    ultima: datetime

    @property
    def ultimo_giorno(self) -> date:
        return giorno_locale(self.ultima)


def chi_c_e_dietro(volte: Iterable[Tuple[int, datetime, Any]]) -> List[RigaPersona]:
    """Le persone, da chi l'ha fatto più volte.

    Ogni elemento è chi, quando e **quale volta**: due elementi con la stessa
    terza parte sono una volta sola.
    """
    quali: Dict[int, Set[Any]] = defaultdict(set)
    ultime: Dict[int, datetime] = {}
    for user_id, quando, quale in volte:
        quali[user_id].add(quale)
        ultime[user_id] = max(quando, ultime.get(user_id, quando))
    utenti = db.session.execute(select(User).where(User.id.in_(quali.keys())))
    return sorted(
        (RigaPersona(u, len(quali[u.id]), ultime[u.id]) for u in utenti.scalars()),
        key=lambda riga: (riga.volte, riga.ultima),
        reverse=True,
    )
