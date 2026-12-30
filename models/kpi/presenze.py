"""Chi ha giocato, quando e dove: una riga per giocatore e partita (ADR-100).

È la vista «di tutti» delle due tabelle delle partite. Le partite di **una**
persona le legge `models/partite/` (ADR-096); qui si contano molti giocatori
insieme, con le stesse condizioni di `models/certificazione.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, Iterator, List, Optional, Tuple

from sqlalchemy import func, select

from models.base import db
from models.campionato.models import Campionato
from models.certificazione import Vista, partite_della_vista, sfide_della_vista
from models.competition.models import Gara
from models.individual_match.match_models import IndividualMatch
from models.kpi.calendario import giorno_locale
from models.location.models import BilliardHall
from models.match.models import Match, TrioMatch


@dataclass(frozen=True)
class Presenza:
    """Un giocatore in una partita finita."""

    partita: Tuple[str, int]
    user_id: int
    #: Quando è finita, in UTC.
    quando: datetime
    sala_id: Optional[int]

    @property
    def giorno(self) -> date:
        return giorno_locale(self.quando)


def presenze_in_gara(
    dal: Optional[datetime] = None, user_id: Optional[int] = None
) -> List[Presenza]:
    """Le partite di gara finite: niente X, prove o gare cancellate.

    Di tutti, o di una persona sola con ``user_id``.

    In una partita a tre `Match` porta solo due dei giocatori: il terzo si
    legge da `TrioMatch`, e chi sta in entrambi conta una volta.
    """
    colonne = (
        (Match.player1_id, False),
        (Match.player2_id, False),
        (TrioMatch.player1_id, True),
        (TrioMatch.player2_id, True),
        (TrioMatch.player3_id, True),
    )
    query = [_in_gara(giocatore, trio, dal, user_id) for giocatore, trio in colonne]
    return _presenze("gara", query)


def presenze_in_sfida(
    vista: Vista, dal: Optional[datetime] = None, user_id: Optional[int] = None
) -> List[Presenza]:
    """Le sfide individuali che ``vista`` comprende, di tutti o di una persona."""
    colonne = (IndividualMatch.player1_id, IndividualMatch.player2_id)
    return _presenze("sfida", [_in_sfida(g, vista, dal, user_id) for g in colonne])


def _in_gara(
    giocatore: Any, trio: bool, dal: Optional[datetime], user_id: Optional[int]
) -> Any:
    # Le partite più vecchie possono non avere orari: vale il giorno della gara.
    fine = func.coalesce(Match.ended_at, Match.created_at, Gara.date)
    query = (
        select(
            Match.id,
            giocatore,
            fine,
            func.coalesce(Gara.billiard_hall_id, Campionato.default_venue_id),
            Gara.location,
        )
        .join(Gara, Gara.id == Match.gara_id)
        .outerjoin(Campionato, Campionato.id == Gara.campionato_id)
        .where(
            giocatore.isnot(None),
            Match.is_bye.is_(False),
            Gara.is_prova.is_(False),
            Gara.deleted_at.is_(None),
            partite_della_vista(Vista.TORNEI, giocatore),
        )
    )
    if trio:
        query = query.join(TrioMatch, TrioMatch.match_id == Match.id)
    return _filtra(query, giocatore, user_id, fine, dal)


def _in_sfida(
    giocatore: Any, vista: Vista, dal: Optional[datetime], user_id: Optional[int]
) -> Any:
    fine = func.coalesce(IndividualMatch.ended_at, IndividualMatch.scheduled_at)
    query = select(
        IndividualMatch.id,
        giocatore,
        fine,
        IndividualMatch.billiard_hall_id,
        IndividualMatch.location,
    ).where(sfide_della_vista(vista, user_id=giocatore))
    return _filtra(query, giocatore, user_id, fine, dal)


def _filtra(
    query: Any,
    giocatore: Any,
    user_id: Optional[int],
    fine: Any,
    dal: Optional[datetime],
) -> Any:
    if user_id is not None:
        query = query.where(giocatore == user_id)
    return query if dal is None else query.where(fine >= dal)


def _presenze(tipo: str, query: List[Any]) -> List[Presenza]:
    sale = _sale_per_nome()
    return list(dict.fromkeys(_leggi(tipo, query, sale)))


def _leggi(tipo: str, query: List[Any], sale: Dict[str, int]) -> Iterator[Presenza]:
    for una in query:
        for partita_id, user_id, quando, sala_id, luogo in db.session.execute(una):
            yield Presenza(
                partita=(tipo, partita_id),
                user_id=user_id,
                quando=quando,
                sala_id=sala_id or sale.get(luogo),
            )


def _sale_per_nome() -> Dict[str, int]:
    """Le righe più vecchie hanno solo il nome della sala, come `Gara.venue`."""
    righe = db.session.execute(select(BilliardHall.name, BilliardHall.id))
    return {nome: sala_id for nome, sala_id in righe}
