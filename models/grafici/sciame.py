"""Una bilia per ogni fatto, impilate sopra e sotto una linea.

In orizzontale una misura con lo zero al centro, in verticale due esiti: chi
sta sopra e chi sta sotto. Si vedono insieme quanti sono e dove stanno.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import List, Sequence, Tuple

LARGHEZZA = 340.0
#: Dalle bilie più grandi alle più piccole: si prende la prima misura con cui
#: nessuna pila supera `PILA_MASSIMA`.
COLONNE = (37, 49, 61, 73)
PILA_MASSIMA = 120.0
#: Aria fra la linea e la prima bilia.
_STACCO = 3.0
#: Spazio per la scritta sopra le pile.
_TESTATA = 16.0
_MINIMO = 2


@dataclass(frozen=True)
class Fatto:
    misura: float
    sopra: bool
    testo: str = ""


@dataclass(frozen=True)
class Bilia:
    x: float
    y: float
    fatto: Fatto


@dataclass(frozen=True)
class Sciame:
    bilie: List[Bilia]
    altezza: float
    linea: float
    #: La fascia centrale: da dove comincia e quanto è larga.
    fascia: Tuple[float, float]
    raggio: float
    larghezza: float = LARGHEZZA


def sciame(fatti: Sequence[Fatto], estremo: float, soglia: float) -> Sciame:
    """Le bilie di ``fatti``. Oltre ``estremo`` stanno sull'ultima colonna.

    ``soglia`` è la mezza larghezza della fascia centrale.
    """
    colonne = _quante_colonne(fatti, estremo)
    passo = LARGHEZZA / colonne
    pile = _pile(fatti, estremo, colonne)

    def altezza_pila(sopra: bool) -> float:
        alte = [quante for (_, lato), quante in pile.items() if lato is sopra]
        return max([_MINIMO, *alte]) * passo + _STACCO

    linea = _TESTATA + altezza_pila(True)
    bilie: List[Bilia] = []
    occupati: Counter = Counter()
    for fatto in fatti:
        colonna = _colonna(fatto.misura, estremo, colonne)
        distanza = _STACCO + (occupati[colonna, fatto.sopra] + 0.5) * passo
        occupati[colonna, fatto.sopra] += 1
        bilie.append(
            Bilia(
                x=(colonna + 0.5) * passo,
                y=linea - distanza if fatto.sopra else linea + distanza,
                fatto=fatto,
            )
        )
    mezza = soglia / estremo * LARGHEZZA / 2
    return Sciame(
        bilie=bilie,
        altezza=linea + altezza_pila(False) + _TESTATA,
        linea=linea,
        fascia=(LARGHEZZA / 2 - mezza, mezza * 2),
        raggio=passo / 2 - 0.6,
    )


def _pile(fatti: Sequence[Fatto], estremo: float, colonne: int) -> Counter:
    return Counter((_colonna(f.misura, estremo, colonne), f.sopra) for f in fatti)


def _quante_colonne(fatti: Sequence[Fatto], estremo: float) -> int:
    for colonne in COLONNE:
        piu_alta = max(_pile(fatti, estremo, colonne).values(), default=0)
        if piu_alta * LARGHEZZA / colonne <= PILA_MASSIMA:
            return colonne
    return COLONNE[-1]


def _colonna(misura: float, estremo: float, colonne: int) -> int:
    quota = (max(-estremo, min(estremo, misura)) + estremo) / (2 * estremo)
    return min(colonne - 1, int(quota * colonne))
