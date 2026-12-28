"""L'asse del tempo, uguale per ogni grafico che mette i giorni in fila.

Le ascisse vanno da 0 a 100: il primo giorno a sinistra, l'ultimo a destra.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import List, Sequence, Tuple

#: Fra due mesi scritti sotto l'asse, in percentuale della larghezza.
PASSO_ETICHETTE = 14.0
#: Il primo mese che non esce dal bordo destro.
_BORDO_ETICHETTE = 94.0


@dataclass(frozen=True)
class Mese:
    x: float
    primo: date


def ascisse(giorni: Sequence[date]) -> List[float]:
    """Dove cade ogni giorno; tutti al centro se il giorno è uno solo."""
    primo, durata = giorni[0], (giorni[-1] - giorni[0]).days
    if durata <= 0:
        return [50.0] * len(giorni)
    return [(giorno - primo).days / durata * 100 for giorno in giorni]


def equidistanti(quanti: int) -> List[float]:
    """Uno dopo l'altro, a passo uguale; uno solo sta al centro."""
    if quanti == 1:
        return [50.0]
    return [indice / (quanti - 1) * 100 for indice in range(quanti)]


def strisce(xs: Sequence[float]) -> List[Tuple[float, float]]:
    """Per ogni punto la striscia da toccare per leggerlo: inizio e larghezza.

    Ogni striscia arriva a metà strada dai punti vicini, così col dito si
    prende sempre il più vicino.
    """
    bordi = [0.0, *((a + b) / 2 for a, b in zip(xs, xs[1:])), 100.0]
    return [(da, a - da) for da, a in zip(bordi, bordi[1:])]


def mesi(primo: date, ultimo: date) -> List[Mese]:
    """I primi del mese da scrivere, saltando quelli che si toccherebbero."""
    giorni = (ultimo - primo).days
    scritti: List[Mese] = []
    inizio = primo if primo.day == 1 else _mese_dopo(primo)
    while giorni > 0 and inizio <= ultimo:
        x = (inizio - primo).days / giorni * 100
        if x <= _BORDO_ETICHETTE and (
            not scritti or x - scritti[-1].x >= PASSO_ETICHETTE
        ):
            scritti.append(Mese(x=x, primo=inizio))
        inizio = _mese_dopo(inizio)
    return scritti


def _mese_dopo(giorno: date) -> date:
    return (giorno.replace(day=1) + timedelta(days=32)).replace(day=1)
