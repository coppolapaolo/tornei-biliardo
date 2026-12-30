"""Dalle gare alle sfide, e chi ha acceso gli avvisi sul telefono (ADR-127)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, Set

from sqlalchemy import select

from models.base import db
from models.certificazione import Vista
from models.kpi.attivita import persone_vere
from models.kpi.misure import Quota
from models.kpi.presenze import Presenza, presenze_in_gara, presenze_in_sfida
from models.notification.push_models import PushSubscription


@dataclass(frozen=True)
class AvvisiAccesi:
    #: I telefoni e i computer collegati: una persona può averne più d'uno.
    dispositivi: int
    #: Fra chi ha giocato da ``dal`` in poi.
    solo_gare: Quota
    anche_sfide: Quota


def avvisi_accesi(dal: datetime) -> AvvisiAccesi:
    di_chi = db.session.execute(select(PushSubscription.user_id)).scalars().all()
    persone = persone_vere().keys()
    sfide = _chi(presenze_in_sfida(Vista.TUTTE, dal)) & persone
    solo_gare = (_chi(presenze_in_gara(dal)) & persone) - sfide
    accesi = set(di_chi)
    return AvvisiAccesi(
        dispositivi=len(di_chi),
        solo_gare=Quota(len(solo_gare & accesi), len(solo_gare)),
        anche_sfide=Quota(len(sfide & accesi), len(sfide)),
    )


def dalla_gara_alla_sfida() -> Quota:
    """Di chi ha giocato una gara, quanti hanno poi giocato una sfida."""
    persone = persone_vere().keys()
    prima_gara: Dict[int, datetime] = {}
    for p in presenze_in_gara():
        if p.user_id in persone:
            prima_gara[p.user_id] = min(p.quando, prima_gara.get(p.user_id, p.quando))
    dopo = {
        p.user_id
        for p in presenze_in_sfida(Vista.TUTTE)
        if p.user_id in prima_gara and p.quando > prima_gara[p.user_id]
    }
    return Quota(len(dopo), len(prima_gara))


def _chi(presenze: Iterable[Presenza]) -> Set[int]:
    return {p.user_id for p in presenze}
