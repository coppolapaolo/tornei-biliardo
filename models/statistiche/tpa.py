"""Il TPA nel periodo: quanto vale, come si muove, da dove vengono gli errori."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from flask_babel import gettext as _

from models.grafici.linea import Campione, Linea, linea
from models.grafici.rosa import Rosa, rosa
from models.statistiche.domanda import Domanda
from models.tpa.stats_service import TpaStatsService

#: Quanti referti si elencano.
REFERTI = 5


@dataclass(frozen=True)
class SezioneTpa:
    #: I numeri di `TpaStatsService.career_stats`, sui referti del periodo.
    numeri: Dict[str, Any]
    linea: Optional[Linea]
    errori: Optional[Rosa]

    @property
    def ultimi(self) -> List[Dict[str, Any]]:
        return self.numeri["matches"][:REFERTI]


def sezione_tpa(domanda: Domanda) -> Optional[SezioneTpa]:
    """La sezione, o ``None`` se nel periodo non c'è un referto con un TPA."""
    numeri = TpaStatsService.career_stats(
        domanda.user_id, domanda.vista, domanda.dal_istante
    )
    if numeri is None or numeri["tpa"] is None:
        return None
    con_tpa = sorted(
        (
            (partita["date"], partita)
            for partita in numeri["matches"]
            if partita["tpa"] is not None and partita["date"] is not None
        ),
        key=lambda voce: voce[0],
    )
    return SezioneTpa(
        numeri=numeri,
        linea=linea(
            [
                Campione(
                    giorno=domanda.giorno(quando),
                    valore=partita["tpa"],
                    testo=partita["opponent"] or "",
                )
                for quando, partita in con_tpa
            ]
        ),
        errori=rosa(_per_tipo(numeri["errors_by_kind"])),
    )


def _per_tipo(errori: Dict[str, int]) -> List[Tuple[str, int]]:
    return [
        (_("Tiri"), errori["miss"]),
        (_("Posizione"), errori["position"]),
        (_("Difese"), errori["safety"]),
        (_("Sponde"), errori["kick"]),
        (_("Spaccate"), errori["break"]),
    ]
