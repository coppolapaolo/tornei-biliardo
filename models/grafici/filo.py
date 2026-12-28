"""Il filo di un testa a testa: sale quando vinci, scende quando perdi."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate
from typing import Sequence, Tuple

LARGHEZZA = 104.0
ALTEZZA = 44.0
_BORDO = 6.0
#: Sotto tre di scarto la scala non si allarga: una vittoria sola non deve
#: sembrare una fuga.
_SCARTO_MINIMO = 3


@dataclass(frozen=True)
class Filo:
    tracciato: str
    fine: Tuple[float, float]
    saldo: int
    larghezza: float = LARGHEZZA
    altezza: float = ALTEZZA


def filo(passi: Sequence[int]) -> Filo:
    """Il filo di una serie di +1, -1 e 0, dal più vecchio."""
    saldi = list(accumulate(passi, initial=0))
    scala = max(_SCARTO_MINIMO, *(abs(saldo) for saldo in saldi))
    mezzo = ALTEZZA / 2
    passo = (LARGHEZZA - 2 * _BORDO) / max(1, len(saldi) - 1)
    punti = [
        (_BORDO + indice * passo, mezzo - saldo / scala * (mezzo - _BORDO))
        for indice, saldo in enumerate(saldi)
    ]
    return Filo(
        tracciato=" ".join(f"{x:.1f},{y:.1f}" for x, y in punti),
        fine=punti[-1],
        saldo=saldi[-1],
    )
