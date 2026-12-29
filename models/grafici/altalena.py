"""L'altalena di un testa a testa: sopra la linea sei avanti tu, sotto l'altro.

Un nodo per fatto, in fila: una partita fra due rivali, o un triangolo di una
partita. Le coordinate sono percentuali del riquadro, come in `linea.py`: il
tracciato si stira con la card, i nodi e le scritte no.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate
from typing import List, Optional, Sequence, Tuple

from models.grafici.tempo import strisce

#: Un passo: +1, -1 o 0, e la frase che lo racconta.
Passo = Tuple[int, str]

#: Oltre questi i nodi si toccherebbero sul telefono: resta il filo, e ogni
#: nodo compare quando lo si tocca.
NODI_SEPARATI = 40
#: Sotto tre di scarto la scala non si allarga: una vittoria sola non deve
#: sembrare una fuga.
_SCARTO_MINIMO = 3
#: Aria sopra e sotto, dove stanno le scritte.
_ARIA = 16.0
_BORDO = 4.0
_META = 50.0


@dataclass(frozen=True)
class Nodo:
    x: float
    y: float
    verso: int
    testo: str
    #: La striscia da toccare per leggere il nodo: da qui, larga tanto.
    inizio: float
    larghezza: float


@dataclass(frozen=True)
class Altalena:
    nodi: List[Nodo]
    saldo: int

    @property
    def tracciato(self) -> str:
        punti = [(_BORDO, _META), *((nodo.x, nodo.y) for nodo in self.nodi)]
        return " ".join(f"{x:.2f},{y:.2f}" for x, y in punti)

    @property
    def fitta(self) -> bool:
        return len(self.nodi) > NODI_SEPARATI


def altalena(passi: Sequence[Passo]) -> Optional[Altalena]:
    """L'altalena di questi passi, dal più vecchio; ``None`` se non ce ne sono."""
    if not passi:
        return None
    saldi = list(accumulate(verso for verso, _testo in passi))
    scala = max(_SCARTO_MINIMO, *(abs(saldo) for saldo in saldi))
    passo = (100 - 2 * _BORDO) / len(passi)
    xs = [_BORDO + numero * passo for numero in range(1, len(passi) + 1)]
    return Altalena(
        nodi=[
            Nodo(
                x=x,
                y=_META - saldo / scala * (_META - _ARIA),
                verso=verso,
                testo=testo,
                inizio=inizio,
                larghezza=larghezza,
            )
            for x, saldo, (verso, testo), (inizio, larghezza) in zip(
                xs, saldi, passi, strisce(xs)
            )
        ],
        saldo=saldi[-1],
    )
