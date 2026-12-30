"""«Come va» una sala: chi ci gioca, quando e dove. Solo numeri, mai nomi.

Le regole sono funzioni pure sulle presenze di `models/kpi/presenze.py`; i
giorni e le ore sono quelli dell'orologio della sala (`models/kpi/calendario`),
quindi il gestore e l'amministratore leggono gli stessi numeri.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import DefaultDict, Dict, List, Optional, Sequence, Set, Tuple

from models.grafici.linea import Campione, Linea, linea
from models.grafici.settimana import Settimana, settimana
from models.kpi.calendario import ora_locale
from models.kpi.presenze import Presenza
from models.statistiche.domanda import MIN_PARTITE

#: Le fasce della ruota: l'ora a cui comincia ognuna. L'ultima arriva alle sei
#: del mattino dopo, che è ancora la sera prima.
FASCE = (time(6), time(17), time(20), time(22))
ALBA = time(6)
#: Chi viene un giorno solo non è mai abituale, nemmeno nel primo mese.
MIN_GIORNI_ABITUALE = 2


@dataclass(frozen=True)
class Frequenza:
    abituali: int
    ogni_tanto: int
    una_volta: int

    @property
    def persone(self) -> int:
        return self.abituali + self.ogni_tanto + self.una_volta


@dataclass(frozen=True)
class Persone:
    questo_mese: int
    #: Le stesse persone diverse, nello stesso numero di giorni del mese prima.
    mese_prima: int
    primo_del_mese_prima: date
    linea: Optional[Linea]


@dataclass(frozen=True)
class Quando:
    ruota: Settimana
    #: Il giorno e la fascia con più partite.
    pieno: Tuple[int, int]
    settimane: float

    def a_settimana(self, quante: int) -> float:
        return quante / self.settimane


@dataclass(frozen=True)
class Composizione:
    di_gara: int
    sfide: int

    @property
    def partite(self) -> int:
        return self.di_gara + self.sfide

    @property
    def quota_di_gara(self) -> Optional[int]:
        if self.partite < MIN_PARTITE:
            return None
        return round(self.di_gara / self.partite * 100)


@dataclass(frozen=True)
class Tavolo:
    nome: str
    partite: int
    #: Quanto è carico il panno, su cento.
    tono: int


def serata(presenza: Presenza) -> date:
    """Il giorno in cui si è giocato: fino alle sei è ancora la sera prima."""
    tardi = ora_locale(presenza.quando) < ALBA
    return presenza.giorno - timedelta(days=1) if tardi else presenza.giorno


def fascia(ora: time) -> int:
    if ora < ALBA:
        return len(FASCE) - 1
    return max(i for i, inizio in enumerate(FASCE) if ora >= inizio)


def persone(presenze: Sequence[Presenza], oggi: date, mesi: Optional[int]) -> Persone:
    """Le persone diverse, mese per mese; ``mesi`` ``None`` è «da sempre».

    Il mese in corso si confronta con gli **stessi giorni** di quello prima:
    contro un mese intero sembrerebbe un calo fino all'ultimo giorno.
    """
    per_mese: DefaultDict[date, Set[int]] = defaultdict(set)
    prima: Set[int] = set()
    questo = oggi.replace(day=1)
    scorso = _mese_prima(questo)
    for presenza in presenze:
        giorno = serata(presenza)
        per_mese[giorno.replace(day=1)].add(presenza.user_id)
        if scorso <= giorno < questo and giorno.day <= oggi.day:
            prima.add(presenza.user_id)
    lista = _mesi_fino_a(questo, min(per_mese, default=questo), mesi)
    return Persone(
        questo_mese=len(per_mese[questo]),
        mese_prima=len(prima),
        primo_del_mese_prima=scorso,
        linea=linea([Campione(m, len(per_mese[m])) for m in lista]),
    )


def _mese_prima(primo: date) -> date:
    return (primo - timedelta(days=1)).replace(day=1)


def _mesi_fino_a(ultimo: date, primo: date, quanti: Optional[int]) -> List[date]:
    """I mesi fino a ``ultimo``, mai prima di quello in cui si è cominciato."""
    lista = [ultimo]
    while lista[0] > primo and (quanti is None or len(lista) < quanti):
        lista.insert(0, _mese_prima(lista[0]))
    return lista


def frequenza(presenze: Sequence[Presenza], oggi: date) -> Frequenza:
    """Chi viene spesso, ogni tanto, una volta sola.

    Abituale è chi in media viene almeno un giorno al mese, contando i mesi da
    quando nel periodo si è cominciato a giocare.
    """
    giorni: DefaultDict[int, Set[date]] = defaultdict(set)
    for presenza in presenze:
        giorni[presenza.user_id].add(serata(presenza))
    if not giorni:
        return Frequenza(0, 0, 0)
    primo = min(min(date_) for date_ in giorni.values())
    mesi = round((oggi - primo).days / 30.4)
    soglia = max(MIN_GIORNI_ABITUALE, mesi)
    conti = Counter(
        "abituali" if len(d) >= soglia else "una" if len(d) == 1 else "tanto"
        for d in giorni.values()
    )
    return Frequenza(conti["abituali"], conti["tanto"], conti["una"])


def quando(presenze: Sequence[Presenza], oggi: date) -> Quando:
    """Le partite per giorno della settimana e fascia dell'ora in cui finiscono."""
    una_per_partita = {p.partita: p for p in presenze}.values()
    caselle = Counter(
        (serata(p).weekday(), fascia(ora_locale(p.quando))) for p in una_per_partita
    )
    primo = min(serata(p) for p in una_per_partita)
    return Quando(
        ruota=settimana(caselle, len(FASCE)),
        pieno=min(caselle, key=lambda casella: (-caselle[casella], casella)),
        settimane=max(1.0, ((oggi - primo).days + 1) / 7),
    )


def composizione(presenze: Sequence[Presenza]) -> Composizione:
    tipi = Counter(tipo for tipo, _id in {p.partita for p in presenze})
    return Composizione(di_gara=tipi["gara"], sfide=tipi["sfida"])


def tavoli(nomi: Sequence[str], usati: Dict[str, int]) -> List[Tavolo]:
    """I tavoli della sala, più quelli usati in gara e non in elenco."""
    massimo = max([1, *usati.values()])
    tutti = [*nomi, *sorted(set(usati) - set(nomi))]
    return [
        Tavolo(nome, usati.get(nome, 0), round(usati.get(nome, 0) / massimo * 100))
        for nome in tutti
    ]


def alla_prima_volta(tutte: Sequence[Presenza]) -> Dict[int, Presenza]:
    """Per ogni persona, la prima partita di sempre in questa sala."""
    prime: Dict[int, Presenza] = {}
    for presenza in sorted(tutte, key=lambda p: p.quando):
        prime.setdefault(presenza.user_id, presenza)
    return prime
