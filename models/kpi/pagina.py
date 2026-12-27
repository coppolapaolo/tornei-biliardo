"""La pagina dei KPI: sei mesi di fatti letti una volta e contati (ADR-100).

Legge soltanto. Ogni parte della pagina risponde a una domanda, e la domanda
esiste perché la risposta fa decidere qualcosa.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Mapping, Optional, Set, Tuple

from sqlalchemy import select

from models.base import db
from models.certificazione import Vista
from models.kpi.attivita import Attivita, leggi_attivita, non_registrati, persone_vere
from models.kpi.calendario import SETTIMANA, giorno_locale, lunedi, settimane_complete
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.disturbi import Disturbi, disturbi
from models.kpi.interventi import Interventi, leggi_interventi
from models.kpi.misure import (
    GIORNI_PER_COMINCIARE,
    Quota,
    UsoFunzione,
    attivi_per_settimana,
    chi_arriva_alla_tappa,
    chi_comincia,
    chi_torna,
    coppie_chiuse,
    uso_delle_funzioni,
)
from models.kpi.presenze import presenze_in_gara, presenze_in_sfida
from models.kpi.zone import SETTIMANE_GUARDATE, Zona, zone
from models.location.vicino import luoghi_delle_sale
from models.percorsi.fatti import prime_volte
from models.percorsi.registro import PERCORSI, Percorso, Tappa
from models.user.models import User
from models.user.session_models import UserSession

#: Quante settimane mostra ogni serie.
SETTIMANE_MOSTRATE = 12

#: Quanti mesi di iscrizioni si seguono per il ritorno, oltre a quello in corso.
MESI_SEGUITI = 6


@dataclass(frozen=True)
class RigaZona:
    """Una zona, com'è alla fine dell'ultima settimana completa."""

    nome: str
    sale: int
    persone: List[int]
    settimane_buone: int
    non_registrati: int
    viva: bool


@dataclass(frozen=True)
class RigaTappa:
    """Una tappa dei percorsi, e quanti nuovi iscritti ci arrivano (ADR-107)."""

    percorso: Percorso
    tappa: Tappa
    per_mese: Dict[date, Quota]


@dataclass(frozen=True)
class PaginaKpi:
    settimane: List[date]
    settimane_guardate: List[date]
    zone: List[RigaZona]
    zone_vive: List[int]
    senza_sala: Quota
    settimane_di_inizio: List[date]
    comincia: List[Quota]
    torna: Dict[date, Dict[int, Quota]]
    attivi: List[int]
    presenti: List[int]
    funzioni: List[UsoFunzione]
    tappe: List[RigaTappa]
    interventi: Interventi
    disturbi: Disturbi
    coppie: List[Tuple[User, User]]


def pagina_kpi(oggi: Optional[date] = None) -> PaginaKpi:
    """Tutti i numeri della pagina, calcolati adesso."""
    oggi = oggi or oggi_in_italia()
    settimane = settimane_complete(oggi, SETTIMANE_MOSTRATE)
    inizio = settimane_complete(
        oggi - timedelta(days=GIORNI_PER_COMINCIARE), SETTIMANE_MOSTRATE
    )
    primo_mese = _mesi_prima(oggi, MESI_SEGUITI)
    # Un giorno in più: `dal` è in UTC, i giorni sono italiani.
    dal = datetime.combine(primo_mese, time.min) - timedelta(days=1)

    persone = persone_vere()
    attivita = leggi_attivita(dal)
    recenti = [a for a in attivita if settimane[0] <= a.giorno < _fine(settimane)]
    comincia = chi_comincia(persone, attivita, inizio)
    arrivati = {u: nato for u, nato in persone.items() if nato >= primo_mese}
    attivi = attivi_per_settimana(recenti, settimane)

    presenze = presenze_in_gara(dal) + presenze_in_sfida(Vista.CONFERMATE, dal)
    presenze = [p for p in presenze if p.giorno < _fine(settimane)]
    trovate, senza_sala = zone(
        presenze, luoghi_delle_sale(solo_vicine=False), persone, non_registrati()
    )
    # La prima settimana mostrata guarda anche le tre che la precedono.
    storia = settimane_complete(oggi, SETTIMANE_MOSTRATE + SETTIMANE_GUARDATE - 1)

    return PaginaKpi(
        settimane=settimane,
        settimane_guardate=settimane[-SETTIMANE_GUARDATE:],
        zone=_righe(trovate, settimane[-SETTIMANE_GUARDATE:]),
        zone_vive=[
            sum(z.e_viva(storia[n : n + SETTIMANE_GUARDATE]) for z in trovate)
            for n in range(SETTIMANE_MOSTRATE)
        ],
        senza_sala=Quota(senza_sala, len({p.partita for p in presenze})),
        settimane_di_inizio=inizio,
        comincia=[comincia[s] for s in inizio],
        torna=chi_torna(arrivati, attivita, oggi),
        attivi=[attivi[s] for s in settimane],
        presenti=_presenti(settimane, persone, recenti, dal),
        funzioni=uso_delle_funzioni(recenti),
        tappe=_tappe(arrivati, oggi),
        interventi=leggi_interventi(settimane),
        disturbi=disturbi(settimane, dal),
        coppie=_con_i_nomi(
            coppie_chiuse(p for p in presenze if p.giorno >= settimane[0])
        ),
    )


def _fine(settimane: List[date]) -> date:
    """Il primo giorno dopo l'ultima settimana."""
    return settimane[-1] + SETTIMANA


def _mesi_prima(giorno: date, quanti: int) -> date:
    mesi = giorno.year * 12 + giorno.month - 1 - quanti
    return date(mesi // 12, mesi % 12 + 1, 1)


def _righe(trovate: List[Zona], settimane: List[date]) -> List[RigaZona]:
    """Le zone in cui si è giocato nelle ultime settimane: prima le vive."""
    righe = [
        RigaZona(
            nome=z.nome,
            sale=len(z.sale),
            persone=z.quante_persone(settimane),
            settimane_buone=z.settimane_buone(settimane),
            non_registrati=len(
                frozenset().union(*(z.non_registrati.get(s, ()) for s in settimane))
            ),
            viva=z.e_viva(settimane),
        )
        for z in trovate
    ]
    giocate = [r for r in righe if any(r.persone) or r.non_registrati]
    return sorted(giocate, key=lambda r: (-r.settimane_buone, -sum(r.persone), r.nome))


def _tappe(arrivati: Mapping[int, date], oggi: date) -> List[RigaTappa]:
    return [
        RigaTappa(
            percorso,
            tappa,
            chi_arriva_alla_tappa(arrivati, prime_volte(tappa.raggiunta), oggi),
        )
        for percorso in PERCORSI
        for tappa in percorso.tappe
    ]


def _presenti(
    settimane: List[date],
    persone: Mapping[int, date],
    attivita: List[Attivita],
    dal: datetime,
) -> List[int]:
    """Chi è entrato nell'app o ha fatto qualcosa, settimana per settimana.

    Servono entrambi: una partita può averla segnata il direttore mentre chi
    la giocava non apriva l'app.
    """
    presenti: Dict[date, Set[int]] = {s: set() for s in settimane}
    for a in attivita:
        presenti[lunedi(a.giorno)].add(a.user_id)
    accessi = db.session.execute(
        select(UserSession.user_id, UserSession.started_at).where(
            UserSession.started_at >= dal
        )
    )
    for user_id, quando in accessi:
        settimana = lunedi(giorno_locale(quando))
        if settimana in presenti and user_id in persone:
            presenti[settimana].add(user_id)
    return [len(presenti[s]) for s in settimane]


def _con_i_nomi(coppie: List[frozenset]) -> List[Tuple[User, User]]:
    ids = {u for coppia in coppie for u in coppia}
    utenti = {
        u.id: u
        for u in db.session.execute(select(User).where(User.id.in_(ids))).scalars()
    }
    return [
        (utenti[uno], utenti[due])
        for uno, due in map(sorted, coppie)
        if uno in utenti and due in utenti
    ]
