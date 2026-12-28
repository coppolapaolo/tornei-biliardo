"""Il profilo di un altro giocatore: le stesse sezioni, in forma ridotta.

Si calcola solo ciò che la persona ha scelto di mostrare (`Visibile`): quello
che resta fuori non arriva al template. Gli avversari non ci sono mai, perché
sono un dato anche di qualcun altro.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Set

from models.challenge.vocabulary import CategoryAxis
from models.grafici.anno import Quadrante, quadrante
from models.partite.conteggio import Esiti
from models.partite.lettura import partite_di
from models.partite.voce import MatchEntry
from models.player.runout_stats import Runout, runout_di
from models.rating.storia import SISTEMA_DELLA_VISTA, storia_di
from models.statistiche.allenamento import (
    Allenamento,
    giorni_di_allenamento,
    sezione_allenamento,
)
from models.statistiche.domanda import Domanda
from models.statistiche.elo import CurvaElo, curva_elo
from models.statistiche.gare import Gare, sezione_gare
from models.statistiche.pagina import nel_periodo
from models.statistiche.partite import esiti
from models.storico.gare import classifiche_finali
from models.tpa.stats_service import TpaStatsService

#: Quante partite recenti si elencano.
PARTITE_RECENTI = 10


@dataclass(frozen=True)
class Visibile:
    """Che cosa può vedere chi guarda."""

    elo: bool
    numeri: bool
    partite: bool
    piazzamenti: bool
    allenamento: bool

    @property
    def qualcosa(self) -> bool:
        return any(
            (self.elo, self.numeri, self.partite, self.piazzamenti, self.allenamento)
        )


@dataclass(frozen=True)
class Numeri:
    esiti: Esiti
    #: I numeri di `TpaStatsService.career_stats`; ``None`` senza un referto.
    tpa: Optional[Dict[str, Any]]
    runout: Runout


@dataclass(frozen=True)
class PaginaPubblica:
    elo: Optional[CurvaElo]
    anno: Optional[Quadrante]
    numeri: Optional[Numeri]
    gare: Optional[Gare]
    allenamento: Optional[Allenamento]
    partite: Optional[List[MatchEntry]]

    @property
    def vuota(self) -> bool:
        return not any(
            (
                self.elo,
                self.anno,
                self.numeri,
                self.gare,
                self.allenamento,
                self.partite,
            )
        )


def pagina_pubblica(
    domanda: Domanda,
    visibile: Visibile,
    scelte: Callable[[List[MatchEntry]], List[MatchEntry]],
    gare_nascoste: Set[int],
) -> PaginaPubblica:
    """La pagina per chi guarda.

    ``scelte`` toglie le partite che la persona ha nascosto: si applica prima
    di ogni conto, così nessun numero le comprende.
    """
    voci = nel_periodo(
        domanda, scelte(partite_di(domanda.user_id, vista=domanda.vista))
    )
    return PaginaPubblica(
        elo=_elo(domanda) if visibile.elo else None,
        anno=_anno(domanda, voci, visibile),
        numeri=_numeri(domanda, voci) if visibile.numeri and voci else None,
        gare=_gare(domanda, voci, gare_nascoste) if visibile.piazzamenti else None,
        allenamento=_allenamento(domanda) if visibile.allenamento else None,
        partite=voci[:PARTITE_RECENTI] if visibile.partite else None,
    )


def _elo(domanda: Domanda) -> Optional[CurvaElo]:
    return curva_elo(
        domanda, storia_di(domanda.user_id, SISTEMA_DELLA_VISTA[domanda.vista])
    )


def _anno(
    domanda: Domanda, voci: List[MatchEntry], visibile: Visibile
) -> Optional[Quadrante]:
    """Il quadrante, con il solo anello di ciò che si può vedere."""
    dal, oggi = domanda.dal_per_l_anno, domanda.oggi
    partite = {domanda.giorno_di(v) for v in voci} if visibile.numeri else set()
    prove = giorni_di_allenamento(domanda) if visibile.allenamento else set()
    fuori = {g for g in partite if dal <= g <= oggi}
    dentro = {g for g in prove if dal <= g <= oggi}
    return quadrante(fuori=fuori, dentro=dentro) if fuori or dentro else None


def _numeri(domanda: Domanda, voci: List[MatchEntry]) -> Numeri:
    tpa = TpaStatsService.career_stats(
        domanda.user_id, domanda.vista, domanda.dal_istante
    )
    return Numeri(
        esiti=esiti(voci),
        tpa=tpa if tpa and tpa["tpa"] is not None else None,
        runout=runout_di(domanda.user_id, voci, tpa),
    )


def _gare(
    domanda: Domanda, voci: List[MatchEntry], nascoste: Set[int]
) -> Optional[Gare]:
    in_vista = [v for v in voci if v.gara_id not in nascoste]
    giocate = {v.gara_id for v in in_vista if v.gara_id is not None}
    gare = sezione_gare(
        in_vista, classifiche_finali(giocate), domanda.user_id, domanda.giorno_di
    )
    return gare if gare.piazzamenti else None


def _allenamento(domanda: Domanda) -> Optional[Allenamento]:
    allenamento = sezione_allenamento(domanda, CategoryAxis.ABILITA)
    return allenamento if allenamento.giorni else None
