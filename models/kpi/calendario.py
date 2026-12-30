"""Giorni e settimane dei KPI, nell'ora italiana (ADR-100).

I KPI li legge l'amministratore e descrivono serate vere: una partita finita
all'una di notte appartiene al giorno che segnava l'orologio della sala, non a
quello UTC del database. Il fuso è quello di ripiego dell'app, uno per tutti,
così il numero non cambia con chi lo guarda.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import List

from models.base import utc_now
from utils.local_time import FALLBACK_TIMEZONE, UTC

SETTIMANA = timedelta(days=7)


def giorno_locale(quando: datetime) -> date:
    """Il giorno italiano di un istante salvato in UTC."""
    return quando.replace(tzinfo=UTC).astimezone(FALLBACK_TIMEZONE).date()


def oggi() -> date:
    return giorno_locale(utc_now())


def lunedi(giorno: date) -> date:
    """Il lunedì della settimana di ``giorno``: la settimana si chiama così."""
    return giorno - timedelta(days=giorno.weekday())


def settimane_complete(al: date, quante: int) -> List[date]:
    """I lunedì delle ultime ``quante`` settimane finite, dalla più vecchia.

    Quella in corso resta fuori: confrontata con le altre sembrerebbe sempre
    un calo.
    """
    in_corso = lunedi(al)
    return [in_corso - SETTIMANA * n for n in range(quante, 0, -1)]


def istante(giorno: date, ora: time = time.min) -> datetime:
    """In UTC, l'istante in cui l'orologio italiano segna ``ora`` di ``giorno``."""
    locale = datetime.combine(giorno, ora, tzinfo=FALLBACK_TIMEZONE)
    return locale.astimezone(UTC).replace(tzinfo=None)


def ora_locale(quando: datetime) -> time:
    """L'ora italiana di un istante salvato in UTC."""
    return quando.replace(tzinfo=UTC).astimezone(FALLBACK_TIMEZONE).time()
