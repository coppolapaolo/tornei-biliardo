"""Un percorso a passi: la fascia si stringe dove le persone si perdono."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

LARGHEZZA = 340
ALTEZZA = 100
_MEZZA = 46.0
#: La parte di ogni passo in cui la fascia resta dritta.
_DRITTO = 0.62


@dataclass(frozen=True)
class Imbuto:
    quanti: List[int]
    tracciato: str
    #: Dove si perdono più persone: il passo **a cui** non arrivano.
    salto: Optional[int]
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA

    @property
    def persi_al_salto(self) -> int:
        return (
            self.quanti[self.salto - 1] - self.quanti[self.salto] if self.salto else 0
        )


def imbuto(quanti: Sequence[int]) -> Imbuto:
    """``quanti`` arrivano a ogni passo, dal primo: non crescono mai."""
    persi = [prima - dopo for prima, dopo in zip(quanti, quanti[1:])]
    peggiore = max(persi, default=0)
    return Imbuto(
        quanti=list(quanti),
        tracciato=_tracciato(quanti) if quanti[0] else "",
        salto=persi.index(peggiore) + 1 if peggiore else None,
    )


def _tracciato(quanti: Sequence[int]) -> str:
    passo = LARGHEZZA / len(quanti)
    sopra, sotto = [], []
    for i, n in enumerate(quanti):
        mezza = n / quanti[0] * _MEZZA
        fine = LARGHEZZA if i == len(quanti) - 1 else (i + _DRITTO) * passo
        for x in (i * passo, fine):
            sopra.append(f"{x:.1f} {ALTEZZA / 2 - mezza:.1f}")
            sotto.append(f"{x:.1f} {ALTEZZA / 2 + mezza:.1f}")
    return f"M{'L'.join(sopra + sotto[::-1])}Z"
