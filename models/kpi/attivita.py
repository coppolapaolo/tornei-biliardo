"""Il registro delle attività: chi ha usato che cosa, e quando (ADR-100).

Ogni funzione dell'app che interessa ai KPI è **una voce** di `_FATTI`: da dove
si legge chi l'ha usata e in che giorno. Prima attività, ritorno e uso delle
funzioni si ricavano da qui, quindi una funzione nuova si aggiunge con una voce
e nessuna pagina deve ricordarsi di contare.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import exists, or_, select

from models.base import db
from models.certificazione import Vista
from models.challenge.models import ChallengeAttempt
from models.competition.gara_bye_challenge import GaraByeChallenge
from models.competition.models import Gara, Inscription
from models.demand.models import DemandSignal
from models.exam.models import ExamAttempt
from models.kpi.calendario import giorno_locale
from models.kpi.presenze import Presenza, presenze_in_gara, presenze_in_sfida
from models.training_sheet.models import TrainingSession
from models.user.models import User
from models.user.role_enum import UserRole


class Funzione(Enum):
    """Le funzioni dell'app di cui si misura l'uso."""

    GARA = "gara"
    ISCRIZIONE = "iscrizione"
    ORGANIZZA = "organizza"
    SFIDA = "sfida"
    ALLENAMENTO = "allenamento"
    SCHEDA = "scheda"
    ESAME = "esame"
    RICHIESTA_GARA = "richiesta_gara"


@dataclass(frozen=True)
class Attivita:
    """Una persona ha usato una funzione in un giorno."""

    user_id: int
    funzione: Funzione
    giorno: date


#: Chi e in che giorno.
Fatti = Iterable[Tuple[int, date]]


def leggi_attivita(dal: Optional[datetime] = None) -> List[Attivita]:
    """Le attività delle persone vere, da ``dal`` in poi, senza ripetizioni.

    Dieci prove nello stesso giorno sono un'attività sola: qui interessa se
    qualcuno usa una funzione, non quanto.
    """
    persone = persone_vere()
    return [
        Attivita(user_id, funzione, giorno)
        for funzione, fatti in _FATTI.items()
        for user_id, giorno in set(fatti(dal))
        if user_id in persone
    ]


def persone_vere() -> Dict[int, date]:
    """Gli account che contano nei KPI, con il giorno di iscrizione.

    Fuori l'amministratore, che lavora sull'app invece di usarla, gli account
    eliminati, i fittizi delle prove (ADR-058) e i non ancora registrati
    (ADR-085), che si contano a parte.
    """
    righe = db.session.execute(
        select(User.id, User.created_at).where(
            User.role != UserRole.ADMIN.value,
            User.deleted_at.is_(None),
            User.is_fittizio.is_(False),
            User.is_placeholder.is_(False),
        )
    )
    return {user_id: giorno_locale(nato) for user_id, nato in righe}


def non_registrati() -> Set[int]:
    """I giocatori che giocano ma non hanno ancora un account (ADR-085)."""
    righe = db.session.execute(
        select(User.id).where(User.is_placeholder.is_(True), User.deleted_at.is_(None))
    )
    return set(righe.scalars())


def _di_partite(presenze: Iterable[Presenza]) -> Fatti:
    return ((p.user_id, p.giorno) for p in presenze)


def _di_tabella(
    chi: Any, quando: Any, *condizioni: Any
) -> Callable[[Optional[datetime]], Fatti]:
    """La voce di una funzione che si legge da una tabella sola."""

    def leggi(dal: Optional[datetime]) -> Fatti:
        query = select(chi, quando).where(
            chi.isnot(None), quando.isnot(None), *condizioni
        )
        if dal is not None:
            query = query.where(quando >= dal)
        return ((uid, giorno_locale(t)) for uid, t in db.session.execute(query))

    return leggi


_GARE_VERE = select(Gara.id).where(Gara.is_prova.is_(False), Gara.deleted_at.is_(None))

_FATTI: Dict[Funzione, Callable[[Optional[datetime]], Fatti]] = {
    Funzione.GARA: lambda dal: _di_partite(presenze_in_gara(dal)),
    # Solo chi si iscrive da sé: farsi iscrivere non è usare l'app.
    Funzione.ISCRIZIONE: _di_tabella(
        Inscription.user_id,
        Inscription.created_at,
        Inscription.gara_id.in_(_GARE_VERE),
        or_(
            Inscription.inscribed_by_id.is_(None),
            Inscription.inscribed_by_id == Inscription.user_id,
        ),
    ),
    Funzione.ORGANIZZA: _di_tabella(
        Gara.director_id, Gara.created_at, Gara.id.in_(_GARE_VERE)
    ),
    Funzione.SFIDA: lambda dal: _di_partite(presenze_in_sfida(Vista.TUTTE, dal)),
    # Le prove dentro una scheda sono della scheda, quelle al posto della X
    # sono della gara.
    Funzione.ALLENAMENTO: _di_tabella(
        ChallengeAttempt.user_id,
        ChallengeAttempt.attempted_at,
        ChallengeAttempt.training_entry_id.is_(None),
        ~exists().where(GaraByeChallenge.challenge_attempt_id == ChallengeAttempt.id),
    ),
    Funzione.SCHEDA: _di_tabella(TrainingSession.user_id, TrainingSession.started_at),
    Funzione.ESAME: _di_tabella(ExamAttempt.user_id, ExamAttempt.started_at),
    Funzione.RICHIESTA_GARA: _di_tabella(DemandSignal.user_id, DemandSignal.created_at),
}
