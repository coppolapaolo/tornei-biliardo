"""Quante delle ultime settimane una persona ha giocato o si è allenata (ADR-108).

Al posto di una serie che si azzera: chi salta una settimana scende di uno, e
la settimana dopo può già risalire.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any, Iterator, Optional, Tuple

from sqlalchemy import select

from models.base import db
from models.certificazione import Vista
from models.challenge.models import ChallengeAttempt
from models.exam.models import ExamAttempt
from models.kpi.calendario import SETTIMANA, giorno_locale, lunedi, oggi
from models.kpi.presenze import presenze_in_gara, presenze_in_sfida
from models.training_sheet.models import TrainingSession

#: Tre mesi: abbastanza perché una vacanza non pesi, poco perché conti l'oggi.
SETTIMANE_GUARDATE = 12

GIORNO = timedelta(days=1)

#: Dove si vede che una persona si è allenata: chi, e quando.
_ALLENAMENTI: Tuple[Tuple[Any, Any], ...] = (
    (ChallengeAttempt.user_id, ChallengeAttempt.attempted_at),
    (TrainingSession.user_id, TrainingSession.started_at),
    (ExamAttempt.user_id, ExamAttempt.started_at),
)


def settimane_attive(user_id: int) -> int:
    """Da 0 a ``SETTIMANE_GUARDATE``, compresa la settimana in corso."""
    prima = lunedi(oggi()) - SETTIMANA * (SETTIMANE_GUARDATE - 1)
    # Un giorno di margine: il lunedì italiano comincia prima di quello UTC.
    dal = datetime.combine(prima, time.min) - GIORNO
    settimane = {lunedi(giorno) for giorno in _giorni_attivi(user_id, dal)}
    return sum(settimana >= prima for settimana in settimane)


def _giorni_attivi(user_id: int, dal: datetime) -> Iterator[date]:
    for presenza in presenze_in_gara(dal, user_id):
        yield presenza.giorno
    for presenza in presenze_in_sfida(Vista.TUTTE, dal, user_id):
        yield presenza.giorno
    for istante in istanti_di_allenamento(user_id, dal):
        yield giorno_locale(istante)


def istanti_di_allenamento(
    user_id: int, dal: Optional[datetime] = None
) -> Iterator[datetime]:
    """Quando una persona si è allenata: prove, sedute di una scheda, esami."""
    for chi, quando in _ALLENAMENTI:
        query = select(quando).where(chi == user_id)
        if dal is not None:
            query = query.where(quando >= dal)
        yield from db.session.scalars(query)
