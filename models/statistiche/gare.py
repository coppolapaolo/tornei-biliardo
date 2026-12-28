"""La sezione «Gare»: dove si arriva, gara per gara.

Conta le gare **concluse** di cui la vista mostra almeno una partita: così chi
ha detto «non ho giocato» (ADR-093) non trova nemmeno il piazzamento.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, Dict, List, Mapping, Optional, Sequence

from flask_babel import format_date
from flask_babel import gettext as _

from models.grafici.scala import Scala, Segno, scala
from models.partite.conteggio import Esiti
from models.partite.voce import MatchEntry
from models.statistiche.partite import esiti

#: Quante gare si elencano.
ULTIME_GARE = 6
#: Sotto questo numero di gare non si dice in media davanti a quanti si arriva.
MIN_GARE = 5
PODIO = (1, 2, 3)

#: Per ogni gara conclusa, il posto mostrato di ogni giocatore.
Classifiche = Mapping[int, Mapping[int, int]]


@dataclass(frozen=True)
class Piazzamento:
    gara_id: int
    nome: str
    giorno: date
    posto: int
    pari_merito: bool
    giocatori: int
    #: Quanti sono arrivati **dopo**: chi è a pari merito non è dietro.
    dietro: int

    @property
    def quota(self) -> float:
        """La parte degli altri giocatori arrivata dopo, da 0 a 1."""
        return self.dietro / (self.giocatori - 1)

    @property
    def medaglia(self) -> Optional[int]:
        return self.posto if self.posto in PODIO else None


@dataclass(frozen=True)
class Gare:
    #: Dalla più vecchia.
    piazzamenti: List[Piazzamento]
    scala: Optional[Scala]
    #: In media, davanti a quanti altri si arriva, su cento.
    davanti_a: Optional[int]
    podi: Dict[int, int]
    migliore: Optional[Piazzamento]
    in_gara: Esiti
    nelle_sfide: Esiti

    @property
    def ultime(self) -> List[Piazzamento]:
        return self.piazzamenti[: -ULTIME_GARE - 1 : -1]


def sezione_gare(
    voci: Sequence[MatchEntry],
    classifiche: Classifiche,
    user_id: int,
    giorno_di: Callable[[MatchEntry], date],
) -> Gare:
    arrivi = piazzamenti(voci, classifiche, user_id, giorno_di)
    return Gare(
        piazzamenti=arrivi,
        scala=scala(
            [Segno(p.giorno, p.quota, _racconto(p), p.medaglia) for p in arrivi]
        ),
        davanti_a=(
            round(sum(p.quota for p in arrivi) / len(arrivi) * 100)
            if len(arrivi) >= MIN_GARE
            else None
        ),
        podi={posto: sum(1 for p in arrivi if p.posto == posto) for posto in PODIO},
        migliore=max(
            arrivi, key=lambda p: (p.quota, p.giocatori, p.giorno), default=None
        ),
        in_gara=esiti([v for v in voci if v.source == "tournament"]),
        nelle_sfide=esiti([v for v in voci if v.source == "individual"]),
    )


def piazzamenti(
    voci: Sequence[MatchEntry],
    classifiche: Classifiche,
    user_id: int,
    giorno_di: Callable[[MatchEntry], date],
) -> List[Piazzamento]:
    """Gli arrivi di queste voci, dalla gara più vecchia.

    Una gara con un solo classificato non ha nessuno con cui misurarsi.
    """
    una_per_gara = {v.gara_id: v for v in voci if v.gara_id is not None}
    arrivi = []
    for gara_id, voce in una_per_gara.items():
        posti = classifiche.get(gara_id, {})
        if user_id not in posti or len(posti) < 2:
            continue
        mio = posti[user_id]
        arrivi.append(
            Piazzamento(
                gara_id=gara_id,
                nome=voce.competition or "",
                giorno=giorno_di(voce),
                posto=mio,
                pari_merito=sum(1 for posto in posti.values() if posto == mio) > 1,
                giocatori=len(posti),
                dietro=sum(1 for posto in posti.values() if posto > mio),
            )
        )
    return sorted(arrivi, key=lambda p: (p.giorno, p.gara_id))


def _racconto(p: Piazzamento) -> str:
    valori = dict(
        giorno=format_date(p.giorno, "d MMM y"),
        nome=p.nome,
        posto=p.posto,
        giocatori=p.giocatori,
    )
    if p.pari_merito:
        return _(
            "%(giorno)s, %(nome)s: %(posto)s° pari merito su %(giocatori)s", **valori
        )
    return _("%(giorno)s, %(nome)s: %(posto)s° su %(giocatori)s", **valori)
