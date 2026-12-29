"""Gli avversari attorno a chi legge: vicini se avete giocato da poco.

La distanza dal centro è il tempo passato, la grandezza quante partite. Gli
angoli non dicono niente: servono a non coprirsi.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import chain, zip_longest
from typing import List, Sequence, Tuple

from models.grafici.polare import GIRO, punto

LATO = 340.0
CENTRO = LATO / 2
#: La bilia più vicina non tocca il centro, la più lontana resta nel disegno
#: con il suo nome.
RAGGIO_MINIMO = 54.0
RAGGIO_MASSIMO = 140.0
#: Oltre sei mesi si è lontani e basta.
GIORNI_LONTANO = 180
#: In alto passano i nomi dei cerchi: lì non si mettono bilie.
_SPICCHIO_LIBERO = GIRO / 7
_BILIA_MINIMA = 14.0
_BILIA_MASSIMA = 22.0


@dataclass(frozen=True)
class Bilia:
    x: float
    y: float
    raggio: float


@dataclass(frozen=True)
class Cerchio:
    giorni: int
    raggio: float


@dataclass(frozen=True)
class Rivali:
    #: Nell'ordine in cui sono arrivati i fatti.
    bilie: List[Bilia]
    cerchi: List[Cerchio]
    lato: float = LATO
    centro: float = CENTRO


def distanza(giorni: int) -> float:
    """La radice allarga i giorni vicini, dove una settimana fa differenza."""
    quota = math.sqrt(min(max(giorni, 0), GIORNI_LONTANO) / GIORNI_LONTANO)
    return RAGGIO_MINIMO + quota * (RAGGIO_MASSIMO - RAGGIO_MINIMO)


def rivali(fatti: Sequence[Tuple[int, int]]) -> Rivali:
    """Una bilia per avversario, da ``(giorni passati, partite giocate)``."""
    piu_giocate = max((partite for _giorni, partite in fatti), default=1)
    bilie = {}
    for posto, indice in enumerate(_alternati(fatti)):
        giorni, partite = fatti[indice]
        x, y = punto(CENTRO, distanza(giorni), _angolo(posto, len(fatti)))
        bilie[indice] = Bilia(
            x=x,
            y=y,
            raggio=_BILIA_MINIMA
            + math.sqrt(partite / piu_giocate) * (_BILIA_MASSIMA - _BILIA_MINIMA),
        )
    return Rivali(
        bilie=[bilie[indice] for indice in range(len(fatti))],
        cerchi=[Cerchio(giorni, distanza(giorni)) for giorni in (7, 30, 90)],
    )


def _alternati(fatti: Sequence[Tuple[int, int]]) -> List[int]:
    """Gli indici con vicini e lontani alternati, così i nomi hanno spazio."""
    per_distanza = sorted(range(len(fatti)), key=lambda i: fatti[i][0])
    meta = (len(fatti) + 1) // 2
    coppie = zip_longest(per_distanza[:meta], per_distanza[meta:])
    return [i for i in chain.from_iterable(coppie) if i is not None]


def _angolo(posto: int, quanti: int) -> float:
    if quanti == 1:
        return GIRO / 4
    return _SPICCHIO_LIBERO / 2 + (GIRO - _SPICCHIO_LIBERO) * (posto + 0.5) / quanti
