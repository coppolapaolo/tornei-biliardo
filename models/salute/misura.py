"""Dalle richieste del registro ai tempi e agli errori di ogni giorno."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import DefaultDict, Iterable, List, Optional, Tuple
from urllib.parse import urlsplit

from models.kpi.calendario import giorno_locale
from models.salute.models import TUTTE
from models.visite.conteggio import e_un_programma
from models.visite.pagine import LettoreDiPagine
from models.visite.registro import Richiesta

#: Il requisito dell'app: ogni operazione finisce entro due secondi.
LIMITE_SECONDI = 2.0

#: Questi errori contano solo da una nostra pagina: vuol dire un link rotto o
#: un modulo rifiutato. Da fuori è quasi sempre chi scandaglia il web.
_DA_NOI = {400, 404}


@dataclass(frozen=True)
class Attesa:
    richieste: int
    lente: int
    mediana: float
    p95: float


@dataclass
class Misure:
    #: Per giorno e pagina; `TUTTE` le riassume.
    tempi: DefaultDict[Tuple[date, str], List[float]] = field(
        default_factory=lambda: defaultdict(list)
    )
    #: Per giorno, stato, pagina e pagina da cui si veniva.
    errori: "Counter[Tuple[date, int, str, str]]" = field(default_factory=Counter)


def misura(
    richieste: Iterable[Richiesta], pagina_di: LettoreDiPagine, nostro: str
) -> Misure:
    misure = Misure()
    for r in richieste:
        giorno = giorno_locale(r.quando)
        if r.stato >= 400:
            da = _nostra_pagina(r.referer, pagina_di, nostro)
            if r.stato >= 500 or (r.stato in _DA_NOI and da is not None):
                pagina = pagina_di(r.percorso, r.metodo)
                chiave = (pagina.endpoint if pagina else "", da or "")
                misure.errori[(giorno, r.stato, *chiave)] += 1
        elif r.secondi is not None and not e_un_programma(r):
            pagina = pagina_di(r.percorso, r.metodo)
            if pagina is not None and _si_aspetta(pagina.endpoint):
                misure.tempi[giorno, pagina.endpoint].append(r.secondi)
                misure.tempi[giorno, TUTTE].append(r.secondi)
    return misure


def riassumi(secondi: List[float]) -> Attesa:
    """``secondi`` non è mai vuoto."""
    in_ordine = sorted(secondi)
    return Attesa(
        richieste=len(in_ordine),
        lente=sum(s > LIMITE_SECONDI for s in in_ordine),
        mediana=in_ordine[(len(in_ordine) - 1) // 2],
        p95=in_ordine[(len(in_ordine) - 1) * 95 // 100],
    )


def _si_aspetta(endpoint: str) -> bool:
    """File e aggiornamenti in sottofondo non li aspetta nessuno."""
    return endpoint not in ("static", "health", "main.service_worker") and (
        not endpoint.startswith("sse.")
    )


def _nostra_pagina(
    referer: str, pagina_di: LettoreDiPagine, nostro: str
) -> Optional[str]:
    """La nostra pagina da cui si veniva, o ``None`` se si veniva da fuori."""
    try:
        da = urlsplit(referer)
        host = da.hostname
    except ValueError:
        return None
    if not nostro or host != nostro:
        return None
    pagina = pagina_di(da.path)
    return pagina.endpoint if pagina else ""
