"""Una rosa di petali: l'**area** di ogni petalo è la sua quota.

Il raggio cresce con la radice del valore. Con il raggio proporzionale al
valore, un petalo doppio sembrerebbe quattro volte più grande.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from models.grafici.polare import GIRO, punto, spicchio

LARGHEZZA = 360
ALTEZZA = 270
CENTRO_X = LARGHEZZA / 2
CENTRO_Y = 152.0
RAGGIO = 108.0
_ETICHETTA = 18.0
_STACCO = 0.03


@dataclass(frozen=True)
class Petalo:
    nome: str
    percento: int
    tracciato: str
    x: float
    y: float
    #: Il valore di ``text-anchor`` che tiene la scritta fuori dal petalo.
    ancora: str


@dataclass(frozen=True)
class Rosa:
    petali: List[Petalo]
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA
    centro: Tuple[float, float] = (CENTRO_X, CENTRO_Y)


def rosa(valori: Sequence[Tuple[str, int]]) -> Optional[Rosa]:
    """La rosa di questi valori, dal più grande, o ``None`` se sono tutti zero."""
    presenti = sorted(
        ((nome, valore) for nome, valore in valori if valore > 0),
        key=lambda voce: -voce[1],
    )
    if not presenti:
        return None
    totale = sum(valore for _, valore in presenti)
    massimo = presenti[0][1]
    # Mai più larghi di un terzo di giro: con un solo tipo di errore il petalo
    # diventerebbe un cerchio, che non si legge come una quota.
    passo = GIRO / max(len(presenti), 3)
    return Rosa(
        petali=[
            _petalo(nome, valore / totale, valore / massimo, indice * passo, passo)
            for indice, (nome, valore) in enumerate(presenti)
        ]
    )


def _petalo(
    nome: str, quota: float, rispetto_al_massimo: float, angolo: float, passo: float
) -> Petalo:
    raggio = RAGGIO * math.sqrt(rispetto_al_massimo)
    mezzo = passo / 2 - _STACCO
    x, y = punto(0, raggio + _ETICHETTA, angolo)
    lato = math.sin(angolo)
    ancora = "middle" if abs(lato) < 0.1 else ("start" if lato > 0 else "end")
    return Petalo(
        nome=nome,
        percento=round(quota * 100),
        # Attorno all'origine: il template sposta tutto con un `translate`.
        tracciato=spicchio(0, 0, raggio, angolo - mezzo, angolo + mezzo),
        x=round(x, 1),
        y=round(y, 1),
        ancora=ancora,
    )
