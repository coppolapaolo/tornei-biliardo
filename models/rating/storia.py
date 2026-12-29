"""La storia dell'Elo di un giocatore, partita per partita.

Il registro (`MatchRatingHistory`) nasce per annullare e ricalcolare. Qui si
legge: un passo per partita, con il valore dell'avversario in quel momento.
L'ordine è quello in cui le partite sono entrate nel calcolo, cioè l'id: un
ricalcolo riscrive le righe e le rimette in fila, ma ne azzera le date.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, or_, select
from sqlalchemy.orm import aliased

from models.base import db
from models.certificazione import Vista
from models.individual_match.match_models import IndividualMatch
from models.match.models import Match
from models.rating.models import MatchRatingHistory, RatingSystem

#: Quale pool muovono le partite di ogni vista (ADR-083).
SISTEMA_DELLA_VISTA: Dict[Vista, RatingSystem] = {
    Vista.TORNEI: RatingSystem.ELO,
    Vista.CONFERMATE: RatingSystem.ELO_GLOBAL,
    Vista.TUTTE: RatingSystem.ELO_ALL,
}


@dataclass(frozen=True)
class Passo:
    """Una partita che ha mosso l'Elo di un giocatore."""

    #: Da dove viene, come `MatchEntry`: ``source`` e ``match_id``.
    partita: Tuple[str, int]
    quando: Optional[datetime]
    prima: float
    dopo: float
    #: L'Elo dell'avversario prima della partita. ``None`` in una partita a
    #: tre, dove gli avversari sono due.
    avversario: Optional[float]


def storia_di(user_id: int, sistema: RatingSystem) -> List[Passo]:
    """Tutti i passi di ``user_id`` nel pool, dal primo."""
    altri = aliased(MatchRatingHistory)
    query = (
        select(
            MatchRatingHistory,
            func.coalesce(
                Match.ended_at,
                Match.created_at,
                IndividualMatch.ended_at,
                IndividualMatch.scheduled_at,
            ),
            func.count(altri.id),
            func.max(altri.old_rating),
        )
        .outerjoin(Match, Match.id == MatchRatingHistory.match_id)
        .outerjoin(
            IndividualMatch,
            IndividualMatch.id == MatchRatingHistory.individual_match_id,
        )
        .outerjoin(
            altri,
            (altri.rating_system == MatchRatingHistory.rating_system)
            & (altri.user_id != MatchRatingHistory.user_id)
            & or_(
                altri.match_id == MatchRatingHistory.match_id,
                altri.individual_match_id == MatchRatingHistory.individual_match_id,
            ),
        )
        .where(_righe_di(user_id, sistema))
        .group_by(MatchRatingHistory.id)
        .order_by(MatchRatingHistory.id)
    )
    return [
        Passo(
            partita=(
                ("tournament", riga.match_id)
                if riga.match_id is not None
                else ("individual", riga.individual_match_id)
            ),
            quando=quando,
            prima=riga.old_rating,
            dopo=riga.new_rating,
            avversario=elo_avversario if quanti == 1 else None,
        )
        for riga, quando, quanti, elo_avversario in db.session.execute(query)
    ]


def elo_della_sfida(
    user_id: int, sfida_id: int, sistema: RatingSystem
) -> Optional[int]:
    """Di quanti punti una sfida ha mosso l'Elo; ``None`` se non l'ha mosso."""
    riga = db.session.execute(
        select(MatchRatingHistory.old_rating, MatchRatingHistory.new_rating).where(
            _righe_di(user_id, sistema),
            MatchRatingHistory.individual_match_id == sfida_id,
        )
    ).first()
    return round(riga.new_rating) - round(riga.old_rating) if riga else None


def _righe_di(user_id: int, sistema: RatingSystem) -> Any:
    return (MatchRatingHistory.user_id == user_id) & (
        MatchRatingHistory.rating_system == sistema
    )
