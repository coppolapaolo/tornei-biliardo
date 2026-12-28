"""Una fila di bilie: poche prove, ciascuna col suo numero scritto sopra.

Più una bilia sta in alto, meglio è andata; la linea tratteggiata è il valore
di sempre. Le altezze si leggono fra la prova peggiore e la migliore, non da
zero: fra un 6 e un 8 la differenza deve vedersi.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

LARGHEZZA = 320
ALTEZZA = 132
#: Oltre, le bilie si toccherebbero.
MASSIMO = 8
RAGGIO = 14
_SINISTRA = 18.0
#: A destra resta il posto per il nome della linea.
_DESTRA = 236.0
_ARIA = 22.0
#: Uno scarto più piccolo di così non riempie l'altezza: sembrerebbe enorme.
_CORSA_MINIMA = 0.3


@dataclass(frozen=True)
class Bilia:
    """Una prova: che cosa c'è scritto sopra e a che quota sta, da 0 a 1."""

    scritta: str
    quota: float
    oro: bool = False


@dataclass(frozen=True)
class BiliaPosata:
    x: float
    y: float
    bilia: Bilia


@dataclass(frozen=True)
class Biglie:
    posate: List[BiliaPosata]
    #: L'altezza del valore di sempre, se c'è.
    riferimento: Optional[float]
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA
    raggio: int = RAGGIO

    @property
    def filo(self) -> str:
        return " ".join(f"{p.x},{p.y}" for p in self.posate)


def biglie(bilie: Sequence[Bilia], riferimento: Optional[float] = None) -> Biglie:
    """Le ultime bilie, da sinistra a destra nell'ordine in cui sono arrivate."""
    ultime = list(bilie)[-MASSIMO:]
    quote = [b.quota for b in ultime]
    if riferimento is not None:
        quote.append(riferimento)
    meta = (max(quote) + min(quote)) / 2 if quote else 0.0
    corsa = max(max(quote) - min(quote), _CORSA_MINIMA) if quote else _CORSA_MINIMA

    def altezza(quota: float) -> float:
        return round(ALTEZZA / 2 - (quota - meta) / corsa * (ALTEZZA - 2 * _ARIA), 1)

    passo = (_DESTRA - _SINISTRA) / max(len(ultime) - 1, 1)
    return Biglie(
        posate=[
            BiliaPosata(x=round(_SINISTRA + n * passo, 1), y=altezza(b.quota), bilia=b)
            for n, b in enumerate(ultime)
        ],
        riferimento=None if riferimento is None else altezza(riferimento),
    )
