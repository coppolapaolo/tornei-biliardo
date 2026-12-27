"""«È di prova?» — per chi deve scartare (ADR-058).

Gamification e notifiche non devono reagire a ciò che succede dentro una
competizione di prova. Qui c'è la domanda, in tre forme: per una gara, per
un campionato, per un evento di dominio. Le risposte passano da query a
colonna singola con `include_prova=True`: il filtro di visibilità non deve
poter rispondere «non esiste» a chi chiede proprio se è una prova.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select


def gara_e_di_prova(gara_id: Optional[int]) -> bool:
    if not gara_id:
        return False
    from models.base import db
    from models.competition.models import Gara

    valore = db.session.execute(
        select(Gara.is_prova)
        .where(Gara.id == gara_id)
        .execution_options(include_prova=True)
    ).scalar()
    return bool(valore)


def campionato_e_di_prova(campionato_id: Optional[int]) -> bool:
    if not campionato_id:
        return False
    from models.base import db
    from models.campionato.models import Campionato

    valore = db.session.execute(
        select(Campionato.is_prova)
        .where(Campionato.id == campionato_id)
        .execution_options(include_prova=True)
    ).scalar()
    return bool(valore)
