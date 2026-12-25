"""«Questo turno è chiuso?»: la domanda, in un posto solo.

Un turno è chiuso quando ha delle partite e sono tutte concluse. La X e il
riposo non fanno eccezione: nascono già conclusi.

È il fatto delle **partite**. Cosa manca ancora per avviare il turno dopo — la
prova della X da convalidare, gli esercizi fra i turni — lo dice
`models/competition/pendenze_turno.py`, che parte da qui.
"""

from __future__ import annotations

from typing import Any, Iterable, Set

from models.status_enum import MatchStatus


def turni_chiusi(partite: Iterable[Any]) -> Set[int]:
    """I turni con partite, tutte concluse.

    Bastano `round_number` e `status`: vanno bene le partite e le righe di una
    query su quelle due colonne.
    """
    partite = [p for p in partite if p.round_number is not None]
    aperti = {p.round_number for p in partite if not MatchStatus.is_finished(p.status)}
    return {p.round_number for p in partite} - aperti


__all__ = ["turni_chiusi"]
