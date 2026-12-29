"""Una fila di bilie: poche prove, ciascuna col suo numero scritto sopra.

Mentre ci si allena, in coda ci sono anche le bilie vuote di quelle che
verranno. Più una bilia sta in alto, meglio è andata; la linea tratteggiata è il valore
di sempre. Le altezze si leggono fra la prova peggiore e la migliore, non da
zero: fra un 6 e un 8 la differenza deve vedersi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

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
    #: Dove andranno le prossime prove.
    vuote: List[Tuple[float, float]] = field(default_factory=list)
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA
    raggio: int = RAGGIO

    @property
    def filo(self) -> str:
        return " ".join(f"{p.x},{p.y}" for p in self.posate)


def biglie(
    bilie: Sequence[Bilia],
    riferimento: Optional[float] = None,
    *,
    posti: int = 0,
) -> Biglie:
    """Le ultime bilie, da sinistra a destra nell'ordine in cui sono arrivate.

    Con ``posti`` la fila è lunga almeno così, e in coda ne resta sempre uno
    vuoto: la serata non è finita.
    """
    ultime = list(bilie)[-(MASSIMO - 1 if posti else MASSIMO) :]
    quote = [b.quota for b in ultime]
    if riferimento is not None:
        quote.append(riferimento)
    meta = (max(quote) + min(quote)) / 2 if quote else 0.0
    corsa = max(max(quote) - min(quote), _CORSA_MINIMA) if quote else _CORSA_MINIMA

    def altezza(quota: float) -> float:
        return round(ALTEZZA / 2 - (quota - meta) / corsa * (ALTEZZA - 2 * _ARIA), 1)

    lunga = max(posti, len(ultime) + 1) if posti else len(ultime)
    passo = (_DESTRA - _SINISTRA) / max(lunga - 1, 1)
    sulla_linea = altezza(meta if riferimento is None else riferimento)
    return Biglie(
        posate=[
            BiliaPosata(x=round(_SINISTRA + n * passo, 1), y=altezza(b.quota), bilia=b)
            for n, b in enumerate(ultime)
        ],
        riferimento=None if riferimento is None else sulla_linea,
        vuote=[
            (round(_SINISTRA + n * passo, 1), sulla_linea)
            for n in range(len(ultime), lunga)
        ],
    )
