"""Le ventiquattro ore di una giornata, attorno a un quadrante.

La mezzanotte sta in alto. Sotto c'è la giornata solita, sopra quella di oggi:
si vede a colpo d'occhio se a quest'ora c'è più o meno gente del normale.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Mapping, Tuple

from models.grafici.polare import GIRO, punto, spicchio

LATO = 320
CENTRO = LATO / 2
_DENTRO = 48.0
_FUORI = 128.0
_ETICHETTE = 144.0
_ORA = GIRO / 24


@dataclass(frozen=True)
class Ora:
    """Un'ora: i suoi due numeri, e i tracciati da disegnare."""

    ora: int
    oggi: int
    solito: float
    #: Vuoti dove il numero è zero.
    tratto_oggi: str
    tratto_solito: str
    #: Tutto lo spicchio, trasparente: si tocca questo.
    bersaglio: str


@dataclass(frozen=True)
class Orologio:
    ore: List[Ora]
    #: Dove scrivere le ore 0, 6, 12 e 18.
    etichette: List[Tuple[float, float, int]]
    lato: int = LATO
    centro: float = CENTRO
    raggio: float = _DENTRO


def orologio(oggi: Mapping[int, int], solito: Mapping[int, float]) -> Orologio:
    """Il quadrante di una giornata, dai numeri di ogni ora."""
    massimo = max([1, *oggi.values(), *solito.values()])
    return Orologio(
        ore=[
            Ora(
                ora=ora,
                oggi=oggi.get(ora, 0),
                solito=solito.get(ora, 0.0),
                tratto_oggi=_tratto(ora, oggi.get(ora, 0) / massimo, 0.18),
                tratto_solito=_tratto(ora, solito.get(ora, 0.0) / massimo, 0.06),
                bersaglio=spicchio(
                    CENTRO, _DENTRO, _FUORI, ora * _ORA, (ora + 1) * _ORA
                ),
            )
            for ora in range(24)
        ],
        etichette=[
            (*punto(CENTRO, _ETICHETTE, ora * _ORA), ora) for ora in (0, 6, 12, 18)
        ],
    )


def _tratto(ora: int, quota: float, margine: float) -> str:
    if not quota:
        return ""
    fuori = _DENTRO + (_FUORI - _DENTRO) * quota
    da, a = (ora + margine) * _ORA, (ora + 1 - margine) * _ORA
    return spicchio(CENTRO, _DENTRO, fuori, da, a)
