"""Una linea nel tempo: dove sta ogni punto, in percentuale del riquadro.

Le coordinate vanno da 0 a 100 nei due versi. Il tracciato si stira con la
larghezza della card, i cerchi e le scritte no: per questo il template li mette
sopra come elementi HTML, alle stesse percentuali.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import List, Optional, Sequence

#: Con meno punti non c'è una linea da leggere.
MIN_PUNTI = 3
#: Fra due mesi scritti sotto l'asse, in percentuale della larghezza.
PASSO_ETICHETTE = 14.0
#: Il primo mese che non esce dal bordo destro.
_BORDO_ETICHETTE = 94.0
#: Aria sopra e sotto la linea, in percentuale dell'altezza.
_ARIA = 14.0


@dataclass(frozen=True)
class Campione:
    """Un valore in un giorno: quanto vale, e che cosa lo spiega."""

    giorno: date
    valore: float
    testo: str = ""


@dataclass(frozen=True)
class PuntoLinea:
    x: float
    y: float
    campione: Campione
    #: La striscia da toccare per leggere il punto: da qui, larga tanto.
    inizio: float
    larghezza: float


@dataclass(frozen=True)
class Mese:
    x: float
    primo: date


@dataclass(frozen=True)
class Linea:
    punti: List[PuntoLinea]
    mesi: List[Mese]

    @property
    def tracciato(self) -> str:
        return " ".join(f"{p.x:.2f},{p.y:.2f}" for p in self.punti)

    @property
    def area(self) -> str:
        """La linea chiusa sul fondo: il riempimento che le sta sotto."""
        return f"{self.punti[0].x:.2f},100 {self.tracciato} {self.ultimo.x:.2f},100"

    @property
    def ultimo(self) -> PuntoLinea:
        return self.punti[-1]

    @property
    def massimo(self) -> PuntoLinea:
        """Il punto più alto; a pari valore il più recente."""
        return max(reversed(self.punti), key=lambda p: p.campione.valore)


def linea(campioni: Sequence[Campione]) -> Optional[Linea]:
    """La linea di questi campioni, in ordine di giorno, o ``None``."""
    if len(campioni) < MIN_PUNTI:
        return None
    primo, ultimo = campioni[0].giorno, campioni[-1].giorno
    giorni = (ultimo - primo).days
    if giorni <= 0:
        return None

    valori = [c.valore for c in campioni]
    basso, alto = min(valori), max(valori)
    xs = [(c.giorno - primo).days / giorni * 100 for c in campioni]
    # Ogni striscia arriva a metà strada dai punti vicini.
    bordi = [0.0, *((a + b) / 2 for a, b in zip(xs, xs[1:])), 100.0]
    return Linea(
        punti=[
            PuntoLinea(
                x=x,
                y=_altezza(campione.valore, basso, alto),
                campione=campione,
                inizio=bordi[indice],
                larghezza=bordi[indice + 1] - bordi[indice],
            )
            for indice, (x, campione) in enumerate(zip(xs, campioni))
        ],
        mesi=_mesi(primo, ultimo),
    )


def _altezza(valore: float, basso: float, alto: float) -> float:
    if alto == basso:
        return 50.0
    return _ARIA + (alto - valore) / (alto - basso) * (100 - 2 * _ARIA)


def _mesi(primo: date, ultimo: date) -> List[Mese]:
    """I primi del mese da scrivere, saltando quelli che si toccherebbero."""
    giorni = (ultimo - primo).days
    mesi: List[Mese] = []
    inizio = primo if primo.day == 1 else _mese_dopo(primo)
    while inizio <= ultimo:
        x = (inizio - primo).days / giorni * 100
        if x <= _BORDO_ETICHETTE and (not mesi or x - mesi[-1].x >= PASSO_ETICHETTE):
            mesi.append(Mese(x=x, primo=inizio))
        inizio = _mese_dopo(inizio)
    return mesi


def _mese_dopo(giorno: date) -> date:
    return (giorno.replace(day=1) + timedelta(days=32)).replace(day=1)
