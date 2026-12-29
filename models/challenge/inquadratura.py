"""Il disegno di un esercizio visto da vicino (ADR-115).

In una miniatura il tavolo intero riduce le bilie a puntini, e tutti i disegni
si somigliano. Qui si decide **quale pezzo** dell'immagine mostrare: quello con
dentro ogni elemento della scena, e la sponda più vicina, che è il riferimento
per rimettere le bilie al loro posto.

Una bilia non resta mai fuori: se gli elementi non stanno nel riquadro la
funzione torna ``None`` e il disegno si mostra intero, come le foto (ADR-087).

Non si ridisegna niente. L'immagine è quella salvata dal builder, larga quanto
la sua cornice; qui si calcolano solo le percentuali con cui metterla dietro a
una finestra. Tutto è riferito alla **larghezza**: sotto il tavolo l'immagine
può avere la fascia con i dettagli dei tiri, alta quanto serve, e la finestra
non la mostra.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Optional, Tuple

from .target import TABLE_LENGTH, TABLE_WIDTH

#: La sponda e il legno attorno al panno, come `PAD` in `drill-builder.js`.
BORDO = 58
#: Quanto respiro lasciare attorno agli elementi.
_MARGINE = 45
#: Mezzo tavolo: più vicino di così non si capirebbe dove si è.
_LARGHEZZA_MINIMA = 420
#: Una sponda più vicina di così entra nell'inquadratura.
_SPONDA_VICINA = 150

MINIATURA = 16 / 9
#: La pagina di un esercizio sul telefono.
PANNO = 4 / 3

Rettangolo = Tuple[float, float, float, float]


@dataclass(frozen=True)
class Inquadratura:
    """Dove mettere l'immagine dietro alla finestra, in percentuali di questa."""

    rapporto: float
    larghezza: float
    sinistra: float
    alto: float

    @property
    def stile(self) -> str:
        return (
            f"--larghezza:{self.larghezza:.2f}%;--sinistra:{self.sinistra:.2f}%;"
            f"--alto:{self.alto:.2f}%;aspect-ratio:{self.rapporto:.4f}"
        )


def da_vicino(
    raw_scene: Optional[str], rapporto: float = MINIATURA
) -> Optional[Inquadratura]:
    """La parte di disegno che conta, o ``None`` se va mostrato intero."""
    scena = _scena(raw_scene)
    if scena is None:
        return None
    punti = list(_punti(scena))
    if not punti:
        return None
    sul_tavolo = (
        min(x for x, _ in punti) - _MARGINE,
        min(y for _, y in punti) - _MARGINE,
        max(x for x, _ in punti) + _MARGINE,
        max(y for _, y in punti) + _MARGINE,
    )
    cornice = _cornice(scena)
    zona = _dentro(_girata(scena, _con_le_sponde(sul_tavolo)), cornice)

    larga, alta = cornice[2] - cornice[0], cornice[3] - cornice[1]
    w = max(zona[2] - zona[0], (zona[3] - zona[1]) * rapporto, _LARGHEZZA_MINIMA)
    # Un filo di tolleranza: il tavolo intero è 1,775 e la miniatura 1,778.
    if w > larga * 1.01 or w / rapporto > alta * 1.01:
        return None
    h = w / rapporto
    x = _posto((zona[0] + zona[2]) / 2 - w / 2, w, cornice[0], cornice[2])
    y = _posto((zona[1] + zona[3]) / 2 - h / 2, h, cornice[1], cornice[3])
    return _finestra((x, y, x + w, y + h), cornice)


def intero(raw_scene: Optional[str]) -> Optional[Inquadratura]:
    """Tutto il tavolo disegnato, senza la fascia dei tiri sotto."""
    scena = _scena(raw_scene)
    if scena is None:
        return None
    cornice = _cornice(scena)
    return _finestra(cornice, cornice)


def _finestra(vista: Rettangolo, cornice: Rettangolo) -> Inquadratura:
    w, h = vista[2] - vista[0], vista[3] - vista[1]
    return Inquadratura(
        rapporto=w / h,
        larghezza=(cornice[2] - cornice[0]) / w * 100,
        sinistra=(cornice[0] - vista[0]) / w * 100,
        alto=(cornice[1] - vista[1]) / h * 100,
    )


def _scena(raw_scene: Optional[str]) -> Optional[Dict[str, Any]]:
    try:
        scena = json.loads(raw_scene or "")
    except ValueError:
        return None
    if not isinstance(scena, dict) or not isinstance(scena.get("items"), list):
        return None
    return scena


def _numero(valore: Any) -> Optional[float]:
    if isinstance(valore, bool) or not isinstance(valore, (int, float)):
        return None
    return float(valore)


def _punto(voce: Any) -> Optional[Tuple[float, float]]:
    if not isinstance(voce, dict):
        return None
    x, y = _numero(voce.get("x")), _numero(voce.get("y"))
    return None if x is None or y is None else (x, y)


def _punti(scena: Dict[str, Any]) -> Iterator[Tuple[float, float]]:
    """Gli estremi di ogni elemento, qualunque tipo sia.

    Non serve sapere che cos'è: il builder dà a ognuno un posto (``x``/``y``),
    una serie di ``points`` o una mira (``aim``).
    """
    for voce in scena["items"]:
        if not isinstance(voce, dict):
            continue
        centro = _punto(voce)
        if centro is not None:
            mezza_w, mezza_h = _mezze_misure(voce)
            yield centro[0] - mezza_w, centro[1] - mezza_h
            yield centro[0] + mezza_w, centro[1] + mezza_h
        mira = _punto(voce.get("aim"))
        if mira is not None:
            yield mira
        punti = voce.get("points")
        for candidato in punti if isinstance(punti, list) else []:
            punto = _punto(candidato)
            if punto is not None:
                yield punto


def _mezze_misure(voce: Dict[str, Any]) -> Tuple[float, float]:
    passo, valori = _numero(voce.get("step")), voce.get("values")
    if passo is not None and isinstance(valori, list):
        return passo * len(valori), passo * len(valori)
    return (_numero(voce.get("w")) or 0) / 2, (_numero(voce.get("h")) or 0) / 2


def _con_le_sponde(zona: Rettangolo) -> Rettangolo:
    x0, y0, x1, y1 = zona
    return (
        -BORDO if x0 < _SPONDA_VICINA else x0,
        -BORDO if y0 < _SPONDA_VICINA else y0,
        TABLE_LENGTH + BORDO if x1 > TABLE_LENGTH - _SPONDA_VICINA else x1,
        TABLE_WIDTH + BORDO if y1 > TABLE_WIDTH - _SPONDA_VICINA else y1,
    )


def _girata(scena: Dict[str, Any], zona: Rettangolo) -> Rettangolo:
    """In verticale il builder ruota il tavolo: (x, y) diventa (-y, x)."""
    if scena.get("orient") != "v":
        return zona
    x0, y0, x1, y1 = zona
    return (-y1, x0, -y0, x1)


def _cornice(scena: Dict[str, Any]) -> Rettangolo:
    """Quanto tavolo c'è nell'immagine: tutto, o il ritaglio dell'autore."""
    tavolo = (-BORDO, -BORDO, TABLE_LENGTH + BORDO, TABLE_WIDTH + BORDO)
    frame = scena.get("frame")
    angolo = _punto(frame)
    if isinstance(frame, dict) and angolo is not None:
        w, h = _numero(frame.get("w")), _numero(frame.get("h"))
        if w and h and w > 0 and h > 0:
            tavolo = (angolo[0], angolo[1], angolo[0] + w, angolo[1] + h)
    return _girata(scena, tavolo)


def _dentro(zona: Rettangolo, cornice: Rettangolo) -> Rettangolo:
    return (
        max(zona[0], cornice[0]),
        max(zona[1], cornice[1]),
        min(zona[2], cornice[2]),
        min(zona[3], cornice[3]),
    )


def _posto(inizio: float, misura: float, da: float, a: float) -> float:
    return max(da, min(inizio, a - misura))


__all__: List[str] = ["MINIATURA", "PANNO", "Inquadratura", "da_vicino", "intero"]
