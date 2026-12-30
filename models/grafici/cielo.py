"""Ogni persona un punto: a destra chi si è visto da poco, in alto chi c'è spesso.

L'asse dei giorni è una radice: le ultime settimane, dove si decide se qualcuno
resta, prendono più spazio dei mesi lontani.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterator, List, Sequence, Tuple

LARGHEZZA = 340
ALTEZZA = 270
_MARGINE = 12.0
#: Più indietro di così si sta tutti sul bordo sinistro.
_GIORNI = 120
RAGGIO = 5.0
#: Un poco meno di due raggi: due punti vicini si toccano, non si coprono.
_DISTANZA = 9.0
#: Quanti posti si provano prima di accettare una sovrapposizione.
_POSTI = 400


@dataclass(frozen=True)
class Stella:
    user_id: int
    nome: str
    #: Il gruppo a cui appartiene: ne decide il colore.
    tono: str
    giorni_fa: int
    #: Da 0 a 1.
    quota: float


@dataclass(frozen=True)
class Punto:
    stella: Stella
    x: float
    y: float


@dataclass(frozen=True)
class Cielo:
    punti: List[Punto]
    #: Le righe verticali: ascissa e quanti giorni fa.
    tacche: List[Tuple[float, int]]
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA
    raggio: float = RAGGIO


def cielo(stelle: Sequence[Stella], tacche: Sequence[int] = ()) -> Cielo:
    """I punti, spostati quanto basta perché ognuno si veda."""
    punti: List[Punto] = []
    for stella in stelle:
        x, y = _posto_libero(_x(stella.giorni_fa), _y(stella.quota), punti)
        punti.append(Punto(stella, x, y))
    return Cielo(punti=punti, tacche=[(_x(giorni), giorni) for giorni in tacche])


def _x(giorni_fa: int) -> float:
    quota = math.sqrt(min(max(giorni_fa, 0), _GIORNI) / _GIORNI)
    return LARGHEZZA - _MARGINE - quota * (LARGHEZZA - 2 * _MARGINE)


def _y(quota: float) -> float:
    return ALTEZZA - _MARGINE - quota * (ALTEZZA - 2 * _MARGINE)


def _posto_libero(x: float, y: float, prima: Sequence[Punto]) -> Tuple[float, float]:
    for a, b in _attorno(x, y):
        if all(math.hypot(a - p.x, b - p.y) >= _DISTANZA for p in prima):
            return a, b
    return x, y


def _attorno(x: float, y: float) -> Iterator[Tuple[float, float]]:
    """I posti dal più vicino, a girasole, senza uscire dal riquadro."""
    for n in range(_POSTI):
        raggio, angolo = _DISTANZA * 0.6 * math.sqrt(n), n * 2.399963
        a, b = x + raggio * math.cos(angolo), y + raggio * math.sin(angolo)
        if RAGGIO < a < LARGHEZZA - RAGGIO and RAGGIO < b < ALTEZZA - RAGGIO:
            yield a, b
