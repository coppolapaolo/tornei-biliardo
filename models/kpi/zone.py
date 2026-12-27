"""Le zone vive: il numero guida dei KPI (ADR-100).

Una zona è un gruppo di sale vicine in cui si gioca davvero. È **viva** se si
regge da sola: abbastanza persone diverse, quasi ogni settimana. Contano le
partite di gara e le sfide confermate; i non registrati si contano a parte,
perché dicono quanto la zona può ancora crescere.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Dict, FrozenSet, Iterable, List, Mapping, Set, Tuple

from models.kpi.calendario import lunedi
from models.kpi.presenze import Presenza
from models.location.vicino import Luogo
from utils.geo import haversine_km, normalizza_nome_citta

#: Le soglie sono un punto di partenza, da rivedere sui dati veri.
PERSONE_PER_SETTIMANA = 6
SETTIMANE_BUONE = 3
SETTIMANE_GUARDATE = 4
RAGGIO_KM = 30


@dataclass(frozen=True)
class Zona:
    """Un gruppo di sale vicine, con chi ci ha giocato settimana per settimana."""

    nome: str
    sale: FrozenSet[int]
    persone: Mapping[date, FrozenSet[int]]
    non_registrati: Mapping[date, FrozenSet[int]]

    def quante_persone(self, settimane: Iterable[date]) -> List[int]:
        return [len(self.persone.get(s, ())) for s in settimane]

    def settimane_buone(self, settimane: Iterable[date]) -> int:
        quante = self.quante_persone(settimane)
        return sum(n >= PERSONE_PER_SETTIMANA for n in quante)

    def e_viva(self, settimane: List[date]) -> bool:
        """Se è viva alla fine dell'ultima di ``settimane``."""
        return self.settimane_buone(settimane[-SETTIMANE_GUARDATE:]) >= SETTIMANE_BUONE


def zone(
    presenze: Iterable[Presenza],
    luoghi: Mapping[int, Luogo],
    persone: Iterable[int],
    non_registrati: Iterable[int],
) -> Tuple[List[Zona], int]:
    """Le zone in cui si è giocato, dalla più frequentata, e le partite senza sala.

    Le partite senza sala non stanno in nessuna zona: si contano, così un
    numero guida basso per mancanza di dati si riconosce.
    """
    con_sala: List[Presenza] = []
    senza_sala: Set[Tuple[str, int]] = set()
    for presenza in presenze:
        if presenza.sala_id in luoghi:
            con_sala.append(presenza)
        else:
            senza_sala.add(presenza.partita)

    persone, non_registrati = set(persone), set(non_registrati)
    trovate = [
        Zona(
            nome=luoghi[gruppo[0]].citta or luoghi[gruppo[0]].nome,
            sale=frozenset(gruppo),
            persone=_per_settimana(con_sala, gruppo, persone),
            non_registrati=_per_settimana(con_sala, gruppo, non_registrati),
        )
        for gruppo in _raggruppa(con_sala, luoghi)
    ]
    return trovate, len(senza_sala)


def _raggruppa(
    presenze: Iterable[Presenza], luoghi: Mapping[int, Luogo]
) -> List[List[int]]:
    """Dalla sala con più partite, le sale vicine; poi di nuovo con le altre.

    La prima di ogni gruppo è quella che gli dà il nome.
    """
    partite = Counter(
        sala for sala, _partita in {(p.sala_id, p.partita) for p in presenze}
    )
    # A pari partite decide l'id, così le zone non cambiano a ogni apertura.
    rimaste = sorted(partite, key=lambda sala: (-partite[sala], sala))
    gruppi: List[List[int]] = []
    while rimaste:
        centro = luoghi[rimaste[0]]
        gruppo = [s for s in rimaste if _stessa_zona(centro, luoghi[s])]
        gruppi.append(gruppo)
        rimaste = [s for s in rimaste if s not in gruppo]
    return gruppi


def _stessa_zona(centro: Luogo, altra: Luogo) -> bool:
    if centro.id == altra.id:
        return True
    if None in (centro.latitude, centro.longitude, altra.latitude, altra.longitude):
        citta = normalizza_nome_citta(centro.citta)
        return bool(citta) and citta == normalizza_nome_citta(altra.citta)
    distanza = haversine_km(
        centro.latitude, centro.longitude, altra.latitude, altra.longitude
    )
    return distanza <= RAGGIO_KM


def _per_settimana(
    presenze: Iterable[Presenza], sale: Iterable[int], chi: Set[int]
) -> Dict[date, FrozenSet[int]]:
    sale = set(sale)
    settimane: Dict[date, Set[int]] = {}
    for p in presenze:
        if p.sala_id in sale and p.user_id in chi:
            settimane.setdefault(lunedi(p.giorno), set()).add(p.user_id)
    return {settimana: frozenset(ids) for settimana, ids in settimane.items()}
