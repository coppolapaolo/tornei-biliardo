"""Le ultime volte contro una soglia: una linea, e il tratteggio da superare.

Il fondoscala si stringe intorno ai valori e alla soglia: qui non conta quanto
si vale in assoluto, conta se si sta sopra e da che parte si va.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

LARGHEZZA = 300
ALTEZZA = 64
_BORDO_X = 6.0
_BORDO_Y = 9.0
#: Con due volte la linea è una retta, e una retta non è un andamento.
MIN_VOLTE = 3


@dataclass(frozen=True)
class LineaDiSoglia:
    tratto: str
    soglia_y: float
    ultimo: Tuple[float, float]
    sopra: bool
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA


def linea_di_soglia(quote: Sequence[float], soglia: float) -> Optional[LineaDiSoglia]:
    """Le quote dalla più vecchia alla più recente; ``None`` se sono poche."""
    if len(quote) < MIN_VOLTE:
        return None
    basso, alto = min(*quote, soglia), max(*quote, soglia)
    campo = (alto - basso) or 1.0
    passo = (LARGHEZZA - 2 * _BORDO_X) / (len(quote) - 1)

    def y(quota: float) -> float:
        return _BORDO_Y + (alto - quota) / campo * (ALTEZZA - 2 * _BORDO_Y)

    punti = [(_BORDO_X + i * passo, y(quota)) for i, quota in enumerate(quote)]
    return LineaDiSoglia(
        tratto=" ".join(f"{px:.1f},{py:.1f}" for px, py in punti),
        soglia_y=y(soglia),
        ultimo=punti[-1],
        sopra=quote[-1] >= soglia,
    )
