"""Una scala nel tempo: ogni fatto alla sua quota, fra il fondo e la cima.

Diversa dalla linea: i punti non sono lo stesso valore che si muove ma fatti
separati, quindi non si uniscono. Li lega la media mobile, che dice la
tendenza. Le coordinate sono percentuali del riquadro, come nella linea.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence, Tuple

from models.grafici.tempo import Mese, ascisse, equidistanti, mesi, strisce

#: Quanti fatti entrano in ogni punto della media.
MEDIA_DI = 5
#: Aria sopra la cima e sotto il fondo, in percentuale dell'altezza.
_ARIA = 9.0
#: Un numero è largo circa venti pixel: più vicini di così, in percentuale,
#: due numeri si coprirebbero sul telefono.
_STACCO_X = 6.5
_STACCO_Y = 13.0


@dataclass(frozen=True)
class Segno:
    """Un fatto: quando, a che quota da 0 a 1, e la frase che lo racconta."""

    giorno: date
    quota: float
    testo: str
    #: Primo, secondo o terzo posto; gli altri non hanno medaglia.
    medaglia: Optional[int] = None
    #: Il migliore di tutti: in oro come un primo posto, ma senza numero.
    record: bool = False


@dataclass(frozen=True)
class PuntoScala:
    x: float
    y: float
    segno: Segno
    #: La medaglia porta scritto il numero, se accanto c'è posto.
    con_numero: bool
    inizio: float
    larghezza: float


@dataclass(frozen=True)
class Scala:
    punti: List[PuntoScala]
    #: Il tracciato della media mobile; vuoto finché i fatti sono pochi.
    media: str
    mesi: List[Mese]
    #: Primo e ultimo giorno, quando i fatti stanno in fila e i mesi non si
    #: possono scrivere.
    estremi: Optional[Tuple[date, date]] = None
    cima: float = _ARIA
    meta: float = 50.0
    fondo: float = 100 - _ARIA


def scala(segni: Sequence[Segno], *, in_fila: bool = False) -> Optional[Scala]:
    """La scala di questi segni, in ordine di giorno, o ``None`` senza segni.

    ``in_fila`` li mette a distanza uguale invece che alla loro data: dieci
    prove della stessa sera, alla loro data, sarebbero un punto solo.
    """
    if not segni:
        return None
    primo, ultimo = segni[0].giorno, segni[-1].giorno
    xs = equidistanti(len(segni)) if in_fila else ascisse([s.giorno for s in segni])
    ys = [_altezza(s.quota) for s in segni]
    punti: List[PuntoScala] = []
    for segno, x, y, (inizio, larghezza) in zip(segni, xs, ys, strisce(xs)):
        punti.append(
            PuntoScala(
                x=x,
                y=y,
                segno=segno,
                con_numero=segno.medaglia is not None and _c_e_posto(x, y, punti),
                inizio=inizio,
                larghezza=larghezza,
            )
        )
    return Scala(
        punti=punti,
        media=_media_mobile(xs, [s.quota for s in segni]),
        mesi=[] if in_fila else mesi(primo, ultimo),
        estremi=(primo, ultimo) if in_fila else None,
    )


def _altezza(quota: float) -> float:
    return _ARIA + (1 - quota) * (100 - 2 * _ARIA)


def _c_e_posto(x: float, y: float, prima: Sequence[PuntoScala]) -> bool:
    return not any(
        p.con_numero and x - p.x < _STACCO_X and abs(y - p.y) < _STACCO_Y for p in prima
    )


def _media_mobile(xs: Sequence[float], quote: Sequence[float]) -> str:
    medie = [
        (xs[i], sum(quote[i + 1 - MEDIA_DI : i + 1]) / MEDIA_DI)
        for i in range(MEDIA_DI - 1, len(quote))
    ]
    if len(medie) < 2:
        return ""
    return " ".join(f"{x:.2f},{_altezza(quota):.2f}" for x, quota in medie)
