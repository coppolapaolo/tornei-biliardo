"""Le misure dei KPI, dai fatti del registro (ADR-100).

Funzioni pure: ricevono attività e persone, non leggono il database. Ogni quota
porta i due numeri da cui nasce, perché con pochi utenti «58%» da solo inganna
e «7 su 12» no.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, FrozenSet, Iterable, List, Mapping, Optional, Set

from models.kpi.attivita import Attivita, Funzione
from models.kpi.calendario import SETTIMANA, lunedi
from models.kpi.presenze import Presenza

#: Entro quanti giorni dall'iscrizione si deve cominciare.
GIORNI_PER_COMINCIARE = 7

#: A quante settimane dall'iscrizione si guarda se una persona c'è ancora.
SETTIMANE_DI_RITORNO = (4, 12)

#: Entro quanti giorni dall'iscrizione si guarda se una tappa è raggiunta.
GIORNI_PER_UNA_TAPPA = 30

#: Due persone giocano «quasi solo fra loro» con almeno tante sfide insieme, e
#: se queste sono almeno questa parte delle partite di **ciascuno** dei due.
SFIDE_DI_UNA_COPPIA_CHIUSA = 10
QUOTA_DI_UNA_COPPIA_CHIUSA = 0.8


@dataclass(frozen=True)
class Quota:
    """Quanti su quanti."""

    quanti: int
    su: int

    @property
    def percento(self) -> Optional[int]:
        return round(100 * self.quanti / self.su) if self.su else None


@dataclass(frozen=True)
class UsoFunzione:
    """Chi ha provato una funzione, e chi l'ha riusata in un altro giorno."""

    funzione: Funzione
    provata: int
    riusata: int


def chi_comincia(
    persone: Mapping[int, date], attivita: Iterable[Attivita], settimane: List[date]
) -> Dict[date, Quota]:
    """Per settimana di iscrizione, quanti fanno qualcosa entro 7 giorni.

    Passare solo settimane finite da almeno `GIORNI_PER_COMINCIARE` giorni:
    prima, chi è appena arrivato risulterebbe perso.
    """
    iniziati = _iniziati(persone, _giorni_per_persona(attivita))
    iscritti: Dict[date, List[int]] = defaultdict(list)
    for user_id, iscritto in persone.items():
        iscritti[lunedi(iscritto)].append(user_id)
    return {
        s: Quota(sum(u in iniziati for u in iscritti[s]), len(iscritti[s]))
        for s in settimane
    }


def chi_torna(
    persone: Mapping[int, date], attivita: Iterable[Attivita], al: date
) -> Dict[date, Dict[int, Quota]]:
    """Per mese di iscrizione, chi dopo 4 e 12 settimane fa ancora qualcosa.

    Si guarda solo chi ha cominciato, e solo quando la sua finestra è finita:
    una settimana prima e una dopo la scadenza, perché chi gioca ogni due
    settimane c'è ancora.
    """
    giorni = _giorni_per_persona(attivita)
    quote: Dict[date, Dict[int, Quota]] = {}
    for user_id in _iniziati(persone, giorni):
        iscritto = persone[user_id]
        mese = quote.setdefault(
            iscritto.replace(day=1), {n: Quota(0, 0) for n in SETTIMANE_DI_RITORNO}
        )
        for n in SETTIMANE_DI_RITORNO:
            centro = iscritto + SETTIMANA * n
            inizio, fine = centro - SETTIMANA, centro + SETTIMANA
            if fine >= al:
                continue
            tornato = any(inizio <= g <= fine for g in giorni[user_id])
            mese[n] = Quota(mese[n].quanti + tornato, mese[n].su + 1)
    return dict(sorted(quote.items()))


def chi_arriva_alla_tappa(
    persone: Mapping[int, date], raggiunta: Mapping[int, date], al: date
) -> Dict[date, Quota]:
    """Per mese di iscrizione, chi raggiunge una tappa entro 30 giorni.

    ``raggiunta`` è il giorno di ogni persona che c'è arrivata. Si guarda solo
    chi ha avuto tutti i suoi 30 giorni. Vale anche una tappa raggiunta prima
    dell'iscrizione, da non registrato (ADR-086): chi arriva la trova fatta.
    """
    limite = timedelta(days=GIORNI_PER_UNA_TAPPA)
    quote: Dict[date, Quota] = {}
    for user_id, iscritto in persone.items():
        if iscritto + limite >= al:
            continue
        mese = iscritto.replace(day=1)
        prima = quote.get(mese, Quota(0, 0))
        arrivato = raggiunta.get(user_id, date.max) <= iscritto + limite
        quote[mese] = Quota(prima.quanti + arrivato, prima.su + 1)
    return dict(sorted(quote.items()))


def uso_delle_funzioni(attivita: Iterable[Attivita]) -> List[UsoFunzione]:
    """Per ogni funzione, anche quelle mai usate, dalla più provata."""
    giorni = Counter((a.funzione, a.user_id) for a in set(attivita))
    usi = [
        UsoFunzione(
            funzione=funzione,
            provata=sum(f is funzione for f, _user in giorni),
            riusata=sum(f is funzione and n > 1 for (f, _user), n in giorni.items()),
        )
        for funzione in Funzione
    ]
    return sorted(usi, key=lambda uso: (-uso.provata, -uso.riusata))


def attivi_per_settimana(
    attivita: Iterable[Attivita], settimane: List[date]
) -> Dict[date, int]:
    """Quante persone diverse hanno fatto qualcosa, settimana per settimana."""
    attivi: Dict[date, Set[int]] = defaultdict(set)
    for a in attivita:
        attivi[lunedi(a.giorno)].add(a.user_id)
    return {s: len(attivi[s]) for s in settimane}


def coppie_chiuse(presenze: Iterable[Presenza]) -> List[FrozenSet[int]]:
    """Le coppie che giocano quasi solo fra loro.

    Può essere una coppia di amici: è un segnale da guardare, non un'accusa.
    """
    giocatori: Dict[tuple, Set[int]] = defaultdict(set)
    for p in presenze:
        giocatori[p.partita].add(p.user_id)
    totali = Counter(u for insieme in giocatori.values() for u in insieme)
    sfide = Counter(
        frozenset(insieme)
        for (tipo, _id), insieme in giocatori.items()
        if tipo == "sfida" and len(insieme) == 2
    )
    return [
        coppia
        for coppia, quante in sfide.most_common()
        if quante >= SFIDE_DI_UNA_COPPIA_CHIUSA
        and all(quante >= QUOTA_DI_UNA_COPPIA_CHIUSA * totali[u] for u in coppia)
    ]


def _giorni_per_persona(attivita: Iterable[Attivita]) -> Dict[int, Set[date]]:
    giorni: Dict[int, Set[date]] = defaultdict(set)
    for a in attivita:
        giorni[a.user_id].add(a.giorno)
    return giorni


def _iniziati(persone: Mapping[int, date], giorni: Mapping[int, Set[date]]) -> Set[int]:
    """Chi ha fatto qualcosa nei primi giorni dall'iscrizione.

    Le attività di prima non contano: sono le partite di un giocatore non
    ancora registrato, riscattate dopo (ADR-086).
    """
    limite = timedelta(days=GIORNI_PER_COMINCIARE)
    return {
        user_id
        for user_id, iscritto in persone.items()
        if any(iscritto <= g <= iscritto + limite for g in giorni.get(user_id, ()))
    }
