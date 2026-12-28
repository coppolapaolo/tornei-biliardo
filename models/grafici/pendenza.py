"""Due valori su cento e il tratto che li unisce: quanto è ripida la salita."""

from __future__ import annotations

from dataclasses import dataclass

LARGHEZZA = 104
ALTEZZA = 48
_MARGINE = 8
_CORSA = ALTEZZA - 2 * _MARGINE


@dataclass(frozen=True)
class Pendenza:
    da: float
    a: float
    x_da: int = _MARGINE
    x_a: int = LARGHEZZA - _MARGINE
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA


def pendenza(prima: float, adesso: float) -> Pendenza:
    return Pendenza(da=_y(prima), a=_y(adesso))


def _y(valore: float) -> float:
    return ALTEZZA - _MARGINE - max(0.0, min(valore, 100.0)) / 100 * _CORSA
