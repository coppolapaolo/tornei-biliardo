"""Un radar a due contorni: com'è adesso, e com'era.

Il vertice più alto sta **in cima** e l'ordine delle voci lo decide chi chiama:
se è sempre lo stesso, la forma si confronta nel tempo.

Una voce col ``numero`` porta una bilia al posto del nome: chi guarda ritrova la
stessa bilia nell'elenco accanto.

**Il secondo contorno può avere dei buchi.** Una voce senza un «prima» non vale
zero: zero vorrebbe dire «andavo malissimo», mentre il fatto è «non si sa». Il
tratto si disegna solo fra due voci vicine che un «prima» ce l'hanno.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

#: Più largo del disegno: di fianco ci stanno i nomi.
LARGHEZZA = 400
CENTRO = (LARGHEZZA / 2, 160.0)
_RAGGIO = 112.0
_DISTANZA_NOMI = 18.0
_SOTTO_L_ULTIMO_NOME = 24.0
RAGGIO_BILIA = 15.0
_DISTANZA_BILIE = 26.0
_ANELLI = (25, 50, 75, 100)
#: Sotto tre voci non c'è una figura: due punti sono un segmento.
MIN_VOCI = 3


@dataclass(frozen=True)
class Voce:
    nome: str
    #: Da 0 a 100.
    adesso: float
    prima: Optional[float] = None
    #: Quello che si legge accanto al nome, e quello che si legge toccando.
    cifra: str = ""
    testo: str = ""
    numero: Optional[int] = None


@dataclass(frozen=True)
class Vertice:
    voce: Voce
    x: float
    y: float
    nome_x: float
    nome_y: float
    ancora: str
    #: Lo spicchio da toccare per leggere la voce.
    spicchio: str
    #: Dove sta la bilia, se la voce ha un numero.
    bilia: Optional[Tuple[float, float]] = None


@dataclass(frozen=True)
class Radar:
    anelli: List[str]
    raggi: List[Tuple[float, float]]
    vertici: List[Vertice]
    adesso: str
    #: Un tracciato SVG, vuoto se nessuna coppia di voci vicine ha un «prima».
    prima: str
    #: Fin sotto l'ultimo nome: un triangolo è più basso di un ettagono.
    altezza: float
    centro: Tuple[float, float] = CENTRO
    larghezza: int = LARGHEZZA


def radar(voci: Sequence[Voce]) -> Optional[Radar]:
    """Il radar di queste voci, o ``None`` se sono meno di tre."""
    quante = len(voci)
    if quante < MIN_VOCI:
        return None
    vertici = [_vertice(i, quante, voce) for i, voce in enumerate(voci)]
    return Radar(
        anelli=[
            _poligono([_punto(i, quante, _quota(q)) for i in range(quante)])
            for q in _ANELLI
        ],
        raggi=[_punto(i, quante, _RAGGIO) for i in range(quante)],
        vertici=vertici,
        adesso=_poligono(
            [_punto(i, quante, _quota(v.adesso)) for i, v in enumerate(voci)]
        ),
        prima=_contorno_con_buchi([v.prima for v in voci]),
        altezza=max(map(_fondo, vertici)),
    )


def _fondo(vertice: Vertice) -> float:
    if vertice.bilia:
        return vertice.bilia[1] + RAGGIO_BILIA + 4
    return vertice.nome_y + _SOTTO_L_ULTIMO_NOME


def _quota(valore: float) -> float:
    return _RAGGIO * max(0.0, min(valore, 100.0)) / 100


def _punto(indice: float, quante: int, distanza: float) -> Tuple[float, float]:
    angolo = indice * 2 * math.pi / quante
    return (
        CENTRO[0] + math.sin(angolo) * distanza,
        CENTRO[1] - math.cos(angolo) * distanza,
    )


def _coppia(punto: Tuple[float, float]) -> str:
    return f"{punto[0]:.1f},{punto[1]:.1f}"


def _poligono(punti: Sequence[Tuple[float, float]]) -> str:
    return " ".join(_coppia(p) for p in punti)


def _contorno_con_buchi(valori: Sequence[Optional[float]]) -> str:
    quanti = len(valori)
    tratti = []
    for i, valore in enumerate(valori):
        dopo = valori[(i + 1) % quanti]
        if valore is not None and dopo is not None:
            da = _coppia(_punto(i, quanti, _quota(valore)))
            a = _coppia(_punto(i + 1, quanti, _quota(dopo)))
            tratti.append(f"M{da}L{a}")
    return "".join(tratti)


def _vertice(indice: int, quante: int, voce: Voce) -> Vertice:
    x, y = _punto(indice, quante, _quota(voce.adesso))
    nome_x, nome_y = _punto(indice, quante, _RAGGIO + _DISTANZA_NOMI)
    di_lato = math.sin(indice * 2 * math.pi / quante)
    verso_l_alto = math.cos(indice * 2 * math.pi / quante)
    if abs(di_lato) < 0.1:
        ancora = "middle"
    else:
        ancora = "start" if di_lato > 0 else "end"
    # Il nome ha la cifra sotto: in cima le due righe salgono, per non coprire
    # il vertice.
    alza = 14 if verso_l_alto > 0.5 else 2
    fuori = _RAGGIO + 40
    spicchio = [CENTRO] + [
        _punto(indice + scarto, quante, fuori) for scarto in (-0.5, 0, 0.5)
    ]
    return Vertice(
        voce=voce,
        x=x,
        y=y,
        nome_x=nome_x,
        nome_y=nome_y - alza,
        ancora=ancora,
        spicchio=_poligono(spicchio),
        bilia=(
            _punto(indice, quante, _RAGGIO + _DISTANZA_BILIE)
            if voce.numero is not None
            else None
        ),
    )
