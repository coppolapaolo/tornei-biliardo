"""La pagina «Andamento»: una misura nel tempo, e chi c'è dietro (ADR-125)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from flask_babel import lazy_gettext as _l
from sqlalchemy import select

from models.base import db
from models.grafici.due_linee import DueLinee, due_linee
from models.kpi.attivita import Fatto, Funzione, leggi_fatti, persone_vere
from models.kpi.calendario import giorno_locale
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.chi import RigaPersona, chi_c_e_dietro
from models.kpi.periodo import Periodo
from models.user.models import User


class Misura(Enum):
    ATTIVI = "attivi"
    NUOVI = "nuovi"
    PARTITE = "partite"
    ALLENAMENTI = "allenamenti"
    GARE = "gare"

    @property
    def nome(self) -> str:
        return str(_NOMI[self])


_NOMI: Dict[Misura, Any] = {
    Misura.ATTIVI: _l("Persone attive"),
    Misura.NUOVI: _l("Nuovi account"),
    Misura.PARTITE: _l("Partite"),
    Misura.ALLENAMENTI: _l("Giornate di allenamento"),
    Misura.GARE: _l("Gare create"),
}


@dataclass(frozen=True)
class _Voce:
    """Un fatto che fa crescere la misura.

    La misura conta le ``cosa`` diverse; i nomi, le ``volta`` diverse di
    ciascuno.
    """

    user_id: int
    quando: datetime
    giorno: date
    cosa: Any
    volta: Any


@dataclass(frozen=True)
class PaginaAndamento:
    totale: int
    #: Lo stesso nel periodo precedente, se l'app c'era già per intero.
    prima: Optional[int]
    linee: DueLinee
    persone: List[RigaPersona]


def pagina_andamento(
    misura: Misura, periodo: Periodo, oggi: Optional[date] = None
) -> PaginaAndamento:
    oggi = oggi or oggi_in_italia()
    voci = _voci(misura, periodo.inizio(oggi))
    primo = periodo.primo_giorno(oggi)
    adesso = [v for v in voci if primo <= v.giorno <= oggi]
    prima = [v for v in voci if v.giorno < primo]
    confrontabile = periodo.confrontabile(oggi, persone_vere())

    punti = periodo.giorni // periodo.passo
    serie = _serie(voci, oggi, periodo.passo)
    inizi = [
        oggi - timedelta(days=(n + 1) * periodo.passo - 1)
        for n in reversed(range(punti))
    ]
    return PaginaAndamento(
        totale=_quante(adesso),
        prima=_quante(prima) if confrontabile else None,
        linee=due_linee(
            inizi,
            [serie.get(n, 0) for n in reversed(range(punti))],
            (
                [serie.get(n + punti, 0) for n in reversed(range(punti))]
                if confrontabile
                else None
            ),
        ),
        persone=chi_c_e_dietro((v.user_id, v.quando, v.volta) for v in adesso),
    )


def _quante(voci: Iterable[_Voce]) -> int:
    return len({v.cosa for v in voci})


def _serie(voci: Iterable[_Voce], oggi: date, passo: int) -> Mapping[int, int]:
    """Quante cose diverse per ogni passo, contando i passi all'indietro."""
    cose: Dict[int, Set[Any]] = defaultdict(set)
    for v in voci:
        cose[(oggi - v.giorno).days // passo].add(v.cosa)
    return {passo: len(diverse) for passo, diverse in cose.items()}


def _voci(misura: Misura, dal: datetime) -> List[_Voce]:
    if misura is Misura.NUOVI:
        return _nuovi(dal)
    funzioni, cosa_e_volta = _REGOLE[misura]
    return [
        _Voce(f.user_id, f.quando, giorno, *cosa_e_volta(f, giorno))
        for f in leggi_fatti(dal, funzioni)
        for giorno in (giorno_locale(f.quando),)
    ]


def _nuovi(dal: datetime) -> List[_Voce]:
    persone = persone_vere()
    righe = db.session.execute(
        select(User.id, User.created_at).where(User.created_at >= dal)
    )
    return [
        _Voce(user_id, quando, persone[user_id], user_id, user_id)
        for user_id, quando in righe
        if user_id in persone
    ]


#: Per ogni misura le funzioni che la fanno crescere e, di un fatto, la cosa e
#: la volta da contare.
_REGOLE: Dict[
    Misura, Tuple[Iterable[Funzione], Callable[[Fatto, date], Tuple[Any, Any]]]
] = {
    Misura.ATTIVI: (Funzione, lambda f, giorno: (f.user_id, giorno)),
    # Una partita è una, anche se i giocatori sono due.
    Misura.PARTITE: (
        (Funzione.GARA, Funzione.SFIDA),
        lambda f, _giorno: ((f.funzione, f.oggetto_id),) * 2,
    ),
    # Trenta prove in una sera sono una giornata di allenamento.
    Misura.ALLENAMENTI: (
        (Funzione.ALLENAMENTO, Funzione.SCHEDA, Funzione.ESAME),
        lambda f, giorno: ((f.user_id, giorno),) * 2,
    ),
    Misura.GARE: ((Funzione.ORGANIZZA,), lambda f, _giorno: (f.oggetto_id,) * 2),
}
