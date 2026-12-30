"""La storia di una persona nell'app: che cosa fa, e quando (ADR-125).

Come la cronaca, non dice con quale risultato.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Set

from models.grafici.file_di_punti import SETTIMANE, FileDiPunti, file_di_punti
from models.kpi.attivita import Funzione, leggi_fatti, persone_vere
from models.kpi.calendario import SETTIMANA, giorno_locale, istante
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.cronaca import Voce, racconta
from models.kpi.persone import Segmento, segmento_di

#: Quante delle ultime cose si mostrano.
ULTIME = 8


@dataclass(frozen=True)
class Storia:
    iscritto: date
    segmento: Segmento
    #: In quanti giorni ha fatto qualcosa, da sempre.
    giorni: int
    anno: FileDiPunti
    ultime: List[Voce]


def storia_di(user_id: int, oggi: Optional[date] = None) -> Optional[Storia]:
    """``None`` per chi non conta: amministratori, fittizi, non registrati."""
    iscritto = persone_vere().get(user_id)
    if iscritto is None:
        return None
    oggi = oggi or oggi_in_italia()
    fatti = [f for f in leggi_fatti() if f.user_id == user_id]
    un_anno_fa = oggi - SETTIMANA * SETTIMANE + timedelta(days=1)

    per_funzione: Dict[Funzione, Set[date]] = defaultdict(set)
    for f in fatti:
        per_funzione[f.funzione].add(giorno_locale(f.quando))
    tutti = {giorno for giorni in per_funzione.values() for giorno in giorni}
    dell_anno = {
        funzione: {g for g in giorni if un_anno_fa <= g <= oggi}
        for funzione, giorni in per_funzione.items()
    }
    return Storia(
        iscritto=iscritto,
        segmento=segmento_di(iscritto, max(tutti, default=None), oggi),
        giorni=len(tutti),
        anno=file_di_punti(
            [(f, dell_anno[f]) for f in Funzione if dell_anno.get(f)], oggi
        ),
        ultime=racconta(fatti, istante(un_anno_fa))[:ULTIME],
    )
