"""«Trova un avversario»: chi gioca vicino, e in che giorni ci siete tutti e due."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, FrozenSet, List, Optional, Sequence, Tuple

from babel.lists import format_list
from flask_babel import format_date, get_locale
from flask_babel import gettext as _

from models.base import utc_now
from models.individual_match.availability_service import AvailabilityService
from models.individual_match.quick_match_service import QuickMatchService
from models.location.models import UserLocationAvailability
from models.location.vicino import Luogo, luoghi_delle_sale, testo_km
from models.location.zona import Zona
from models.partite.lettura import partite_di
from models.sfide.proporre import (
    GIORNI,
    ORARIO_PROPOSTO,
    PREAVVISO,
    giorni_dichiarati,
    giorni_di,
)
from models.statistiche.domanda import Domanda
from models.status_enum import _StrEnum
from models.user.models import User
from utils.geo import haversine_km
from utils.local_time import to_local_naive

#: Quanti giocatori si mostrano: per gli altri c'è la ricerca per nome.
MASSIMO = 30
#: Quante partite fra i due si ricordano accanto al nome.
ULTIME = 5
#: Un lunedì qualunque: serve a scrivere i nomi dei giorni.
_UN_LUNEDI = date(2024, 1, 1)


class Mostra(_StrEnum):
    INSIEME = "insieme"
    VICINI = "vicini"
    NUOVI = "nuovi"

    @property
    def nome(self) -> str:
        return {
            Mostra.INSIEME: _("Quando ci sono anch'io"),
            Mostra.VICINI: _("Più vicini"),
            Mostra.NUOVI: _("Mai sfidati"),
        }[self]

    @classmethod
    def da_valore(cls, valore: Optional[str]) -> Optional["Mostra"]:
        return next((m for m in cls if m.value == valore), None)


@dataclass(frozen=True)
class GiornoDellaSettimana:
    #: 0 è domenica, come nelle disponibilità.
    numero: int
    iniziale: str
    nome: str


@dataclass(frozen=True)
class Presenza:
    """Una sala dove il giocatore ha detto di esserci."""

    sala: str
    km: Optional[float]
    giorni: FrozenSet[int]
    dalle: Optional[time]
    alle: Optional[time]

    @property
    def distanza(self) -> Optional[str]:
        return None if self.km is None else testo_km(self.km)

    @property
    def fascia(self) -> Optional[str]:
        if self.dalle is None or self.alle is None:
            return None
        return f"{self.dalle:%H:%M}–{self.alle:%H:%M}"


@dataclass(frozen=True)
class Candidato:
    giocatore: User
    #: Dalla sala più vicina; vuote se non ha detto dove gioca.
    presenze: List[Presenza]
    giorni: FrozenSet[int]
    comuni: FrozenSet[int]
    #: Com'è andata le ultime volte, dalla più vecchia: «won», «lost», «tie».
    ultime: List[str]
    #: La sala e l'ora da cui parte la proposta, se si possono indovinare.
    sala: Optional[str]
    quando: Optional[datetime]

    @property
    def km(self) -> float:
        """La distanza su cui si ordina: chi non si sa dov'è va in fondo."""
        distanze = [p.km for p in self.presenze if p.km is not None]
        return min(distanze, default=float("inf"))

    @property
    def comuni_scritti(self) -> str:
        return scrivi_giorni(self.comuni)

    @property
    def giorni_scritti(self) -> str:
        return scrivi_giorni(self.giorni)


@dataclass(frozen=True)
class Ricerca:
    testo: str
    mostra: Mostra
    miei_giorni: FrozenSet[int]
    candidati: List[Candidato]

    @property
    def miei_giorni_scritti(self) -> str:
        return scrivi_giorni(self.miei_giorni)


def trova(
    domanda: Domanda,
    zona: Optional[Zona],
    mostra: Optional[Mostra] = None,
    testo: str = "",
) -> Ricerca:
    """Gli avversari possibili di chi legge.

    Senza ``testo`` sono quelli che hanno detto dove giocano, dentro la zona.
    Con ``testo`` si cerca per nome del giocatore o della sala, dappertutto e
    anche fra chi non ha detto niente.
    """
    testo = testo.strip()
    miei_giorni = giorni_dichiarati([domanda.user_id])[domanda.user_id]
    candidati = _candidati(domanda, zona, miei_giorni, testo)
    if testo:
        return Ricerca(testo, Mostra.VICINI, miei_giorni, candidati[:MASSIMO])

    if zona is not None and zona.centro is not None:
        candidati = [
            c for c in candidati if c.km <= zona.raggio_km or c.km == float("inf")
        ]
    insieme = sorted(
        (c for c in candidati if c.comuni), key=lambda c: (-len(c.comuni), c.km)
    )
    if mostra is None:
        mostra = Mostra.INSIEME if insieme else Mostra.VICINI
    scelti = {
        Mostra.INSIEME: insieme,
        Mostra.VICINI: candidati,
        Mostra.NUOVI: [c for c in candidati if not c.ultime],
    }[mostra]
    return Ricerca(testo, mostra, miei_giorni, scelti[:MASSIMO])


def settimana() -> List[GiornoDellaSettimana]:
    """I sette giorni da lunedì, coi nomi nella lingua di chi legge."""
    giorni = [_UN_LUNEDI + timedelta(days=n) for n in range(7)]
    return [
        GiornoDellaSettimana(
            numero=g.isoweekday() % 7,
            iniziale=format_date(g, "EEEEE"),
            nome=format_date(g, "EEEE"),
        )
        for g in giorni
    ]


def scrivi_giorni(giorni: FrozenSet[int]) -> str:
    """«martedì e giovedì», nella lingua di chi legge."""
    if len(giorni) == 7:
        return _("tutti i giorni")
    nomi = [g.nome for g in settimana() if g.numero in giorni]
    return format_list(nomi, locale=get_locale())


def _candidati(
    domanda: Domanda, zona: Optional[Zona], miei_giorni: FrozenSet[int], testo: str
) -> List[Candidato]:
    """Tutti quelli che corrispondono, dal più vicino."""
    luoghi = luoghi_delle_sale(solo_vicine=False)
    centro = zona.centro if zona is not None else None
    giocatori: Dict[int, User] = {}
    presenze: Dict[int, List[Presenza]] = defaultdict(list)
    for voce, giocatore in AvailabilityService.get_declared_availabilities(
        exclude_user_id=domanda.user_id
    ):
        giocatori[giocatore.id] = giocatore
        presenze[giocatore.id].append(
            _presenza(voce, luoghi[voce.billiard_hall_id], centro)
        )
    if testo:
        giocatori = _corrispondono(testo, giocatori, presenze)

    storia = _ultime_con(domanda.user_id)
    adesso = to_local_naive(utc_now(), domanda.fuso)
    candidati = [
        _candidato(g, presenze[g.id], miei_giorni, storia[g.id], adesso)
        for g in giocatori.values()
        if g.id != domanda.user_id
        and not g.is_placeholder
        and QuickMatchService.can_be_opponent(g)
    ]
    return sorted(candidati, key=lambda c: (c.km, c.giocatore.username.lower()))


def _corrispondono(
    testo: str, giocatori: Dict[int, User], presenze: Dict[int, List[Presenza]]
) -> Dict[int, User]:
    cercato = testo.lower()
    nella_sala = {
        id_: giocatore
        for id_, giocatore in giocatori.items()
        if any(cercato in p.sala.lower() for p in presenze[id_])
    }
    per_nome = (
        User.query.filter(User.username.icontains(testo, autoescape=True))
        .order_by(User.username)
        .limit(2 * MASSIMO)
    )
    return {**nella_sala, **{giocatore.id: giocatore for giocatore in per_nome}}


def _presenza(
    voce: UserLocationAvailability,
    luogo: Luogo,
    centro: Optional[Tuple[float, float]],
) -> Presenza:
    km = None
    if centro and luogo.latitude is not None and luogo.longitude is not None:
        km = haversine_km(*centro, luogo.latitude, luogo.longitude)
    return Presenza(
        sala=luogo.nome,
        km=km,
        giorni=giorni_di(voce),
        dalle=voce.preferred_time_start,
        alle=voce.preferred_time_end,
    )


def _candidato(
    giocatore: User,
    presenze: Sequence[Presenza],
    miei_giorni: FrozenSet[int],
    ultime: List[str],
    adesso: datetime,
) -> Candidato:
    vicine = sorted(presenze, key=lambda p: float("inf") if p.km is None else p.km)
    giorni = frozenset().union(*(p.giorni for p in vicine))
    comuni = giorni & miei_giorni
    prima = _prima_occasione(vicine, comuni or giorni, adesso)
    return Candidato(
        giocatore=giocatore,
        presenze=vicine,
        giorni=giorni,
        comuni=comuni,
        ultime=ultime,
        sala=prima[0].sala if prima else None,
        quando=prima[1] if prima else None,
    )


def _prima_occasione(
    presenze: Sequence[Presenza], giorni: FrozenSet[int], adesso: datetime
) -> Optional[Tuple[Presenza, datetime]]:
    """Il primo giorno buono, all'ora in cui comincia a esserci.

    Un giorno in più della settimana: se è oggi ma è già tardi, vale fra sette.
    """
    for fra in range(GIORNI + 1):
        giorno = adesso.date() + timedelta(days=fra)
        numero = giorno.isoweekday() % 7
        for presenza in presenze:
            quando = datetime.combine(giorno, presenza.dalle or ORARIO_PROPOSTO)
            if (
                numero in giorni
                and numero in presenza.giorni
                and quando - adesso >= PREAVVISO
            ):
                return presenza, quando
    return None


def _ultime_con(user_id: int) -> Dict[int, List[str]]:
    """Gli ultimi esiti con ogni avversario, gare comprese."""
    esiti: Dict[int, List[str]] = defaultdict(list)
    for voce in partite_di(user_id):
        if len(voce.opponent_ids) == 1 and not voce.is_trio:
            esiti[voce.opponent_ids[0]].append(voce.outcome)
    return defaultdict(
        list, {id_: tutti[:ULTIME][::-1] for id_, tutti in esiti.items()}
    )
