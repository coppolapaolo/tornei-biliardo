"""Cambiare un risultato in mezzo alla storia dell'ELO, senza approssimare.

L'ELO dipende dall'ordine: una partita corretta cambia anche ciò che le
partite giocate dopo hanno spostato. Rifare tutto da zero
(`RatingCalculationService.recalculate_all_pools`) è esatto, ma costa quanto
l'intera storia. Qui si **riavvolge** fino a prima della partita, il chiamante
la corregge, e si **rigioca** solo quello che viene dopo, nello stesso ordine.

L'ordine è quello di `MatchRatingHistory.id`: le righe nascono quando una
partita entra nel conto, dal vivo come nel ricalcolo, e ognuna porta il rating
che il giocatore aveva prima (`old_rating`). Riavvolgere è rimettere quello.

Un disallineamento più vecchio della partita corretta resta com'è: la
correzione mostra solo i propri effetti. Lo rimette a posto
`scripts/recalc_elo.py`.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Dict, List, Optional, Tuple

from models.base import db

from .calculation_service import RatingCalculationService
from .eligibility import RatingEligibility
from .models import MatchRatingHistory, PlayerRating, RatingSystem

#: Una partita di gara o una sfida: `(match_id, individual_match_id)`.
Fonte = Tuple[Optional[int], Optional[int]]

POOL = (RatingSystem.ELO, RatingSystem.ELO_GLOBAL, RatingSystem.ELO_ALL)


@contextmanager
def elo_rigiocato(match) -> Iterator[None]:
    """Dentro il blocco si cambia il risultato di `match`; l'ELO torna esatto.

    Senza transazione propria: il chiamante ne ha una, e un errore nel blocco
    annulla tutto insieme.
    """
    db.session.flush()
    tolte: Dict[RatingSystem, List[Fonte]] = {}
    for sistema in POOL:
        inizio = _prima_riga(match, sistema)
        tolte[sistema] = _riavvolgi(sistema, inizio) if inizio is not None else []

    yield

    db.session.flush()
    if RatingEligibility.exclusion_reason(match) is None:
        # Di solito l'ha già fatto l'evento di chiusura, e qui non succede
        # niente. Il bus però ingoia gli errori: qui si vedrebbero.
        RatingCalculationService.process_match_result(match, systems=list(POOL))
    for sistema, fonti in tolte.items():
        _rigioca(sistema, [f for f in fonti if f != (match.id, None)])
    db.session.flush()


def _prima_riga(match, sistema: RatingSystem) -> Optional[int]:
    """Da quale riga della storia si riavvolge, o `None` se da nessuna.

    È la prima riga della partita. Una partita che non contava, chiusa a
    tavolino, può cominciare a contare con la correzione: si riavvolge fino
    alla prima partita chiusa dopo di lei.
    """
    from models.individual_match.models import IndividualMatch
    from models.match.models import Match

    righe = db.session.query(db.func.min(MatchRatingHistory.id)).filter(
        MatchRatingHistory.rating_system == sistema
    )
    sua = righe.filter(MatchRatingHistory.match_id == match.id).scalar()
    if sua is not None or not match.is_walkover or match.ended_at is None:
        return sua
    return (
        righe.outerjoin(Match, Match.id == MatchRatingHistory.match_id)
        .outerjoin(
            IndividualMatch,
            IndividualMatch.id == MatchRatingHistory.individual_match_id,
        )
        .filter(
            db.func.coalesce(Match.ended_at, IndividualMatch.ended_at) > match.ended_at
        )
        .scalar()
    )


def _riavvolgi(sistema: RatingSystem, inizio: int) -> List[Fonte]:
    """Toglie la storia da `inizio` in poi; restituisce le partite, in ordine."""
    from models.user.models import User

    righe = (
        MatchRatingHistory.query.filter(
            MatchRatingHistory.rating_system == sistema,
            MatchRatingHistory.id >= inizio,
        )
        .order_by(MatchRatingHistory.id)
        .all()
    )
    prima: Dict[int, float] = {}
    triangoli: Dict[int, int] = {}
    fonti: Dict[Fonte, None] = {}
    for riga in righe:
        prima.setdefault(riga.user_id, riga.old_rating)
        triangoli[riga.user_id] = (
            triangoli.get(riga.user_id, 0) + riga.robustness_increment
        )
        fonti.setdefault((riga.match_id, riga.individual_match_id))
        db.session.delete(riga)

    rating = {
        r.user_id: r
        for r in PlayerRating.query.filter(
            PlayerRating.rating_system == sistema, PlayerRating.user_id.in_(prima)
        )
    }
    utenti = (
        {u.id: u for u in User.query.filter(User.id.in_(prima))}
        if sistema == RatingSystem.ELO
        else {}
    )
    for user_id, valore in prima.items():
        obj = rating.get(user_id)
        if obj is None:
            continue
        obj.rating_value = valore
        obj.robustness = max(0, obj.robustness - triangoli[user_id])
        mai_giocato = obj.robustness == 0
        if mai_giocato:
            db.session.delete(obj)
        if user_id in utenti:
            utenti[user_id].elo_rating = None if mai_giocato else int(round(valore))
    db.session.flush()
    return list(fonti)


def _rigioca(sistema: RatingSystem, fonti: List[Fonte]) -> None:
    from models.individual_match.models import IndividualMatch
    from models.match.models import Match

    if not fonti:
        return
    # Partite e rating si leggono una volta: la storia dopo può essere lunga.
    partite = _per_id(Match, [m for m, _ in fonti if m is not None])
    sfide = _per_id(IndividualMatch, [s for _, s in fonti if s is not None])
    rating = {r.user_id: r for r in PlayerRating.query.filter_by(rating_system=sistema)}
    with db.session.no_autoflush:
        for match_id, sfida_id in fonti:
            if match_id is not None:
                RatingCalculationService.process_match_result(
                    partite[match_id], systems=[sistema], rating=rating
                )
            else:
                RatingCalculationService.process_individual_match_result(
                    sfide[sfida_id], sistema, rating
                )
    db.session.flush()


def _per_id(modello, ids: List[int]) -> dict:
    return {r.id: r for r in modello.query.filter(modello.id.in_(ids))}


__all__ = ["elo_rigiocato"]
