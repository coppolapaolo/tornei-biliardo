"""Le ultime serate su un quadrante: un arco per serata, da quando comincia a
quando finisce, la più recente all'esterno.

Le ore sono minuti dalla mezzanotte del giorno della serata: l'una di notte è
25 volte 60, così una serata che scavalca la mezzanotte resta un arco solo.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from models.grafici.polare import GIRO, arco, punto

LARGHEZZA = 340
CENTRO = LARGHEZZA / 2
#: Il quadrante è aperto in basso di un quarto di giro.
_APERTURA = GIRO * 3 / 4
_DENTRO = 66.0
_FUORI = 150.0
_ETICHETTE = 163.0
#: Con poche serate gli archi non diventano fasce.
_MIN_CORSIE = 5
#: Il quadrante copre almeno queste ore, per non far sembrare lunga una serata
#: di due.
_MIN_ORE = 6
_MAX_ETICHETTE = 9

#: Inizio e fine, in minuti dalla mezzanotte.
Orario = Tuple[int, int]


@dataclass(frozen=True)
class ArcoSerata:
    tracciato: str
    raggio: float


@dataclass(frozen=True)
class QuadranteSerate:
    archi: List[ArcoSerata]
    #: Estremi del segno di ogni ora, dove scriverla, e l'ora.
    ore: List[Tuple[str, float, float, int]]
    #: Quanto è larga la corsia di una serata: è anche il bersaglio da toccare.
    corsia: float
    larghezza: int = LARGHEZZA
    altezza: int = 290
    centro: float = CENTRO


def quadrante_serate(orari: Sequence[Orario]) -> Optional[QuadranteSerate]:
    if not orari:
        return None
    prima = min(inizio for inizio, _fine in orari) // 60
    ultima = math.ceil(max(fine for _inizio, fine in orari) / 60)
    ultima = max(ultima, prima + _MIN_ORE)
    durata = ultima - prima
    corsia = (_FUORI - _DENTRO) / max(_MIN_CORSIE, len(orari))

    def angolo(minuti: float) -> float:
        return (minuti / 60 - prima) / durata * _APERTURA - _APERTURA / 2

    archi = []
    for indice, (inizio, fine) in enumerate(orari):
        raggio = _DENTRO + (indice + 0.5) * corsia
        archi.append(
            ArcoSerata(arco(CENTRO, raggio, angolo(inizio), angolo(fine)), raggio)
        )
    salto = math.ceil((durata + 1) / _MAX_ETICHETTE)
    return QuadranteSerate(
        archi=archi,
        ore=[_ora(ora, angolo(ora * 60)) for ora in range(prima, ultima + 1, salto)],
        corsia=corsia,
    )


def _ora(ora: int, angolo: float) -> Tuple[str, float, float, int]:
    (x0, y0), (x1, y1) = (punto(CENTRO, r, angolo) for r in (_DENTRO - 4, _FUORI))
    x, y = punto(CENTRO, _ETICHETTE, angolo)
    return f"M{x0:.1f} {y0:.1f}L{x1:.1f} {y1:.1f}", x, y, ora % 24
