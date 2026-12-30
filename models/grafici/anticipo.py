"""I giorni che precedono un fatto, dal più lontano al giorno stesso: una
bilia per giorno, grande quante persone si sono mosse quel giorno.

È l'**area** a dire il numero, come nei petali: col raggio il doppio
sembrerebbe il quadruplo.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Mapping, Optional

LARGHEZZA = 340
#: L'ultimo posto raccoglie anche chi si è mosso prima.
GIORNI = 14
_BORDO = 22.0
_RAGGIO = 21.0
#: Un giorno con una persona sola si deve vedere.
_RAGGIO_MINIMO = 2.5


@dataclass(frozen=True)
class GiornoPrima:
    #: Quanti giorni prima; `GIORNI` vuol dire «due settimane o più».
    giorni: int
    quanti: int
    x: float
    raggio: float


@dataclass(frozen=True)
class Anticipo:
    posti: List[GiornoPrima]
    passo: float
    larghezza: int = LARGHEZZA
    altezza: int = 88
    linea: float = 40.0


def anticipo(quanti: Mapping[int, int]) -> Optional[Anticipo]:
    """Da «quante persone, tanti giorni prima»; ``None`` se non c'è nessuno."""
    raccolti = {giorni: 0 for giorni in range(GIORNI + 1)}
    for giorni, persone in quanti.items():
        raccolti[min(max(giorni, 0), GIORNI)] += persone
    massimo = max(raccolti.values())
    if not massimo:
        return None
    passo = (LARGHEZZA - 2 * _BORDO) / GIORNI
    return Anticipo(
        posti=[
            GiornoPrima(
                giorni=giorni,
                quanti=persone,
                x=LARGHEZZA - _BORDO - giorni * passo,
                raggio=(
                    max(_RAGGIO_MINIMO, math.sqrt(persone / massimo) * _RAGGIO)
                    if persone
                    else 0.0
                ),
            )
            for giorni, persone in sorted(raccolti.items(), reverse=True)
        ],
        passo=passo,
    )
