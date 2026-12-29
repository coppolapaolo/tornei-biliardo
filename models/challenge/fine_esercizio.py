"""«Ho finito»: com'è andata oggi su un esercizio, e che cosa fare adesso.

Per gli esercizi che si registrano con un totale o con riuscito e no. Colpo per
colpo la fine è di **una** prova e ha la sua pagina (`summary_view.py`); qui la
fine è delle prove di oggi, che sono una finestra sull'ora e non un'entità
(vedi `execution_view.py`, da cui viene anche la media di prima). Sola lettura.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby
from typing import List, Optional, Union
from zoneinfo import ZoneInfo

from flask_babel import gettext as _
from flask_babel import ngettext

from models.grafici.biglie import Biglie
from utils.local_time import to_local_naive

from ..base import db
from .catalog_view import SI_SALE, passo_dopo
from .consigli import Advice, prossimo_esercizio
from .execution_view import (
    ExecutionProgress,
    NuovoRecord,
    TodayAttempt,
    bilie_delle_prove,
    build_progress,
    decimal_label,
)
from .models import Challenge, ChallengeAttempt


@dataclass(frozen=True)
class VersoIlPasso:
    """L'esercizio dopo nella famiglia, e quanto manca per provarlo."""

    challenge: Challenge
    #: Com'è andata, su cento, e da quanto in su conviene passare.
    quota: int
    serve: int = SI_SALE

    @property
    def pronto(self) -> bool:
        return self.quota >= self.serve

    @property
    def riempito(self) -> int:
        return min(100, round(self.quota / self.serve * 100))


@dataclass(frozen=True)
class EAdesso:
    """Che cosa fare, finito un esercizio andato a ``quota`` per cento."""

    prossimo: Optional[Advice]
    #: Assente quando il consiglio è già quello, o la famiglia finisce qui.
    passo: Optional[VersoIlPasso]


def e_adesso(challenge: Challenge, user_id: int, quota: Optional[int]) -> EAdesso:
    prossimo = prossimo_esercizio(challenge, user_id, quota=quota)
    dopo = passo_dopo(challenge, user_id) if quota is not None else None
    if dopo is None or quota is None:
        return EAdesso(prossimo, None)
    if prossimo is not None and prossimo.challenge.id == dopo.id:
        return EAdesso(prossimo, None)
    return EAdesso(prossimo, VersoIlPasso(dopo, quota))


@dataclass(frozen=True)
class FineEsercizio:
    #: Le prove di oggi, dalla più recente.
    prove: List[TodayAttempt]
    cifra: str
    accanto: str
    frase: str
    grafico: Biglie
    record: Optional[NuovoRecord]
    #: Nessun altro giorno è andato così bene, in media.
    migliore: bool
    #: `GoalProgress` degli obiettivi aperti su questo esercizio.
    obiettivi: list
    adesso: EAdesso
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
    return FineEsercizio(
        prove=andamento.today,
        cifra=str(sum(valori)) if challenge.pass_fail_only else decimal_label(media),
        accanto=_accanto(challenge, len(valori)),
        frase=_frase(challenge, media, andamento.average),
        grafico=bilie_delle_prove(
            challenge, valori, andamento.average, andamento.record
        ),
        record=andamento.record,
        migliore=_la_migliore(challenge, user_id, tz, andamento, media),
        obiettivi=_obiettivi(challenge, user_id),
        adesso=e_adesso(
            challenge, user_id, round(media / cima * 100) if cima else None
        ),
        nota=_nota(andamento.today[0].id),
    )


def _valore(
    challenge: Challenge, prova: Union[TodayAttempt, ChallengeAttempt]
) -> Optional[int]:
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


def _la_migliore(
    challenge: Challenge,
    user_id: int,
    tz: ZoneInfo,
    andamento: ExecutionProgress,
    media: float,
) -> bool:
    """Se la media di oggi batte quella di ogni altro giorno su questo esercizio.

    Con un giorno solo alle spalle non è un primato: è il confronto che la
    frase fa già.
    """
    di_oggi = {prova.id for prova in andamento.today}
    prima = [
        prova
        for prova in ChallengeAttempt.query.filter_by(
            user_id=user_id, challenge_id=challenge.id, completed=True
        ).order_by(ChallengeAttempt.attempted_at)
        if prova.id not in di_oggi and prova.attempted_at is not None
    ]
    medie = []
    for _giorno, gruppo in groupby(
        prima, key=lambda prova: to_local_naive(prova.attempted_at, tz).date()
    ):
        valori = [v for prova in gruppo if (v := _valore(challenge, prova)) is not None]
        if valori:
            medie.append(sum(valori) / len(valori))
    return len(medie) >= 2 and media > max(medie)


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


__all__ = [
    "EAdesso",
    "FineEsercizio",
    "VersoIlPasso",
    "e_adesso",
    "fine_esercizio",
]
