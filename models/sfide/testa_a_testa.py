"""Il testa a testa: tutte le partite fra chi legge e un avversario."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence

from flask_babel import format_date
from flask_babel import gettext as _

from models.grafici.altalena import Altalena, altalena
from models.partite.conteggio import Esiti
from models.partite.filtri import HistoryFilters
from models.partite.lettura import partite_di
from models.partite.voce import MatchEntry
from models.statistiche.domanda import Domanda
from models.statistiche.partite import (
    PASSO_DELL_ESITO,
    PerDisciplina,
    esiti,
    finite_all_ultimo,
    per_disciplina,
)
from models.user.models import User

#: Quante partite si elencano: tutte le altre stanno nello storico.
ULTIME = 5


@dataclass(frozen=True)
class PartitaFraNoi:
    voce: MatchEntry
    giorno: date

    @property
    def numero(self) -> int:
        return self.giorno.day

    @property
    def mese(self) -> str:
        """Il mese abbreviato: «dic»."""
        return format_date(self.giorno, "MMM")


@dataclass(frozen=True)
class TestaATesta:
    altro: User
    esiti: Esiti
    #: Il giorno della prima partita; ``None`` se non ce ne sono ancora.
    dal: Optional[date]
    altalena: Optional[Altalena]
    triangoli_vinti: int
    triangoli_persi: int
    all_ultimo: Esiti
    discipline: List[PerDisciplina]
    ultime: List[PartitaFraNoi]


def testa_a_testa(altro: User, domanda: Domanda) -> TestaATesta:
    """Il confronto fra ``domanda.user_id`` e ``altro``, gare comprese."""
    voci = partite_fra(domanda.user_id, altro.id)
    return TestaATesta(
        altro=altro,
        esiti=esiti(voci),
        dal=domanda.giorno_di(voci[-1]) if voci else None,
        altalena=altalena(
            [
                (PASSO_DELL_ESITO[voce.outcome], _racconto(voce, domanda))
                for voce in reversed(voci)
            ]
        ),
        triangoli_vinti=sum(voce.racks_won for voce in voci),
        triangoli_persi=sum(voce.racks_lost for voce in voci),
        all_ultimo=esiti(finite_all_ultimo(voci)),
        discipline=per_disciplina(voci),
        ultime=[
            PartitaFraNoi(voce=voce, giorno=domanda.giorno_di(voce))
            for voce in voci[:ULTIME]
        ],
    )


def partite_fra(user_id: int, altro_id: int) -> Sequence[MatchEntry]:
    """Le partite a due fra i due giocatori, dall'ultima finita."""
    voci = [
        voce
        for voce in partite_di(user_id, HistoryFilters(opponent_id=altro_id))
        if not voce.is_trio
    ]
    return sorted(voci, key=lambda voce: voce.ended_at, reverse=True)


def _racconto(voce: MatchEntry, domanda: Domanda) -> str:
    return _(
        "%(giorno)s: %(mio)s–%(suo)s",
        giorno=format_date(domanda.giorno_di(voce), "d MMM y"),
        mio=voce.my_score,
        suo=voce.opponent_score,
    )
