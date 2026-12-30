"""Un anno, una fila per cosa e un punto per settimana: più giorni, più grande."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Collection, List, Sequence, Tuple

SETTIMANE = 52
LARGHEZZA = 340
_MARGINE = 8.0
_FILA = 36.0
_LINEA = 26.0
_RAGGIO = 2.4
_FONDO = 18.0


@dataclass(frozen=True)
class Punto:
    dal: date
    giorni: int
    x: float
    raggio: float


@dataclass(frozen=True)
class Fila:
    cosa: Any
    y: float
    punti: List[Punto]


@dataclass(frozen=True)
class FileDiPunti:
    file: List[Fila]
    altezza: float
    larghezza: int = LARGHEZZA


def file_di_punti(
    cose: Sequence[Tuple[Any, Collection[date]]], oggi: date
) -> FileDiPunti:
    """Le file nell'ordine dato; i giorni più vecchi di un anno restano fuori."""
    return FileDiPunti(
        file=[
            Fila(cosa, i * _FILA + _LINEA, _punti(giorni, oggi))
            for i, (cosa, giorni) in enumerate(cose)
        ],
        altezza=len(cose) * _FILA + _FONDO,
    )


def _punti(giorni: Collection[date], oggi: date) -> List[Punto]:
    per_settimana: dict[int, set[date]] = {}
    for giorno in giorni:
        fa = (oggi - giorno).days // 7
        if 0 <= fa < SETTIMANE:
            per_settimana.setdefault(fa, set()).add(giorno)
    passo = (LARGHEZZA - 2 * _MARGINE) / (SETTIMANE - 1)
    return [
        Punto(
            dal=oggi - timedelta(days=fa * 7 + 6),
            giorni=len(quali),
            x=LARGHEZZA - _MARGINE - fa * passo,
            raggio=_RAGGIO + min(len(quali), 4),
        )
        for fa, quali in sorted(per_settimana.items(), reverse=True)
    ]
