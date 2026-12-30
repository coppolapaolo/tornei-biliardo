"""Una bilia per persona, impilate in colonna: una colonna per fatto.

Chi è già venuto sta in basso, chi viene per la prima volta in cima: così si
vede subito quanto di ogni colonna è gente nuova.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence, Tuple

LARGHEZZA = 340
#: Le colonne non superano quest'altezza: con molte persone le bilie si
#: affiancano e si rimpiccioliscono, invece di allungare la pagina.
ALTEZZA_PIENA = 190.0
RAGGIO_MASSIMO = 6.2
_ARIA = 0.8
_FRA_LE_COLONNE = 4.0
_SCRITTE = 20.0


@dataclass(frozen=True)
class Pila:
    """Un fatto: quando, quante persone già viste, quante nuove."""

    giorno: date
    gia_viste: int
    nuove: int
    testo: str

    @property
    def tutte(self) -> int:
        return self.gia_viste + self.nuove


@dataclass(frozen=True)
class Colonna:
    pila: Pila
    #: Il centro di ogni bilia, dal basso; le prime `gia_viste` sono le note.
    bilie: List[Tuple[float, float]]
    x: float
    #: Il mese da scrivere sotto: solo quando cambia.
    mese: Optional[date]


@dataclass(frozen=True)
class Colonne:
    colonne: List[Colonna]
    raggio: float
    passo: float
    altezza: float
    larghezza: int = LARGHEZZA


def colonne(pile: Sequence[Pila]) -> Optional[Colonne]:
    """Le colonne di queste pile, in ordine di giorno, o ``None`` senza pile."""
    if not pile:
        return None
    passo = LARGHEZZA / len(pile)
    massimo = max(1, *(p.tutte for p in pile))
    affiancate, raggio = _misura(massimo, passo - _FRA_LE_COLONNE)
    cella = 2 * (raggio + _ARIA)
    base = math.ceil(massimo / affiancate) * cella
    disegnate: List[Colonna] = []
    mese_prima = None
    for indice, pila in enumerate(pile):
        centro = passo * (indice + 0.5)
        sinistra = centro - (affiancate - 1) * cella / 2
        mese = (pila.giorno.year, pila.giorno.month)
        disegnate.append(
            Colonna(
                pila=pila,
                bilie=[
                    (
                        sinistra + n % affiancate * cella,
                        base - cella * (n // affiancate + 0.5),
                    )
                    for n in range(pila.tutte)
                ],
                x=centro,
                mese=pila.giorno if mese != mese_prima else None,
            )
        )
        mese_prima = mese
    return Colonne(disegnate, raggio, passo, base + _SCRITTE)


def _misura(massimo: int, larga: float) -> Tuple[int, float]:
    """Quante bilie affiancare, e quanto grandi, perché la pila ci stia."""
    affiancate = 1
    while True:
        raggio = min(RAGGIO_MASSIMO, larga / affiancate / 2 - _ARIA)
        if math.ceil(massimo / affiancate) * 2 * (raggio + _ARIA) <= ALTEZZA_PIENA:
            return affiancate, raggio
        affiancate += 1
