"""L'anno come un quadrante: gennaio in alto, una settimana per raggio.

Fuori dal cerchio una serie, dentro l'altra, una tacca per giorno. La posizione
di un mese è sempre la stessa, quindi due anni si confrontano a colpo d'occhio.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Collection, Dict, List, Tuple

from models.grafici.polare import GIRO, punto, spicchio

LATO = 384
CENTRO = LATO / 2
RAGGIO = 104.0
SETTIMANE = 52
#: Più di quattro giorni in una settimana si contano nella frase, non nel
#: disegno: le tacche uscirebbero dal riquadro.
MAX_TACCHE = 4

_PASSO = 14.0
_SPESSORE = 12.0
_STACCO = 3.0
_ETICHETTE = 177.0
_ANGOLO = GIRO / SETTIMANE
_MARGINE = _ANGOLO * 0.1


@dataclass(frozen=True)
class Settimana:
    """Una settimana con almeno un giorno: le sue tacche e i suoi numeri."""

    primo: date
    giorni_fuori: int
    giorni_dentro: int
    fuori: List[str]
    dentro: List[str]
    #: Tutto lo spicchio, trasparente: si tocca questo, non la tacca.
    bersaglio: str


@dataclass(frozen=True)
class Quadrante:
    settimane: List[Settimana]
    #: Le settimane senza giorni: un tratto sul cerchio.
    vuote: List[str]
    #: Dove scrivere ogni mese, e un giorno che ne dà il nome.
    mesi: List[Tuple[float, float, date]]
    giorni: int
    lato: int = LATO
    centro: float = CENTRO


def quadrante(fuori: Collection[date], dentro: Collection[date]) -> Quadrante:
    """Il quadrante di due insiemi di giorni, in un arco di un anno al più."""
    per_settimana: Dict[int, Tuple[set, set]] = {}
    for indice, giorni in enumerate((fuori, dentro)):
        for giorno in giorni:
            coppia = per_settimana.setdefault(_settimana(giorno), (set(), set()))
            coppia[indice].add(giorno)

    return Quadrante(
        settimane=[
            _disegna(numero, *per_settimana[numero]) for numero in sorted(per_settimana)
        ],
        vuote=[
            spicchio(CENTRO, RAGGIO - 1, RAGGIO + 1, *_angoli(numero))
            for numero in range(SETTIMANE)
            if numero not in per_settimana
        ],
        mesi=[
            (*punto(CENTRO, _ETICHETTE, (mese - 0.5) * GIRO / 12), date(2000, mese, 1))
            for mese in range(1, 13)
        ],
        giorni=len(set(fuori) | set(dentro)),
    )


def _settimana(giorno: date) -> int:
    """Da 0 a 51. Gli ultimi giorni dell'anno stanno con l'ultima settimana."""
    return min(SETTIMANE - 1, (giorno.timetuple().tm_yday - 1) // 7)


def _angoli(numero: int) -> Tuple[float, float]:
    return numero * _ANGOLO + _MARGINE, (numero + 1) * _ANGOLO - _MARGINE


def _disegna(numero: int, fuori: set, dentro: set) -> Settimana:
    da, a = _angoli(numero)
    un_giorno = min(fuori | dentro)
    primo = date(un_giorno.year, 1, 1) + timedelta(days=numero * 7)
    return Settimana(
        primo=primo,
        giorni_fuori=len(fuori),
        giorni_dentro=len(dentro),
        fuori=[
            spicchio(CENTRO, raggio, raggio + _SPESSORE, da, a)
            for raggio in _raggi(len(fuori), RAGGIO + _STACCO, _PASSO)
        ],
        dentro=[
            spicchio(CENTRO, raggio, raggio + _SPESSORE, da, a)
            for raggio in _raggi(len(dentro), RAGGIO - _STACCO - _SPESSORE, -_PASSO)
        ],
        bersaglio=spicchio(CENTRO, 44, 162, numero * _ANGOLO, (numero + 1) * _ANGOLO),
    )


def _raggi(quanti: int, primo: float, passo: float) -> List[float]:
    return [primo + passo * n for n in range(min(quanti, MAX_TACCHE))]
