"""Petali doppi attorno a un centro: fuori quanti, dentro quanti di loro.

Come nella rosa è l'**area** a dire il numero, quindi il raggio cresce con la
radice. Attorno al centro resta un bottone, uguale per tutti, da cui partono:
così anche un petalo da uno si vede e si tocca.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Sequence, Tuple

from models.grafici.polare import GIRO, punto, spicchio

LATO = 320
CENTRO = LATO / 2
_BOTTONE = 24.0
_FUORI = 130.0
_CIFRA = 14.0
_STACCO = 0.03


@dataclass(frozen=True)
class Petalo:
    quanti: int
    di_loro: int
    tracciato: str
    tracciato_dentro: str
    #: Tutto lo spicchio, trasparente: si tocca questo.
    bersaglio: str
    #: Dove scrivere il numero.
    x: float
    y: float


@dataclass(frozen=True)
class Corolla:
    petali: List[Petalo]
    lato: int = LATO
    centro: float = CENTRO
    bottone: float = _BOTTONE


def corolla(valori: Sequence[Tuple[int, int]]) -> Corolla:
    """Un petalo per coppia, in senso orario dall'alto, anche quelli a zero."""
    massimo = max([1, *(quanti for quanti, _di_loro in valori)])
    passo = GIRO / len(valori)
    return Corolla(
        [_petalo(i * passo, passo, massimo, *v) for i, v in enumerate(valori)]
    )


def _petalo(da: float, passo: float, massimo: int, quanti: int, di_loro: int) -> Petalo:
    x, y = punto(CENTRO, _raggio(quanti, massimo) + _CIFRA, da + passo / 2)
    return Petalo(
        quanti=quanti,
        di_loro=di_loro,
        tracciato=_spicchio(quanti, massimo, da, passo),
        tracciato_dentro=_spicchio(di_loro, massimo, da, passo),
        bersaglio=spicchio(CENTRO, _BOTTONE, CENTRO, da, da + passo),
        x=x,
        y=y,
    )


def _raggio(quanti: int, massimo: int) -> float:
    """Il raggio che dà allo spicchio, tolto il bottone, un'area giusta."""
    piena = _FUORI**2 - _BOTTONE**2
    return math.sqrt(_BOTTONE**2 + piena * quanti / massimo)


def _spicchio(quanti: int, massimo: int, da: float, passo: float) -> str:
    if not quanti:
        return ""
    raggio = _raggio(quanti, massimo)
    return spicchio(CENTRO, _BOTTONE, raggio, da + _STACCO, da + passo - _STACCO)
