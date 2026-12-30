"""Un periodo e quello di prima, uno sopra l'altro sulla stessa scala.

Le ordinate partono da zero: sono conteggi, e un taglio in basso farebbe
sembrare enorme una differenza di due.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence

from models.grafici.tempo import Mese, equidistanti, mesi, strisce

#: Quanto spazio resta sopra il valore più alto, in percentuale.
_MARGINE = 10.0


@dataclass(frozen=True)
class Passo:
    """Un punto della linea, e la striscia da toccare per leggerlo."""

    dal: date
    valore: int
    prima: Optional[int]
    x: float
    y: float
    inizio: float
    larghezza: float


@dataclass(frozen=True)
class DueLinee:
    passi: List[Passo]
    tracciato: str
    area: str
    #: Vuoto se non c'è un periodo prima da confrontare.
    tracciato_prima: str
    mesi: List[Mese]


def due_linee(
    giorni: Sequence[date], valori: Sequence[int], prima: Optional[Sequence[int]]
) -> DueLinee:
    """Le due linee: un valore per giorno, e altrettanti del periodo prima."""
    massimo = max([1, *valori, *(prima or ())])
    xs = equidistanti(len(giorni))
    ys = [_altezza(v, massimo) for v in valori]
    tracciato = _punti(xs, ys)
    return DueLinee(
        passi=[
            Passo(
                dal=giorno,
                valore=valori[i],
                prima=prima[i] if prima else None,
                x=xs[i],
                y=ys[i],
                inizio=inizio,
                larghezza=larghezza,
            )
            for i, (giorno, (inizio, larghezza)) in enumerate(zip(giorni, strisce(xs)))
        ],
        tracciato=tracciato,
        area=f"{xs[0]:.2f},100 {tracciato} {xs[-1]:.2f},100",
        tracciato_prima=(
            _punti(xs, [_altezza(v, massimo) for v in prima]) if prima else ""
        ),
        mesi=mesi(giorni[0], giorni[-1]),
    )


def _altezza(valore: int, massimo: int) -> float:
    return 100 - valore / massimo * (100 - _MARGINE)


def _punti(xs: Sequence[float], ys: Sequence[float]) -> str:
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in zip(xs, ys))
