"""«Fissa una sfida»: chi si può invitare, quando, e da quali valori si parte."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, FrozenSet, List, Mapping, Sequence

from flask_babel import format_date

from models.base import utc_now
from models.individual_match.proposal_models import MatchProposal
from models.individual_match.quick_match_service import QuickMatchService
from models.individual_match.statistics_service import (
    IndividualMatchStatisticsService,
)
from models.location.models import UserLocationAvailability
from models.statistiche.domanda import Domanda
from models.user.models import User
from utils.local_time import to_local_naive

#: Quanti avversari di sempre si offrono senza cercarli.
SUGGERITI = 8
#: I giorni che si scelgono con un tocco; gli altri si scrivono.
GIORNI = 7
#: Le ore a cui di solito si gioca; le altre si scrivono.
ORARI = (time(18, 0), time(19, 0), time(20, 30), time(21, 0))
ORARIO_PROPOSTO = time(20, 30)
#: Una sfida non si propone per un'ora troppo vicina per rispondere.
PREAVVISO = timedelta(hours=2)

TUTTI_I_GIORNI = frozenset(range(7))


@dataclass(frozen=True)
class Invitabile:
    id: int
    nome: str
    #: I giorni in cui si è detto disponibile: 0 è domenica, come nel modulo
    #: delle disponibilità.
    giorni: FrozenSet[int]
    invitato: bool = False


@dataclass(frozen=True)
class Giorno:
    data: date

    @property
    def settimana(self) -> int:
        """Il giorno della settimana, con 0 per domenica."""
        return self.data.isoweekday() % 7

    @property
    def breve(self) -> str:
        return format_date(self.data, "EEE")


@dataclass(frozen=True)
class ModuloSfida:
    persone: List[Invitabile]
    giorni: List[Giorno]
    orari: Sequence[time]
    #: L'ora già scelta e quella di adesso, nel fuso di chi scrive.
    quando: datetime
    adesso: datetime
    #: Come si gioca, nella forma di `QuickMatchService.get_defaults`.
    gioco: Dict[str, Any]


def modulo_di(
    domanda: Domanda,
    invitati: Sequence[User] = (),
    gioco: Mapping[str, Any] | None = None,
) -> ModuloSfida:
    """Il modulo di chi scrive: gli invitati per primi, poi gli abituali."""
    scelti = {giocatore.id for giocatore in invitati}
    abituali = IndividualMatchStatisticsService.get_frequent_opponents(
        domanda.user_id, limit=2 * SUGGERITI
    )
    suggeriti = [
        g
        for g in abituali
        if g.id not in scelti
        and not g.is_placeholder
        and QuickMatchService.can_be_opponent(g)
    ][:SUGGERITI]
    persone = [*invitati, *suggeriti]
    giorni = giorni_dichiarati([g.id for g in persone])
    adesso = to_local_naive(utc_now(), domanda.fuso)
    return ModuloSfida(
        persone=[
            Invitabile(g.id, g.username, giorni[g.id], g.id in scelti) for g in persone
        ],
        giorni=[Giorno(domanda.oggi + timedelta(days=n)) for n in range(GIORNI)],
        orari=ORARI,
        quando=_quando_proposto(adesso),
        adesso=adesso,
        gioco={**QuickMatchService.get_defaults(domanda.user_id), **(gioco or {})},
    )


def valori_per_un_altra_data(
    proposta: MatchProposal, domanda: Domanda
) -> Dict[str, Any]:
    """I campi del modulo per chi risponde «Altra data» a ``proposta``.

    Stesso gioco e stessa sala; il giorno dopo, alla stessa ora. Il messaggio
    no: era di chi ha proposto.
    """
    formato = "free" if proposta.distance is None else "single"
    adesso = to_local_naive(utc_now(), domanda.fuso)
    il_giorno_dopo = to_local_naive(proposta.scheduled_at, domanda.fuso) + timedelta(
        days=1
    )
    return {
        "altra_data": proposta.id,
        "scheduled_at": max(il_giorno_dopo, _quando_proposto(adesso)).isoformat(
            timespec="minutes"
        ),
        "location": proposta.location_display,
        "discipline": proposta.discipline,
        "match_format": "multi" if proposta.is_multi_set else formato,
        "distance": proposta.distance,
        "match_distance": proposta.match_distance,
        "is_race_to": proposta.is_race_to,
        "break_rule": proposta.break_rule,
        "start_rule": proposta.start_rule,
        "match_description": proposta.match_description,
    }


def giorni_dichiarati(user_ids: Sequence[int]) -> Dict[int, FrozenSet[int]]:
    """In che giorni ognuno si è detto disponibile, in una sala qualunque."""
    giorni: Dict[int, FrozenSet[int]] = defaultdict(frozenset)
    for voce in UserLocationAvailability.query.filter(
        UserLocationAvailability.user_id.in_(user_ids),
        UserLocationAvailability.is_available.is_(True),
    ):
        giorni[voce.user_id] |= giorni_di(voce)
    return giorni


def giorni_di(voce: UserLocationAvailability) -> FrozenSet[int]:
    """I giorni di una disponibilità; senza giorni vale tutta la settimana."""
    dichiarati = json.loads(voce.available_days or "[]")
    return frozenset(int(giorno) for giorno in dichiarati) or TUTTI_I_GIORNI


def _quando_proposto(adesso: datetime) -> datetime:
    """Stasera, se c'è ancora il tempo di rispondere; altrimenti domani."""
    stasera = datetime.combine(adesso.date(), ORARIO_PROPOSTO)
    return stasera if stasera - adesso >= PREAVVISO else stasera + timedelta(days=1)
