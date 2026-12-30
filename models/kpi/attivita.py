"""Il registro delle attività: chi ha usato che cosa, e quando (ADR-100).

Ogni funzione dell'app che interessa ai KPI è **una voce** di `_FATTI`: da dove
si legge chi l'ha usata, quando e su che cosa. Prima attività, ritorno, uso
delle funzioni e cronaca si ricavano da qui, quindi una funzione nuova si
aggiunge con una voce e nessuna pagina deve ricordarsi di contare (ADR-125).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from flask_babel import lazy_gettext as _l
from sqlalchemy import exists, or_, select

from models.base import db
from models.certificazione import Vista
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.gara_bye_challenge import GaraByeChallenge
from models.competition.models import Gara, Inscription
from models.demand.models import DemandSignal
from models.exam.models import ExamAttempt
from models.feedback.models import FeedbackReport
from models.giudizio.models import GiudizioGara
from models.istruttore.models import TrainingAssignment
from models.kpi.calendario import giorno_locale
from models.kpi.presenze import Presenza, presenze_in_gara, presenze_in_sfida
from models.obiettivo.models import TrainingGoal
from models.tpa.models import TpaReferto
from models.training_sheet.models import TrainingSession
from models.user.amicizia import Amicizia
from models.user.models import User
from models.user.role_enum import UserRole


class Funzione(Enum):
    """Le funzioni dell'app di cui si misura l'uso.

    Accendere gli avvisi sul telefono non è qui: è una preferenza, e chi fa
    solo quello risulterebbe attivo.
    """

    GARA = "gara"
    ISCRIZIONE = "iscrizione"
    ORGANIZZA = "organizza"
    SFIDA = "sfida"
    ALLENAMENTO = "allenamento"
    SCHEDA = "scheda"
    ESAME = "esame"
    RICHIESTA_GARA = "richiesta_gara"
    TPA = "tpa"
    OBIETTIVO = "obiettivo"
    ESERCIZIO_CREATO = "esercizio_creato"
    SCHEDA_PROPOSTA = "scheda_proposta"
    GIUDIZIO = "giudizio"
    AMICIZIA = "amicizia"
    SEGNALAZIONE = "segnalazione"

    @property
    def nome(self) -> str:
        """Il nome mostrato, nella lingua di chi legge."""
        return str(_NOMI[self])


_NOMI: Dict[Funzione, Any] = {
    Funzione.GARA: _l("Partite di gara"),
    Funzione.ISCRIZIONE: _l("Iscrizioni a una gara"),
    Funzione.ORGANIZZA: _l("Gare organizzate"),
    Funzione.SFIDA: _l("Sfide individuali"),
    Funzione.ALLENAMENTO: _l("Allenamento con gli esercizi"),
    Funzione.SCHEDA: _l("Sedute con una scheda"),
    Funzione.ESAME: _l("Prove d'esame"),
    Funzione.RICHIESTA_GARA: _l("Richieste di una gara in zona"),
    Funzione.TPA: _l("Referti TPA"),
    Funzione.OBIETTIVO: _l("Obiettivi di allenamento"),
    Funzione.ESERCIZIO_CREATO: _l("Esercizi creati"),
    Funzione.SCHEDA_PROPOSTA: _l("Schede proposte agli allievi"),
    Funzione.GIUDIZIO: _l("Giudizi sulle gare"),
    Funzione.AMICIZIA: _l("Richieste di amicizia"),
    Funzione.SEGNALAZIONE: _l("Segnalazioni e idee sull'app"),
}


@dataclass(frozen=True)
class Fatto:
    """Una persona ha fatto una cosa, in un istante."""

    user_id: int
    funzione: Funzione
    #: In UTC.
    quando: datetime
    #: Su che cosa: la riga che lo racconta, o la gara per iscrizioni,
    #: giudizi e gare organizzate.
    oggetto_id: int


@dataclass(frozen=True)
class Attivita:
    """Una persona ha usato una funzione in un giorno."""

    user_id: int
    funzione: Funzione
    giorno: date


#: Chi, quando e su che cosa.
Righe = Iterable[Tuple[int, datetime, int]]


def leggi_fatti(
    dal: Optional[datetime] = None, funzioni: Iterable[Funzione] = Funzione
) -> List[Fatto]:
    """Quello che le persone vere hanno fatto da ``dal`` in poi, di ogni funzione."""
    persone = persone_vere()
    return [
        Fatto(user_id, funzione, quando, oggetto_id)
        for funzione in funzioni
        for user_id, quando, oggetto_id in _FATTI[funzione](dal)
        if user_id in persone
    ]


def leggi_attivita(dal: Optional[datetime] = None) -> List[Attivita]:
    """Le attività delle persone vere, da ``dal`` in poi, senza ripetizioni.

    Dieci prove nello stesso giorno sono un'attività sola: qui interessa se
    qualcuno usa una funzione, non quanto.
    """
    usi = {
        (f.user_id, f.funzione, giorno_locale(f.quando)): None for f in leggi_fatti(dal)
    }
    return [Attivita(*uso) for uso in usi]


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


def _di_partite(presenze: Iterable[Presenza]) -> Righe:
    return ((p.user_id, p.quando, p.partita[1]) for p in presenze)


def _di_tabella(
    chi: Any, quando: Any, che_cosa: Any, *condizioni: Any
) -> Callable[[Optional[datetime]], Righe]:
    """La voce di una funzione che si legge da una tabella sola."""

    def leggi(dal: Optional[datetime]) -> Righe:
        query = select(chi, quando, che_cosa).where(
            chi.isnot(None), quando.isnot(None), *condizioni
        )
        if dal is not None:
            query = query.where(quando >= dal)
        return ((uid, t, cosa) for uid, t, cosa in db.session.execute(query))

    return leggi


_GARE_VERE = select(Gara.id).where(Gara.is_prova.is_(False), Gara.deleted_at.is_(None))

_FATTI: Dict[Funzione, Callable[[Optional[datetime]], Righe]] = {
    Funzione.GARA: lambda dal: _di_partite(presenze_in_gara(dal)),
    # Solo chi si iscrive da sé: farsi iscrivere non è usare l'app.
    Funzione.ISCRIZIONE: _di_tabella(
        Inscription.user_id,
        Inscription.created_at,
        Inscription.gara_id,
        Inscription.gara_id.in_(_GARE_VERE),
        or_(
            Inscription.inscribed_by_id.is_(None),
            Inscription.inscribed_by_id == Inscription.user_id,
        ),
    ),
    Funzione.ORGANIZZA: _di_tabella(
        Gara.director_id, Gara.created_at, Gara.id, Gara.id.in_(_GARE_VERE)
    ),
    Funzione.SFIDA: lambda dal: _di_partite(presenze_in_sfida(Vista.TUTTE, dal)),
    # Le prove dentro una scheda sono della scheda, quelle al posto della X
    # sono della gara.
    Funzione.ALLENAMENTO: _di_tabella(
        ChallengeAttempt.user_id,
        ChallengeAttempt.attempted_at,
        ChallengeAttempt.id,
        ChallengeAttempt.training_entry_id.is_(None),
        ~exists().where(GaraByeChallenge.challenge_attempt_id == ChallengeAttempt.id),
    ),
    Funzione.SCHEDA: _di_tabella(
        TrainingSession.user_id, TrainingSession.started_at, TrainingSession.id
    ),
    Funzione.ESAME: _di_tabella(
        ExamAttempt.user_id, ExamAttempt.started_at, ExamAttempt.id
    ),
    Funzione.RICHIESTA_GARA: _di_tabella(
        DemandSignal.user_id, DemandSignal.created_at, DemandSignal.id
    ),
    Funzione.TPA: _di_tabella(
        TpaReferto.compiler_id, TpaReferto.created_at, TpaReferto.id
    ),
    Funzione.OBIETTIVO: _di_tabella(
        TrainingGoal.user_id, TrainingGoal.created_at, TrainingGoal.id
    ),
    Funzione.ESERCIZIO_CREATO: _di_tabella(
        Challenge.created_by_id, Challenge.created_at, Challenge.id
    ),
    Funzione.SCHEDA_PROPOSTA: _di_tabella(
        TrainingAssignment.instructor_id,
        TrainingAssignment.proposed_at,
        TrainingAssignment.id,
    ),
    Funzione.GIUDIZIO: _di_tabella(
        GiudizioGara.user_id,
        GiudizioGara.created_at,
        GiudizioGara.gara_id,
        GiudizioGara.gara_id.in_(_GARE_VERE),
    ),
    Funzione.AMICIZIA: _di_tabella(
        Amicizia.richiedente_id, Amicizia.created_at, Amicizia.id
    ),
    Funzione.SEGNALAZIONE: _di_tabella(
        FeedbackReport.user_id, FeedbackReport.created_at, FeedbackReport.id
    ),
}
