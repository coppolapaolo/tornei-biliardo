"""Il registro degli accessi del server web, una richiesta per riga."""

from __future__ import annotations

import gzip
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import IO, Iterator, List, Optional
from urllib.parse import parse_qs, urlsplit

from models.kpi.calendario import giorno_locale, istante

_RIGA = re.compile(
    r'(?P<ip>\S+) \S+ \S+ \[(?P<quando>[^\]]+)\] "(?P<metodo>[A-Z]+) (?P<indirizzo>\S+)'
    r'[^"]*" (?P<stato>\d{3}) \S+ "(?P<referer>[^"]*)" "(?P<agente>[^"]*)"'
    r'(?: "(?P<vero_ip>[^"]*)")?(?: response-time=(?P<secondi>[\d.]+))?'
)
_QUANDO = re.compile(
    r"(\d{2})/(\w{3})/(\d{4}):(\d{2}):(\d{2}):(\d{2}) ([+-])(\d\d)(\d\d)"
)
#: A mano, perché `strptime` legge i mesi nella lingua del sistema.
_MESI = {
    nome: numero
    for numero, nome in enumerate(
        "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), start=1
    )
}


@dataclass(frozen=True)
class Richiesta:
    #: In UTC, come le date del database.
    quando: datetime
    ip: str
    metodo: str
    #: Senza la parte dopo il punto interrogativo.
    percorso: str
    #: Il segno `?da=` messo su un link che si vuole riconoscere.
    da: Optional[str]
    stato: int
    referer: str
    agente: str
    secondi: Optional[float]


def leggi_riga(riga: str) -> Optional[Richiesta]:
    """``None`` per le righe che non sono richieste: chi scandaglia manda di tutto."""
    campi = _RIGA.match(riga)
    if campi is None:
        return None
    quando = _istante(campi["quando"])
    if quando is None:
        return None
    try:
        indirizzo = urlsplit(campi["indirizzo"])
    except ValueError:
        return None
    vero_ip = campi["vero_ip"]
    return Richiesta(
        quando=quando,
        ip=vero_ip if vero_ip and vero_ip != "-" else campi["ip"],
        metodo=campi["metodo"],
        percorso=indirizzo.path,
        da=parse_qs(indirizzo.query).get("da", [None])[0],
        stato=int(campi["stato"]),
        referer=campi["referer"],
        agente=campi["agente"],
        secondi=float(campi["secondi"]) if campi["secondi"] else None,
    )


class Registro:
    """Le richieste di tutti i file che il server conserva, dalla più vecchia."""

    def __init__(self, percorso: Path) -> None:
        self._file = file_del_registro(percorso)
        if not self._file:
            raise FileNotFoundError(f"registro degli accessi non trovato: {percorso}")
        self._prima: Optional[datetime] = None

    def __iter__(self) -> Iterator[Richiesta]:
        for file in self._file:
            with _apri(file) as righe:
                for riga in righe:
                    richiesta = leggi_riga(riga)
                    if richiesta is not None:
                        self._prima = self._prima or richiesta.quando
                        yield richiesta

    def giorni_interi(self, al: date) -> List[date]:
        """I giorni prima di ``al`` coperti dalla mezzanotte. Si sa dopo la lettura."""
        if self._prima is None:
            return []
        giorno = giorno_locale(self._prima)
        if self._prima > istante(giorno):
            giorno += timedelta(days=1)
        return [giorno + timedelta(days=n) for n in range((al - giorno).days)]


def file_del_registro(percorso: Path) -> List[Path]:
    """``x.log.3.gz``, ``x.log.2.gz``, ``x.log.1``, ``x.log``: il numero dice l'età."""
    eta = {}
    for file in percorso.parent.glob(f"{percorso.name}*"):
        numero = file.name[len(percorso.name) :].removesuffix(".gz").lstrip(".")
        if numero.isdigit() or not numero:
            eta[file] = int(numero or 0)
    return sorted(eta, key=lambda file: -eta[file])


def _apri(file: Path) -> IO[str]:
    if file.suffix == ".gz":
        return gzip.open(file, "rt", encoding="utf-8", errors="replace")
    return file.open(encoding="utf-8", errors="replace")


def _istante(testo: str) -> Optional[datetime]:
    campi = _QUANDO.match(testo)
    if campi is None or campi[2] not in _MESI:
        return None
    giorno, _mese, anno, ore, minuti, secondi = campi.group(1, 2, 3, 4, 5, 6)
    scarto = timedelta(hours=int(campi[8]), minutes=int(campi[9]))
    locale = datetime(
        int(anno), _MESI[campi[2]], int(giorno), int(ore), int(minuti), int(secondi)
    )
    return locale - scarto if campi[7] == "+" else locale + scarto
