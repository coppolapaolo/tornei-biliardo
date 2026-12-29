"""Le ultime volte, un punto per volta, e il tratteggio da superare se c'è.

Il fondoscala si stringe intorno ai valori e alla soglia: qui non conta quanto
si vale in assoluto, conta se si sta sopra e da che parte si va.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

LARGHEZZA = 300
ALTEZZA = 64
_BORDO_X = 6.0
_BORDO_Y = 9.0
#: Con due volte la linea è una retta, e una retta non è un andamento.
MIN_VOLTE = 3


@dataclass(frozen=True)
class LineaDiSoglia:
    punti: List[Tuple[float, float]]
    soglia_y: Optional[float]
    sopra: bool
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA

    @property
    def tratto(self) -> str:
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in self.punti)

    @property
    def ultimo(self) -> Tuple[float, float]:
        return self.punti[-1]


def linea_di_soglia(
    quote: Sequence[float], soglia: Optional[float]
) -> Optional[LineaDiSoglia]:
    """Le quote dalla più vecchia alla più recente; ``None`` se sono poche."""
    if len(quote) < MIN_VOLTE:
        return None
    livelli = [*quote] if soglia is None else [*quote, soglia]
    basso, alto = min(livelli), max(livelli)
    campo = (alto - basso) or 1.0
    passo = (LARGHEZZA - 2 * _BORDO_X) / (len(quote) - 1)

    def y(quota: float) -> float:
        return _BORDO_Y + (alto - quota) / campo * (ALTEZZA - 2 * _BORDO_Y)

    return LineaDiSoglia(
        punti=[(_BORDO_X + i * passo, y(quota)) for i, quota in enumerate(quote)],
        soglia_y=None if soglia is None else y(soglia),
        sopra=soglia is not None and quote[-1] >= soglia,
    )
