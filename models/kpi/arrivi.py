"""La pagina «Arrivi»: da dove vengono le visite, e su che pagina (ADR-126)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Mapping, Optional, Tuple

from sqlalchemy import func, select

from models.base import db
from models.campionato.models import Campionato
from models.competition.models import Gara
from models.grafici.nastri import Nastri, nastri
from models.kpi.attivita import persone_vere
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.periodo import Periodo
from models.visite.models import VisiteDelGiorno
from models.visite.pagine import Gruppo, Pagina
from models.visite.provenienza import Provenienza

#: Quante pagine d'ingresso si elencano.
PAGINE_MOSTRATE = 12


@dataclass(frozen=True)
class RigaPagina:
    pagina: Pagina
    #: Il nome della gara o del campionato, se è la pagina di uno e c'è ancora.
    di: Optional[str]
    visite: int


@dataclass(frozen=True)
class PaginaArrivi:
    totale: int
    #: Il periodo precedente, se i conteggi lo coprono per intero.
    prima: Optional[int]
    nuovi_account: int
    nastri: Nastri
    pagine: List[RigaPagina]
    #: Da quando e fino a quando si è contato; ``None`` se mai.
    dal: Optional[date]
    al: Optional[date]


def pagina_arrivi(periodo: Periodo, oggi: Optional[date] = None) -> PaginaArrivi:
    """Il periodo finisce ieri: la giornata di oggi si conta quando è finita."""
    ieri = (oggi or oggi_in_italia()) - timedelta(days=1)
    primo = periodo.primo_giorno(ieri)
    dal, al = db.session.execute(
        select(func.min(VisiteDelGiorno.giorno), func.max(VisiteDelGiorno.giorno))
    ).one()
    conti = _conti(primo, ieri)
    primo_di_prima = periodo.primo_giorno_di_prima(ieri)

    flussi: Dict[Tuple[Provenienza, Gruppo], int] = Counter()
    per_pagina: Dict[Pagina, int] = Counter()
    for (provenienza, pagina), n in conti.items():
        flussi[provenienza, pagina.gruppo] += n
        per_pagina[pagina] += n
    return PaginaArrivi(
        totale=sum(conti.values()),
        prima=(
            sum(_conti(primo_di_prima, primo - timedelta(days=1)).values())
            if dal and dal <= primo_di_prima
            else None
        ),
        nuovi_account=sum(primo <= nato <= ieri for nato in persone_vere().values()),
        nastri=nastri(flussi, list(Gruppo)),
        pagine=_con_i_nomi(Counter(per_pagina).most_common(PAGINE_MOSTRATE)),
        dal=dal,
        al=al,
    )


def _conti(dal: date, al: date) -> Mapping[Tuple[Provenienza, Pagina], int]:
    righe = db.session.execute(
        select(
            VisiteDelGiorno.provenienza,
            VisiteDelGiorno.endpoint,
            VisiteDelGiorno.oggetto_id,
            func.sum(VisiteDelGiorno.visite),
        )
        .where(VisiteDelGiorno.giorno >= dal, VisiteDelGiorno.giorno <= al)
        .group_by(
            VisiteDelGiorno.provenienza,
            VisiteDelGiorno.endpoint,
            VisiteDelGiorno.oggetto_id,
        )
    )
    return {
        (Provenienza(provenienza), Pagina(endpoint, oggetto_id)): n
        for provenienza, endpoint, oggetto_id, n in righe
    }


def _con_i_nomi(pagine: List[Tuple[Pagina, int]]) -> List[RigaPagina]:
    ids = {p.oggetto_id for p, _n in pagine if p.oggetto_id}
    nomi = {
        modello: {
            id_: nome
            for id_, nome in db.session.execute(
                select(modello.id, modello.name).where(modello.id.in_(ids))
            )
        }
        for modello in (Gara, Campionato)
    }
    return [
        RigaPagina(
            pagina=p,
            di=nomi[Campionato if "campionato" in p.endpoint else Gara].get(
                p.oggetto_id
            ),
            visite=n,
        )
        for p, n in pagine
    ]
