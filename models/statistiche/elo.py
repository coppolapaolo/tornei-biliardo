"""La curva dell'Elo nel periodo: da dove si parte, dove si è, il massimo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

from flask_babel import ngettext

from models.grafici.linea import Campione, Linea, linea
from models.rating.storia import Passo
from models.statistiche.domanda import Domanda


@dataclass(frozen=True)
class CurvaElo:
    adesso: int
    #: Di quanto si è mosso nel periodo; ``None`` se nel periodo non si è mosso.
    variazione: Optional[int]
    linea: Optional[Linea]


def curva_elo(domanda: Domanda, storia: Sequence[Passo]) -> Optional[CurvaElo]:
    """La curva del periodo, o ``None`` a chi non ha ancora un Elo."""
    if not storia:
        return None
    adesso = round(storia[-1].dopo)
    datati = _con_i_giorni(domanda, storia)
    dentro = [(giorno, p) for giorno, p in datati if domanda.comprende(giorno)]
    if not dentro:
        return CurvaElo(adesso=adesso, variazione=None, linea=None)

    partenza = dentro[0][1].prima
    return CurvaElo(
        adesso=adesso,
        variazione=round(storia[-1].dopo) - round(partenza),
        linea=linea(_un_punto_al_giorno(domanda, dentro)),
    )


def _con_i_giorni(
    domanda: Domanda, storia: Sequence[Passo]
) -> List[Tuple[date, Passo]]:
    """Ogni passo col suo giorno, mai prima del precedente.

    Le partite di una gara che attendeva la garanzia (ADR-093) entrano nel
    calcolo giorni dopo essere finite: la curva segue l'ordine del calcolo, e
    con la data della partita tornerebbe indietro.
    """
    datati: List[Tuple[date, Passo]] = []
    for passo in storia:
        if passo.quando is None:
            continue
        giorno = domanda.giorno(passo.quando)
        if datati:
            giorno = max(giorno, datati[-1][0])
        datati.append((giorno, passo))
    return datati


def _un_punto_al_giorno(
    domanda: Domanda, dentro: Sequence[Tuple[date, Passo]]
) -> List[Campione]:
    """Il valore a fine giornata, con davanti quello di partenza."""
    per_giorno: Dict[date, List[Passo]] = {}
    for giorno, passo in dentro:
        per_giorno.setdefault(giorno, []).append(passo)

    campioni = [
        Campione(
            giorno=giorno,
            valore=passi[-1].dopo,
            testo=ngettext("%(num)s partita", "%(num)s partite", len(passi)),
        )
        for giorno, passi in per_giorno.items()
    ]
    if domanda.dal is not None and domanda.dal < campioni[0].giorno:
        campioni.insert(0, Campione(domanda.dal, dentro[0][1].prima))
    return campioni
