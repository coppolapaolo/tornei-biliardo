"""«Ho finito»: com'è andata oggi su un esercizio, e che cosa fare adesso.

Per gli esercizi che si registrano con un totale o con riuscito e no. Colpo per
colpo la fine è di **una** prova e ha la sua pagina (`summary_view.py`); qui la
fine è delle prove di oggi, che sono una finestra sull'ora e non un'entità
(vedi `execution_view.py`, da cui viene anche la media di prima). Sola lettura.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional
from zoneinfo import ZoneInfo

from flask_babel import gettext as _
from flask_babel import ngettext

from models.grafici.biglie import Biglie, Bilia, biglie
from utils.local_time import to_local_naive

from ..base import db
from .consigli import Advice, prossimo_esercizio
from .execution_view import (
    ExecutionProgress,
    TodayAttempt,
    build_progress,
    decimal_label,
)
from .models import Challenge, ChallengeAttempt


@dataclass(frozen=True)
class NuovoRecord:
    valore: int
    #: Il record battuto, e quando era stato fatto.
    prima: int
    del_giorno: date


@dataclass(frozen=True)
class FineEsercizio:
    #: Le prove di oggi, dalla più recente.
    prove: List[TodayAttempt]
    cifra: str
    accanto: str
    frase: str
    grafico: Biglie
    record: Optional[NuovoRecord]
    #: `GoalProgress` degli obiettivi aperti su questo esercizio.
    obiettivi: list
    prossimo: Optional[Advice]
    #: La nota scritta sull'ultima prova di oggi.
    nota: Optional[str]

    @property
    def ultima(self) -> TodayAttempt:
        return self.prove[0]


def fine_esercizio(
    challenge: Challenge, user_id: int, tz: ZoneInfo
) -> Optional[FineEsercizio]:
    """Il riepilogo di oggi, o ``None`` se oggi non c'è neanche una prova."""
    andamento = build_progress(challenge, user_id, tz=tz)
    fatte = [
        (prova, valore)
        for prova in reversed(andamento.today)
        if (valore := _valore(challenge, prova)) is not None
    ]
    if not fatte:
        return None

    valori = [valore for _prova, valore in fatte]
    media = sum(valori) / len(valori)
    cima = 1 if challenge.pass_fail_only else challenge.max_score
    record = _nuovo_record(challenge, user_id, tz, andamento, max(valori))
    return FineEsercizio(
        prove=andamento.today,
        cifra=str(sum(valori)) if challenge.pass_fail_only else decimal_label(media),
        accanto=_accanto(challenge, len(valori)),
        frase=_frase(challenge, media, andamento.average),
        grafico=_grafico(challenge, valori, andamento, record),
        record=record,
        obiettivi=_obiettivi(challenge, user_id),
        prossimo=prossimo_esercizio(
            challenge, user_id, quota=round(media / cima * 100) if cima else None
        ),
        nota=_nota(andamento.today[0].id),
    )


def _valore(challenge: Challenge, prova: TodayAttempt) -> Optional[int]:
    if challenge.pass_fail_only:
        return None if prova.passed is None else int(prova.passed)
    return prova.score


def _accanto(challenge: Challenge, quante: int) -> str:
    if challenge.pass_fail_only:
        return ngettext(
            "riuscite su %(num)s prova", "riuscite su %(num)s prove", quante
        )
    in_prove = ngettext("in %(num)s prova", "in %(num)s prove", quante)
    if challenge.max_score:
        return _("su %(n)s", n=challenge.max_score) + ", " + in_prove
    return in_prove


def _frase(challenge: Challenge, oggi: float, prima: Optional[float]) -> str:
    """Oggi contro il solito, dove il solito non contiene oggi."""
    if prima is None:
        return _("È la tua prima volta su questo esercizio.")
    if challenge.pass_fail_only:
        return _("Di solito ne riesci %(n)s su 100.", n=round(prima * 100))
    scarto = round(oggi - prima, 1)
    solita = decimal_label(prima)
    if not scarto:
        return _("Come la tua media di prima: %(media)s.", media=solita)
    di_quanto = decimal_label(abs(scarto))
    if scarto > 0:
        return _("%(n)s sopra la tua media di prima: %(m)s.", n=di_quanto, m=solita)
    return _("%(n)s sotto la tua media di prima: %(m)s.", n=di_quanto, m=solita)


def _nuovo_record(
    challenge: Challenge,
    user_id: int,
    tz: ZoneInfo,
    andamento: ExecutionProgress,
    oggi: int,
) -> Optional[NuovoRecord]:
    """Il record battuto oggi. La prima volta non batte niente."""
    if challenge.pass_fail_only:
        return None
    di_oggi = [prova.id for prova in andamento.today]
    vecchio = (
        ChallengeAttempt.query.filter(
            ChallengeAttempt.user_id == user_id,
            ChallengeAttempt.challenge_id == challenge.id,
            ChallengeAttempt.completed.is_(True),
            ChallengeAttempt.score.isnot(None),
            ChallengeAttempt.id.notin_(di_oggi),
        )
        .order_by(ChallengeAttempt.score.desc(), ChallengeAttempt.attempted_at.desc())
        .first()
    )
    if vecchio is None or oggi <= vecchio.score:
        return None
    return NuovoRecord(
        oggi, vecchio.score, to_local_naive(vecchio.attempted_at, tz).date()
    )


def _grafico(
    challenge: Challenge,
    valori: List[int],
    andamento: ExecutionProgress,
    record: Optional[NuovoRecord],
) -> Biglie:
    cima = 1 if challenge.pass_fail_only else (challenge.max_score or max(valori) or 1)
    # Il record si accende una volta sola, l'ultima in cui è stato toccato.
    d_oro = (
        max(n for n, v in enumerate(valori) if v == record.valore) if record else None
    )
    return biglie(
        [
            Bilia(
                scritta=("✓" if v else "✗") if challenge.pass_fail_only else str(v),
                quota=v / cima,
                oro=n == d_oro,
            )
            for n, v in enumerate(valori)
        ],
        None if andamento.average is None else andamento.average / cima,
    )


def _nota(attempt_id: int) -> Optional[str]:
    ultima = db.session.get(ChallengeAttempt, attempt_id)
    return ultima.notes if ultima else None


def _obiettivi(challenge: Challenge, user_id: int) -> list:
    from ..obiettivo.kinds import GoalKind
    from ..obiettivo.progress import build_all
    from ..obiettivo.service import TrainingGoalService

    return build_all(
        [
            goal
            for goal in TrainingGoalService.active(user_id)
            if goal.kind_enum is GoalKind.ESERCIZIO
            and goal.challenge_id == challenge.id
        ]
    )


__all__ = ["FineEsercizio", "NuovoRecord", "fine_esercizio"]
