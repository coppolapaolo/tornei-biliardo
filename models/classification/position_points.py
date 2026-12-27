"""
Module: models/classification/position_points.py
Purpose: punti di campionato per posizione nelle gare a tabellone
Requirements: piano "Eliminazione diretta e doppio KO", Step 9 (US-17)

I valori di default sono quelli della spec (`CLASSIFICATION_SYSTEM.md` §7.5):
25 / 18 / 15 / 12, poi 8 punti dal 5° all'8° e 4 dal 9° al 16°. Un campionato
può sovrascriverli (`Campionato.position_points`); chi non lo fa non deve
configurare nulla.

**L'unica tabella punti.** Fino al 2026-09-24 ce n'erano altre due: la
pagina del campionato usava 10/7/5/4…, e una strategia mai scelta da nessuno
(`PointBasedCampionatoClassificationStrategy`) 1000/800/500…. Le righe
`Classification` usavano questa, quindi pagina e righe davano punti diversi
agli stessi piazzamenti. Le altre due sono state tolte con la classifica
generale unica (ADR-073): in produzione nessun campionato era a piazzamenti,
quindi nessuna classifica pubblicata è cambiata.

Tutti i pari merito di una banda ricevono lo stesso punteggio, perché la banda
**è** la posizione: quattro quartifinalisti sono tutti 5° e prendono tutti i
punti del 5°.
"""

from __future__ import annotations

import json
import logging
from typing import Dict, List, NamedTuple, Optional, Tuple

logger = logging.getLogger(__name__)

# (posizione_massima, punti): la prima soglia che copre la posizione vince.
DEFAULT_POSITION_POINTS: Tuple[Tuple[int, int], ...] = (
    (1, 25),
    (2, 18),
    (3, 15),
    (4, 12),
    (8, 8),
    (16, 4),
)

# Oltre l'ultima soglia si è comunque partecipato, ma non si porta punti.
DEFAULT_POINTS_BEYOND = 0

# Le bande che il direttore può aggiungere: il tabellone raddoppia, e la serie
# con lui. Ci si ferma a 128: il motore non ha un tetto, ma una gara di
# biliardo con più iscritti non esiste.
ADDABLE_THRESHOLDS: Tuple[int, ...] = (32, 64, 128)


class PointsRow(NamedTuple):
    """Una casella del form "punti per posizione"."""

    threshold: int
    label: str
    points: int
    #: False per una banda che il direttore non ha ancora aggiunto.
    shown: bool

    @property
    def addable(self) -> bool:
        return self.threshold in ADDABLE_THRESHOLDS


def points_for_position(
    position: Optional[int], table: Optional[Dict[int, int]] = None
) -> int:
    """Punti di campionato per una posizione di gara.

    `table` è una mappa `posizione -> punti` esplicita (quella configurata sul
    campionato). Assente, valgono le soglie di default. Una posizione non
    coperta vale 0: aver partecipato non è di per sé un punteggio, e inventare
    un valore di consolazione sarebbe una decisione di prodotto mai presa.
    """
    if not position or position < 1:
        return 0

    if table:
        if position in table:
            return table[position]
        # Con una tabella esplicita, le posizioni oltre l'ultima dichiarata
        # valgono quanto dice l'ultima soglia utile, se ce n'è una che le
        # copre; altrimenti zero.
        covering = [pos for pos in sorted(table) if pos >= position]
        return table[covering[0]] if covering else 0

    for threshold, points in DEFAULT_POSITION_POINTS:
        if position <= threshold:
            return points
    return DEFAULT_POINTS_BEYOND


def default_table() -> Dict[int, int]:
    """Tabella di default espansa posizione per posizione (per la UI)."""
    expanded: Dict[int, int] = {}
    last = DEFAULT_POSITION_POINTS[-1][0]
    for position in range(1, last + 1):
        expanded[position] = points_for_position(position)
    return expanded


def parse_points_table(raw: Optional[str]) -> Optional[Dict[int, int]]:
    """Legge la tabella salvata sul campionato, o None se non c'è / non è valida.

    Il campo è JSON di forma `{"1": 25, "2": 18, ...}`. Un contenuto illeggibile
    **non** solleva: la classifica di un campionato non deve smettere di
    calcolarsi per un campo di configurazione scritto male. Si degrada al
    default e lo si scrive nel log, dove qualcuno può accorgersene.
    """
    if not raw:
        return None

    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError):
        logger.warning("Tabella punti posizione illeggibile, uso il default: %r", raw)
        return None

    if not isinstance(decoded, dict) or not decoded:
        logger.warning("Tabella punti posizione non è un oggetto JSON: %r", raw)
        return None

    table: Dict[int, int] = {}
    for key, value in decoded.items():
        try:
            table[int(key)] = int(value)
        except (TypeError, ValueError):
            logger.warning(
                "Voce non numerica nella tabella punti posizione: %r -> %r", key, value
            )
            return None
    return table


def serialize_points_table(table: Optional[Dict[int, int]]) -> Optional[str]:
    """Forma persistibile della tabella (None = "usa il default")."""
    if not table:
        return None
    return json.dumps({str(position): points for position, points in table.items()})


def points_table_for_campionato(campionato) -> Optional[Dict[int, int]]:
    """Tabella del campionato, o None per il default."""
    if campionato is None:
        return None
    return parse_points_table(getattr(campionato, "position_points", None))


def points_by_threshold(
    table: Optional[Dict[int, int]] = None,
) -> List[Tuple[int, int]]:
    """Quanto vale ogni soglia del form, comprese le bande non aggiunte.

    Una soglia di default che la tabella non dichiara vale il default. Una
    banda aggiungibile vale ciò che `points_for_position` paga davvero: zero,
    finché nessuno l'ha aggiunta.
    """
    table = table or {}
    points = [
        (threshold, table.get(threshold, default))
        for threshold, default in DEFAULT_POSITION_POINTS
    ]
    points += [
        (threshold, points_for_position(threshold, table))
        for threshold in ADDABLE_THRESHOLDS
    ]
    return points


def table_to_save(table: Dict[int, int]) -> Optional[Dict[int, int]]:
    """La tabella senza ciò che il default dice già, o None se non resta altro.

    Una banda aggiunta in coda e lasciata a zero non dice niente di nuovo:
    salvarla congelerebbe il default per un pulsante premuto e basta. Uno zero
    seguito da una banda che vale punti resta invece scritto, perché senza la
    sua soglia quelle posizioni prenderebbero i punti della banda dopo.
    """
    essential = dict(table)
    for threshold in reversed(ADDABLE_THRESHOLDS):
        if essential.get(threshold, DEFAULT_POINTS_BEYOND) != DEFAULT_POINTS_BEYOND:
            break
        essential.pop(threshold, None)
    return None if essential == dict(DEFAULT_POSITION_POINTS) else essential


def _band_label(previous: int, threshold: int) -> str:
    """La banda che una soglia copre: ``1°``, ``5°-8°``, ``17°-32°``."""
    first = previous + 1
    return f"{threshold}°" if threshold == first else f"{first}°-{threshold}°"


def form_rows(campionato=None) -> List[PointsRow]:
    """Righe del form "punti per posizione", una per soglia.

    Si espongono le **soglie** e non le singole posizioni, perché
    `points_for_position` risolve una posizione scoperta con la prima soglia
    che la contiene. L'etichetta è la banda che quella soglia copre, cioè
    esattamente il pari merito che riceverà quei punti.

    Il valore è quello configurato sul campionato, o il default se non lo è
    (compreso il caso `campionato=None`, cioè la creazione). Le bande oltre la
    sedicesima ci sono sempre, ma si mostrano solo fino all'ultima che vale
    punti: le altre le scopre il pulsante della pagina.
    """
    values = points_by_threshold(points_table_for_campionato(campionato))
    last_default = DEFAULT_POSITION_POINTS[-1][0]
    last_shown = max(
        [last_default] + [threshold for threshold, points in values if points]
    )
    rows: List[PointsRow] = []
    previous = 0
    for threshold, points in values:
        rows.append(
            PointsRow(
                threshold,
                _band_label(previous, threshold),
                points,
                threshold <= last_shown,
            )
        )
        previous = threshold
    return rows


def describe_table(table: Dict[int, int]) -> str:
    """La tabella in una riga: «1°: 30 · 2°: 18 · 3°: 15 · 4°: 12 · 5°-8°: 8».

    Dice ciò che `points_for_position` paga: ogni soglia copre le posizioni
    dopo la soglia precedente.
    """
    bands: List[str] = []
    previous = 0
    for threshold, points in sorted(table.items()):
        bands.append(f"{_band_label(previous, threshold)}: {points}")
        previous = threshold
    return " · ".join(bands)


def describe_default() -> List[str]:
    """Descrizione leggibile delle soglie di default (UI e messaggi)."""
    rows: List[str] = []
    previous = 0
    for threshold, points in DEFAULT_POSITION_POINTS:
        rows.append(f"{_band_label(previous, threshold)} = {points} punti")
        previous = threshold
    return rows


__all__ = [
    "ADDABLE_THRESHOLDS",
    "DEFAULT_POINTS_BEYOND",
    "DEFAULT_POSITION_POINTS",
    "PointsRow",
    "default_table",
    "describe_default",
    "describe_table",
    "form_rows",
    "parse_points_table",
    "points_by_threshold",
    "points_for_position",
    "points_table_for_campionato",
    "serialize_points_table",
    "table_to_save",
]
