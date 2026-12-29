"""«Come sei messo»: quanto è pronto un giocatore, esercizio per esercizio.

Sola lettura. Le ultime cinque volte di ogni esercizio, ovunque le abbia fatte:
da solo, in una scheda, in gara o dentro un esame. Al tavolo sono lo stesso
gesto.

L'esame **non ha una soglia**: chi lo somministra dice superato o no (ADR-042).
Quindi qui non c'è «quanto serve»; c'è a quanto è arrivato chi l'ha superato,
quando sono abbastanza da non riconoscere nessuno, e chi ci arriva è «pronto».
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from flask_babel import format_decimal, gettext as _
from sqlalchemy.orm import joinedload

from models.grafici.radar import Radar, Voce, radar

from ..base import db
from ..challenge.models import Challenge
from ..challenge.training_service import TrainingHistoryService
from ..status_enum import ExamAttemptStatus
from .models import Exam, ExamAttempt, ExamChallenge, ExamChallengeResult

#: Le ultime volte che contano, come nella pagina dell'esercizio.
ULTIME = 5
#: Sotto tre persone, «chi l'ha superato» sarebbe qualcuno.
MIN_SUPERATI = 3
#: Finché sono di meno, pronto è chi un esercizio lo fa quasi sempre.
QUASI_SEMPRE = 70


@dataclass(frozen=True)
class Punto:
    """Un esercizio dell'esame, e quanto riesce a chi guarda."""

    voce: ExamChallenge
    #: Da 0 a 100 sulle ultime volte. ``None`` se non l'ha mai provato.
    quota: Optional[int]
    #: La stessa misura per chi l'esame l'ha superato, se sono abbastanza.
    di_chi_l_ha_superato: Optional[int] = None

    @property
    def challenge(self) -> Challenge:
        challenge: Challenge = self.voce.challenge  # type: ignore[assignment]
        return challenge

    @property
    def pronto(self) -> bool:
        """Se arriva dove arriva chi l'esame l'ha superato.

        È un consiglio su cosa allenare, non una soglia: l'esito lo decide
        l'esaminatore (ADR-042).
        """
        serve = self.di_chi_l_ha_superato
        return self.quota is not None and self.quota >= (
            QUASI_SEMPRE if serve is None else serve
        )

    @property
    def cifra(self) -> str:
        return _("mai provato") if self.quota is None else self._scritta(self.quota)

    @property
    def cifra_di_chi_passa(self) -> Optional[str]:
        serve = self.di_chi_l_ha_superato
        return None if serve is None else self._scritta(serve)

    def _scritta(self, quota: int) -> str:
        """Nei punti di questo esame; in percento se è riuscito o no."""
        if self.voce.is_pass_fail:
            return f"{quota}%"
        punti = quota * self.voce.effective_max_score / 100
        return format_decimal(punti, format="0.#")


@dataclass(frozen=True)
class Preparazione:
    punti: List[Punto]

    @property
    def provati(self) -> int:
        return sum(p.quota is not None for p in self.punti)

    @property
    def pronti(self) -> int:
        return sum(p.pronto for p in self.punti)

    @property
    def mancano(self) -> int:
        return len(self.punti) - self.pronti

    @property
    def media(self) -> float:
        """Un esercizio mai provato non aiuta: vale zero."""
        return sum(p.quota or 0 for p in self.punti) / max(len(self.punti), 1)

    @property
    def con_confronto(self) -> bool:
        return any(p.di_chi_l_ha_superato is not None for p in self.punti)

    @property
    def comincia_da(self) -> Optional[Punto]:
        """Il più debole di quelli non pronti; uno mai provato viene prima."""
        return min(
            (p for p in self.punti if not p.pronto),
            key=lambda p: -1 if p.quota is None else p.quota,
            default=None,
        )

    @property
    def grafico(self) -> Optional[Radar]:
        """``None`` se non ha provato niente, o sotto tre esercizi."""
        if not self.provati:
            return None
        return radar(
            [
                Voce(
                    nome=p.challenge.get_display_name(),
                    adesso=p.quota or 0,
                    prima=p.di_chi_l_ha_superato,
                    cifra=p.cifra,
                    testo=f"{p.challenge.get_display_name()}: {p.cifra}",
                    numero=numero,
                )
                for numero, p in enumerate(self.punti, start=1)
            ]
        )


def preparazioni(user_id: int, exams: Sequence[Exam]) -> Dict[int, Preparazione]:
    """La preparazione su ogni esame. Le query non crescono col loro numero."""
    ids = [exam.id for exam in exams]
    voci: Dict[int, List[ExamChallenge]] = defaultdict(list)
    for voce in (
        ExamChallenge.query.options(joinedload(ExamChallenge.challenge))
        .filter(ExamChallenge.exam_id.in_(ids))
        .order_by(ExamChallenge.exam_id, ExamChallenge.order)
    ):
        voci[voce.exam_id].append(voce)

    ultime = _ultime_volte(user_id)
    superati = _di_chi_ha_superato(ids)
    return {
        exam_id: Preparazione(
            [
                Punto(
                    voce=voce,
                    quota=_media(ultime.get(voce.challenge_id, [])[:ULTIME]),
                    di_chi_l_ha_superato=superati.get(voce.id),
                )
                for voce in voci[exam_id]
            ]
        )
        for exam_id in ids
    }


def _media(quote: Sequence[float]) -> Optional[int]:
    return round(100 * sum(quote) / len(quote)) if quote else None


def _ultime_volte(user_id: int) -> Dict[int, List[float]]:
    """Le quote di ogni esercizio, dalla più recente."""
    volte: Dict[int, List[Tuple[datetime, float]]] = defaultdict(list)
    for prova in TrainingHistoryService.get_drill_attempts(user_id):
        quota = _quota(prova["score"], prova["passed"], prova["max_score"])
        if quota is not None and prova["attempted_at"] is not None:
            volte[prova["challenge_id"]].append((prova["attempted_at"], quota))
    for risultato in (
        ExamChallengeResult.query.options(
            joinedload(ExamChallengeResult.exam_challenge)
        )
        .join(ExamAttempt)
        .filter(
            ExamAttempt.user_id == user_id,
            ExamChallengeResult.attempted_at.isnot(None),
        )
    ):
        voce = risultato.exam_challenge
        quota = _quota(risultato.score, risultato.passed, voce.max_score)
        if quota is not None:
            volte[voce.challenge_id].append((risultato.attempted_at, quota))
    return {
        challenge_id: [quota for _quando, quota in sorted(fatte, reverse=True)]
        for challenge_id, fatte in volte.items()
    }


def _quota(
    score: Optional[int], passed: Optional[bool], massimo: Optional[int]
) -> Optional[float]:
    if score is not None and massimo:
        return min(score / massimo, 1.0)
    return None if passed is None else float(passed)


def _di_chi_ha_superato(exam_ids: Sequence[int]) -> Dict[int, int]:
    """Per ogni voce d'esame, a quanto arriva in media chi l'ha superato.

    Di ognuno conta la prova migliore, come nel punteggio dell'esame, e l'ultimo
    superamento, se ce n'è più d'uno.
    """
    migliori: Dict[int, Dict[int, Tuple[int, float]]] = defaultdict(dict)
    righe = (
        db.session.query(ExamChallengeResult, ExamAttempt)
        .join(ExamAttempt, ExamChallengeResult.exam_attempt_id == ExamAttempt.id)
        .options(joinedload(ExamChallengeResult.exam_challenge))
        .filter(
            ExamAttempt.exam_id.in_(exam_ids),
            ExamAttempt.status == ExamAttemptStatus.COMPLETED.value,
            ExamAttempt.passed.is_(True),
        )
    )
    for risultato, tentativo in righe:
        voce = risultato.exam_challenge
        quota = _quota(risultato.score, risultato.passed, voce.max_score)
        if quota is None:
            continue
        per_persona = migliori[voce.id]
        nuovo = (tentativo.id, quota)
        per_persona[tentativo.user_id] = max(
            per_persona.get(tentativo.user_id, nuovo), nuovo
        )
    medie = {
        voce_id: _media([quota for _tentativo, quota in persone.values()])
        for voce_id, persone in migliori.items()
        if len(persone) >= MIN_SUPERATI
    }
    return {voce_id: media for voce_id, media in medie.items() if media is not None}


__all__ = ["Preparazione", "Punto", "preparazioni"]
