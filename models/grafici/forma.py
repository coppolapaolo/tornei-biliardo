"""La forma: le ultime volte come un filo di punti, piccolo da stare in una card.

Si guarda, non si legge: dice se si sale, se si scende o se è sempre uguale.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

ALTEZZA = 26
RAGGIO = 3.4
PASSO = 13
_BORDO = 5.0


@dataclass(frozen=True)
class Forma:
    punti: Tuple[Tuple[float, float], ...]
    #: Se l'ultima volta è anche la migliore di sempre.
    record: bool
    larghezza: float
    altezza: int = ALTEZZA
    raggio: float = RAGGIO

    @property
    def tracciato(self) -> str:
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in self.punti)


def forma(quote: Sequence[float], *, record: bool = False) -> Optional[Forma]:
    """Le quote, da 0 a 1, dalla più vecchia alla più recente."""
    if not quote:
        return None
    return Forma(
        punti=tuple(
            (_BORDO + n * PASSO, ALTEZZA - _BORDO - quota * (ALTEZZA - 2 * _BORDO))
            for n, quota in enumerate(quote)
        ),
        record=record,
        larghezza=2 * _BORDO + (len(quote) - 1) * PASSO,
    )
