"""Due ventagli aperti dalla stessa bilia: come va da una parte e dall'altra.

L'**area** colorata è la quota, come nei petali della rosa: il raggio cresce
con la radice del valore. Il contorno tratteggiato è il cento per cento.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Tuple

from models.grafici.polare import punto, spicchio

LARGHEZZA = 320
ALTEZZA = 196
#: La bilia da cui partono i due ventagli.
CENTRO = (LARGHEZZA / 2, 48.0)
RAGGIO = 130.0
#: Il ventaglio di destra, in frazioni di mezzo giro dall'alto. L'altro è lo
#: stesso allo specchio.
_DA, _A = 0.58 * math.pi, 0.93 * math.pi
#: Sotto questa quota la cifra non sta dentro lo spicchio: va subito fuori.
_QUOTA_CHE_CONTIENE = 30


@dataclass(frozen=True)
class Lato:
    nome: str
    quota: int
    #: Il più basso dei due.
    debole: bool
    contorno: str
    pieno: str
    x: float
    y: float
    cifra_dentro: bool


@dataclass(frozen=True)
class Ventaglio:
    sinistra: Lato
    destra: Lato
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA
    centro: Tuple[float, float] = CENTRO

    @property
    def lati(self) -> List[Lato]:
        return [self.sinistra, self.destra]


def ventaglio(sinistra: Tuple[str, int], destra: Tuple[str, int]) -> Ventaglio:
    """I due lati, ciascuno col suo nome e la sua quota da 0 a 100."""
    return Ventaglio(
        sinistra=_lato(*sinistra, contro=destra[1], da=-_A, a=-_DA),
        destra=_lato(*destra, contro=sinistra[1], da=_DA, a=_A),
    )


def _lato(nome: str, quota: int, *, contro: int, da: float, a: float) -> Lato:
    raggio = RAGGIO * math.sqrt(quota / 100)
    dentro = quota >= _QUOTA_CHE_CONTIENE
    x, y = punto(0, raggio * 0.64 if dentro else raggio + 20, (da + a) / 2)
    return Lato(
        nome=nome,
        quota=quota,
        debole=quota < contro,
        # Attorno all'origine: il template sposta tutto con un `translate`.
        contorno=spicchio(0, 0, RAGGIO, da, a),
        pieno=spicchio(0, 0, raggio, da, a),
        x=round(x, 1),
        y=round(y, 1),
        cifra_dentro=dentro,
    )
