"""Giorno per giorno, l'attesa tipica e quella dei più sfortunati."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Sequence, Tuple

LARGHEZZA = 340
ALTEZZA = 150
_BORDO = 10


@dataclass(frozen=True)
class Giornata:
    giorno: date
    tipica: float
    lenta: float
    oltre: bool
    x: float
    y_tipica: float
    y_lenta: float


@dataclass(frozen=True)
class Tempi:
    giornate: List[Giornata]
    y_limite: float
    #: Quanto è larga la striscia da toccare per ogni giorno.
    striscia: float
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA


def tempi(giorni: Sequence[Tuple[date, float, float]], limite: float) -> Tempi:
    """``giorni`` porta la data, l'attesa tipica e quella lenta, in secondi.

    Il limite si vede sempre, anche quando i tempi gli stanno molto sotto.
    """
    massimo = max([limite * 1.25, *(lenta for _g, _t, lenta in giorni)])
    passo = (LARGHEZZA - 2 * _BORDO) / max(1, len(giorni) - 1)

    def y(secondi: float) -> float:
        return _BORDO + (1 - secondi / massimo) * (ALTEZZA - 2 * _BORDO)

    return Tempi(
        giornate=[
            Giornata(
                giorno=giorno,
                tipica=tipica,
                lenta=lenta,
                oltre=lenta > limite,
                x=_BORDO + i * passo,
                y_tipica=y(tipica),
                y_lenta=y(lenta),
            )
            for i, (giorno, tipica, lenta) in enumerate(giorni)
        ],
        y_limite=y(limite),
        striscia=min(passo, 40.0),
    )
