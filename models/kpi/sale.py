"""Quanto si gioca in ogni sala: i due totali della sua scheda (ADR-100)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import DefaultDict, Dict, Iterable, Set, Tuple

from models.certificazione import VISTA_PREDEFINITA
from models.kpi.presenze import Presenza, presenze_in_gara, presenze_in_sfida


@dataclass(frozen=True)
class ContoSala:
    #: Persone diverse che ci hanno giocato, registrate o no.
    giocatori: int = 0
    #: Partite di gara e sfide confermate.
    partite: int = 0


def conti_delle_sale() -> DefaultDict[int, ContoSala]:
    """Per id di sala; una sala in cui non si è mai giocato vale zero."""
    presenze = presenze_in_gara() + presenze_in_sfida(VISTA_PREDEFINITA)
    return defaultdict(ContoSala, conta_per_sala(presenze))


def conta_per_sala(presenze: Iterable[Presenza]) -> Dict[int, ContoSala]:
    """Le partite senza sala non contano per nessuna."""
    giocatori: DefaultDict[int, Set[int]] = defaultdict(set)
    partite: DefaultDict[int, Set[Tuple[str, int]]] = defaultdict(set)
    for presenza in presenze:
        if presenza.sala_id is not None:
            giocatori[presenza.sala_id].add(presenza.user_id)
            partite[presenza.sala_id].add(presenza.partita)
    return {
        sala: ContoSala(giocatori=len(giocatori[sala]), partite=len(partite[sala]))
        for sala in partite
    }
