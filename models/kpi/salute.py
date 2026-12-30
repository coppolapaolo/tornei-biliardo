"""La pagina «Salute»: il sito sta bene? (ADR-127)"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from flask import current_app
from sqlalchemy import func, select

from models.base import db, utc_now
from models.grafici.tempi import Tempi, tempi
from models.kpi.calendario import istante
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.gare_e_sfide import AvvisiAccesi, avvisi_accesi
from models.salute.consegne import Canale
from models.salute.lavori import Esito, leggi_esiti
from models.salute.misura import LIMITE_SECONDI
from models.salute.models import (
    TUTTE,
    ErroriDelGiorno,
    MancataConsegna,
    TempiDelGiorno,
)
from models.visite.pagine import Pagina

#: Quanti giorni si disegnano, e su quanti si contano errori e consegne.
GIORNI_DEI_TEMPI = 14
GIORNI_DEGLI_ERRORI = 7
#: «Chi gioca», per la quota degli avvisi accesi.
GIORNI_DI_GIOCO = 90
_RIGHE = 8


@dataclass(frozen=True)
class PaginaLenta:
    pagina: Pagina
    lente: int
    richieste: int


@dataclass(frozen=True)
class RigaErrore:
    stato: int
    #: ``None`` se l'indirizzo non è di nessuna pagina.
    pagina: Optional[Pagina]
    da: Optional[Pagina]
    volte: int
    ultimo: date


@dataclass(frozen=True)
class PaginaSalute:
    #: ``None`` se non si è ancora misurato niente.
    tempi: Optional[Tempi]
    lente: List[PaginaLenta]
    errori: List[RigaErrore]
    lavori: List[Esito]
    #: Quante non sono partite, per canale.
    mancate: Dict[Canale, int]
    avvisi: AvvisiAccesi


def pagina_salute(oggi: Optional[date] = None) -> PaginaSalute:
    oggi = oggi or oggi_in_italia()
    dal = oggi - timedelta(days=GIORNI_DEGLI_ERRORI)
    return PaginaSalute(
        tempi=_tempi(oggi - timedelta(days=GIORNI_DEI_TEMPI)),
        lente=_pagine_lente(dal),
        errori=_errori(dal),
        lavori=_lavori(),
        mancate=_mancate(dal),
        avvisi=avvisi_accesi(istante(oggi - timedelta(days=GIORNI_DI_GIOCO))),
    )


def quanti_problemi(oggi: Optional[date] = None) -> int:
    """I lavori da guardare, e le pagine andate in errore ieri."""
    ieri = (oggi or oggi_in_italia()) - timedelta(days=1)
    guaste = db.session.scalar(
        select(func.count(ErroriDelGiorno.endpoint.distinct())).where(
            ErroriDelGiorno.giorno == ieri, ErroriDelGiorno.stato >= 500
        )
    )
    return sum(e.va_guardato for e in _lavori()) + (guaste or 0)


def _lavori() -> List[Esito]:
    return leggi_esiti(Path(current_app.config["JOBS_DIR"]), utc_now())


def _tempi(dal: date) -> Optional[Tempi]:
    righe = db.session.execute(
        select(TempiDelGiorno.giorno, TempiDelGiorno.mediana, TempiDelGiorno.p95)
        .where(TempiDelGiorno.endpoint == TUTTE, TempiDelGiorno.giorno >= dal)
        .order_by(TempiDelGiorno.giorno)
    ).all()
    if not righe:
        return None
    return tempi([(g, mediana, p95) for g, mediana, p95 in righe], LIMITE_SECONDI)


def _pagine_lente(dal: date) -> List[PaginaLenta]:
    lente = func.sum(TempiDelGiorno.lente)
    righe = db.session.execute(
        select(TempiDelGiorno.endpoint, lente, func.sum(TempiDelGiorno.richieste))
        .where(TempiDelGiorno.endpoint != TUTTE, TempiDelGiorno.giorno >= dal)
        .group_by(TempiDelGiorno.endpoint)
        .having(lente > 0)
        .order_by(lente.desc())
        .limit(_RIGHE)
    )
    return [PaginaLenta(Pagina(e), n, su) for e, n, su in righe]


def _errori(dal: date) -> List[RigaErrore]:
    """Prima quelli del server, poi i più frequenti."""
    volte = func.sum(ErroriDelGiorno.volte)
    righe = db.session.execute(
        select(
            ErroriDelGiorno.stato,
            ErroriDelGiorno.endpoint,
            ErroriDelGiorno.da_endpoint,
            volte,
            func.max(ErroriDelGiorno.giorno),
        )
        .where(ErroriDelGiorno.giorno >= dal)
        .group_by(
            ErroriDelGiorno.stato,
            ErroriDelGiorno.endpoint,
            ErroriDelGiorno.da_endpoint,
        )
        .order_by((ErroriDelGiorno.stato >= 500).desc(), volte.desc())
        .limit(_RIGHE)
    )
    return [
        RigaErrore(
            stato=stato,
            pagina=Pagina(endpoint) if endpoint else None,
            da=Pagina(da) if da else None,
            volte=n,
            ultimo=ultimo,
        )
        for stato, endpoint, da, n, ultimo in righe
    ]


def _mancate(dal: date) -> Dict[Canale, int]:
    righe = db.session.execute(
        select(MancataConsegna.canale, func.count())
        .where(MancataConsegna.created_at >= istante(dal))
        .group_by(MancataConsegna.canale)
    )
    contate = {canale: n for canale, n in righe}
    return {canale: contate.get(canale.value, 0) for canale in Canale}
