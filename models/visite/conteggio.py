"""Dalle richieste alle visite: chi è una persona, e dove comincia una visita."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from models.kpi.calendario import giorno_locale
from models.visite.pagine import Pagina
from models.visite.provenienza import Provenienza, provenienza_di
from models.visite.registro import Richiesta

#: Dopo tanto silenzio, chi torna comincia una visita nuova.
SILENZIO = timedelta(minutes=30)

#: Chi si dichiara un programma: motori di ricerca, anteprime dei link, controlli.
_PROGRAMMI = re.compile(
    r"bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|monitor|headless"
    r"|scan|curl|wget|python|java/|go-http|okhttp|axios|node-fetch|http-?client|^-?$",
    re.I,
)


@dataclass
class _Visita:
    """Le richieste di fila dello stesso indirizzo e dello stesso browser."""

    ultima: datetime
    ingresso: Optional[Pagina] = None
    provenienza: Provenienza = Provenienza.DIRETTA
    giorno: Optional[date] = None
    di_un_iscritto: bool = False
    si_registra: bool = False

    @property
    def conta(self) -> bool:
        # Chi si registra ed entra subito dopo è proprio l'arrivo che interessa.
        return self.ingresso is not None and (
            self.si_registra or not self.di_un_iscritto
        )


#: Le visite di un giorno, per provenienza e pagina d'ingresso.
Conti = Dict[date, "Counter[Tuple[Provenienza, Pagina]]"]


def e_un_programma(richiesta: Richiesta) -> bool:
    return _PROGRAMMI.search(richiesta.agente) is not None


def conta_visite(
    richieste: Iterable[Richiesta],
    pagina_di: Callable[[str], Optional[Pagina]],
    nostro: str,
) -> Conti:
    """Le visite di chi non è entrato con un account, giorno per giorno.

    Il registro non dice chi è entrato: lo si capisce dal fatto che vede una
    pagina riservata a chi ha un account. È una stima, e la pagina lo dice.
    """
    aperte: Dict[Tuple[str, str], _Visita] = {}
    tutte: List[_Visita] = []
    for r in richieste:
        if e_un_programma(r):
            continue
        chiave = (r.ip, r.agente)
        visita = aperte.get(chiave)
        if visita is None or r.quando - visita.ultima > SILENZIO:
            visita = aperte[chiave] = _Visita(ultima=r.quando)
            tutte.append(visita)
        visita.ultima = r.quando
        _aggiorna(visita, r, pagina_di, nostro)

    conti: Conti = {}
    for visita in tutte:
        if visita.conta and visita.giorno and visita.ingresso:
            del_giorno = conti.setdefault(visita.giorno, Counter())
            del_giorno[visita.provenienza, visita.ingresso] += 1
    return conti


def _aggiorna(
    visita: _Visita,
    r: Richiesta,
    pagina_di: Callable[[str], Optional[Pagina]],
    nostro: str,
) -> None:
    if r.metodo != "GET" or r.stato != 200:
        return
    pagina = pagina_di(r.percorso)
    if pagina is None:
        return
    visita.di_un_iscritto |= pagina.solo_per_chi_e_entrato
    visita.si_registra |= pagina.endpoint == "auth.register"
    if visita.ingresso is None and pagina.e_d_ingresso:
        visita.ingresso = pagina
        visita.provenienza = provenienza_di(r.da, r.referer, nostro)
        visita.giorno = giorno_locale(r.quando)
