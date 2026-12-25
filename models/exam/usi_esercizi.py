"""Come l'esame usa gli esercizi (ADR-098)."""

from __future__ import annotations

from typing import Collection, List

from sqlalchemy import func

from ..base import db
from ..challenge.usi import ProveDiGiocatore, UsoDegliEsercizi
from .models import ExamAttempt, ExamChallenge, ExamChallengeResult


class EserciziDEsame(UsoDegliEsercizi):
    """Le prove davanti a un esaminatore.

    Contano quando si modifica l'esercizio, perché il punteggio di una sessione
    si legge sulla stessa scala. Non sono allenamento, e lo storico le tiene in
    una sezione loro.
    """

    e_allenamento = False

    def prove_concluse(self, challenge_ids: Collection[int]) -> List[ProveDiGiocatore]:
        righe = (
            db.session.query(
                ExamChallenge.challenge_id,
                ExamAttempt.user_id,
                func.count(ExamChallengeResult.id),
            )
            .join(
                ExamChallengeResult,
                ExamChallengeResult.exam_challenge_id == ExamChallenge.id,
            )
            .join(ExamAttempt, ExamChallengeResult.exam_attempt_id == ExamAttempt.id)
            .filter(
                ExamChallenge.challenge_id.in_(challenge_ids),
                ExamChallengeResult.attempted_at.isnot(None),
            )
            .group_by(ExamChallenge.challenge_id, ExamAttempt.user_id)
        )
        return [ProveDiGiocatore(*riga) for riga in righe]
