"""I segnali che qualcuno sta rovinando la community (ADR-100)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, List

from sqlalchemy import select

from models.base import db
from models.competition.models import Gara
from models.giudizio.models import GaraContesa, GiudizioGara
from models.individual_match.match_models import IndividualMatch
from models.kpi.calendario import giorno_locale, lunedi


@dataclass(frozen=True)
class Disturbi:
    """Per settimana, nell'ordine di quelle richieste."""

    non_ho_giocato: List[int]
    gare_contestate: List[int]
    sfide_contestate: List[int]


def disturbi(settimane: List[date], dal: datetime) -> Disturbi:
    vere = select(Gara.id).where(Gara.is_prova.is_(False))
    return Disturbi(
        non_ho_giocato=_per_settimana(
            settimane,
            dal,
            GiudizioGara.created_at,
            GiudizioGara.non_giocata.is_(True),
            GiudizioGara.gara_id.in_(vere),
        ),
        gare_contestate=_per_settimana(
            settimane, dal, GaraContesa.avvisata_at, GaraContesa.gara_id.in_(vere)
        ),
        sfide_contestate=_per_settimana(settimane, dal, IndividualMatch.contested_at),
    )


def _per_settimana(
    settimane: List[date], dal: datetime, quando: Any, *condizioni: Any
) -> List[int]:
    righe = db.session.execute(select(quando).where(quando >= dal, *condizioni))
    conti = Counter(lunedi(giorno_locale(q)) for q in righe.scalars())
    return [conti[s] for s in settimane]
