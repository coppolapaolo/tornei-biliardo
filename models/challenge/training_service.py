"""Lo storico d'allenamento di un giocatore: drill ed esami (US-P7, US-P9).

**Perché un servizio e non due blocchi nelle route.** Prima di questo modulo le
due viste del profilo leggevano sorgenti diverse e producevano forme diverse
per lo *stesso* template:

- ``player.profile`` (profilo proprio) leggeva solo ``GaraChallengeAttempt``, i
  drill giocati **in gara**, e costruiva dizionari;
- ``player.view_profile`` (profilo altrui) leggeva solo ``ChallengeAttempt``, i
  drill del **catalogo**, e passava gli oggetti ORM grezzi.

Risultato: dal catalogo non compariva niente da nessuna parte, e sul profilo
altrui la lista dei tentativi renderizzava righe vuote, perché il componente
cerca ``entry.challenge_name`` su oggetti che non ce l'hanno. Nessuno dei due
sbagliava da solo: sbagliavano insieme, ed è esattamente il tipo di divergenza
che una fonte unica impedisce.

Le due sorgenti restano due tabelle — non è questo il posto per unificarle — ma
escono di qui con la stessa forma, e la gara di provenienza resta visibile
perché è informazione, non rumore.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import joinedload

from .usi import prove_vincolate, usi_registrati


def voce_di_storico(
    *,
    challenge,
    score: Optional[int],
    passed: Optional[bool],
    attempted_at,
    source: str,
    gara_name: Optional[str] = None,
    attempt_id: Optional[int] = None,
    sheet_name: Optional[str] = None,
    variant: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Forma comune alle due sorgenti.

    ``challenge_name`` passa da ``get_display_name()``: ``Challenge`` **non ha**
    un campo ``name``, e leggerlo è il bug storico che svuotava questa sezione
    in silenzio. (``max_score`` oggi c'è: allora mancava anche quello.)

    ``source`` è **dichiarata dal chiamante**, non dedotta dalla presenza del
    nome della gara: un tentativo giocato in una gara senza nome verrebbe
    altrimenti etichettato come «dal catalogo», che è falso. Per lo stesso
    motivo ``gara_name`` resta ``None`` quando manca invece di diventare "":
    assente e vuoto sono due cose diverse.
    """
    return {
        "challenge": challenge,
        "challenge_id": challenge.id,
        "challenge_name": challenge.get_display_name(),
        # Serve allo storico per cancellare la prova sbagliata. `None` sulle
        # prove di gara: quelle non si cancellano dal profilo, hanno
        # conseguenze in classifica e le tocca chi dirige.
        "attempt_id": attempt_id,
        "max_score": challenge.max_score,
        "is_pass_fail": bool(challenge.pass_fail_only),
        "score": score,
        "passed": passed,
        "attempted_at": attempted_at,
        "gara_name": gara_name,
        # La scheda in cui la prova è nata (ADR-072), o ``None``.
        "sheet_name": sheet_name,
        # Da che parte, se l'esercizio ha varianti e chi ha tirato l'ha detto.
        "variant": variant,
        "notes": notes,
        "source": source,
    }


class TrainingHistoryService:
    """Fonte unica dello storico d'allenamento mostrato nel profilo."""

    # ────────────────────────────────────────────────────────────────────
    # Drill
    # ────────────────────────────────────────────────────────────────────
    @staticmethod
    def get_drill_attempts(user_id: int) -> List[Dict[str, Any]]:
        """Tutti i tentativi di drill completati, dal più recente.

        Unisce il catalogo (``ChallengeAttempt``) e gli altri usi degli
        esercizi, cioè le gare (``usi.py``). Fra le prove del catalogo stanno anche
        quelle nate in una **scheda** (ADR-072), con ``source="sheet"`` e il
        nome della scheda: non si cancellano da qui — si correggono dalla
        seduta, che è dove il numero della casella le rilegge.
        """
        from ..training_sheet.models import TrainingEntry, TrainingSession
        from .models import ChallengeAttempt

        entries: List[Dict[str, Any]] = []

        catalog = (
            ChallengeAttempt.query.options(
                joinedload(ChallengeAttempt.challenge),
                joinedload(ChallengeAttempt.variant),
                joinedload(ChallengeAttempt.training_entry)
                .joinedload(TrainingEntry.session)
                .joinedload(TrainingSession.sheet),
            )
            .filter(
                ChallengeAttempt.user_id == user_id,
                ChallengeAttempt.completed.is_(True),
            )
            .all()
        )
        gare_della_x = prove_vincolate(user_id)
        for attempt in catalog:
            if attempt.challenge is None:
                continue
            casella = attempt.training_entry
            scheda = casella.session.sheet if casella and casella.session else None
            # La prova giocata al posto della X sta in questa tabella, ma non
            # è una prova del catalogo: vale per la classifica di una gara, e
            # come le altre prove di gara non si cancella dal profilo.
            della_x = attempt.id in gare_della_x
            if casella is not None:
                source = "sheet"
            elif della_x:
                source = "x"
            else:
                source = "catalog"
            entries.append(
                voce_di_storico(
                    challenge=attempt.challenge,
                    score=attempt.score,
                    passed=attempt.passed,
                    attempted_at=attempt.attempted_at,
                    source=source,
                    attempt_id=attempt.id if source == "catalog" else None,
                    sheet_name=scheda.name if scheda is not None else None,
                    gara_name=gare_della_x.get(attempt.id),
                    variant=attempt.variant.label if attempt.variant else None,
                    notes=attempt.notes,
                )
            )

        for uso in usi_registrati():
            entries.extend(uso.voci_di_storico(user_id))

        # Un tentativo senza data finirebbe in fondo invece di far esplodere
        # l'ordinamento con un confronto fra ``None`` e ``datetime``.
        entries.sort(key=lambda e: (e["attempted_at"] is not None, e["attempted_at"]))
        entries.reverse()
        return entries

    # ────────────────────────────────────────────────────────────────────
    # Esami
    # ────────────────────────────────────────────────────────────────────
    @staticmethod
    def get_exam_history(user_id: int) -> List[Dict[str, Any]]:
        """Esami sostenuti, dal più recente, con la distinzione che conta.

        Solo i tentativi **conclusi**: uno abbandonato non è un esame sostenuto
        — il candidato non si è presentato — e comparirebbe come una bocciatura
        che non c'è stata.

        ``is_certified`` è ciò che il profilo traduce nel badge «certificato
        da …»; un tentativo in autonomia non lo porta mai.
        """
        from ..exam.models import Exam, ExamAttempt
        from ..status_enum import ExamAttemptMode, ExamAttemptStatus

        attempts = (
            ExamAttempt.query.options(
                joinedload(ExamAttempt.exam).joinedload(Exam.examiner),
                joinedload(ExamAttempt.examiner),
                joinedload(ExamAttempt.billiard_hall),
            )
            .filter(
                ExamAttempt.user_id == user_id,
                ExamAttempt.status == ExamAttemptStatus.COMPLETED.value,
            )
            .order_by(ExamAttempt.completed_at.desc())
            .all()
        )

        history: List[Dict[str, Any]] = []
        for attempt in attempts:
            certified = attempt.mode == ExamAttemptMode.CERTIFIED.value
            history.append(
                {
                    "attempt_id": attempt.id,
                    "exam": attempt.exam,
                    "exam_name": attempt.exam.name if attempt.exam else "",
                    "is_certified": certified,
                    "passed": attempt.passed,
                    "completed_at": attempt.completed_at,
                    "certified_at": attempt.certified_at if certified else None,
                    "examiner_name": (
                        attempt.examiner.username
                        if certified and attempt.examiner
                        else None
                    ),
                    "hall_name": (
                        attempt.billiard_hall.name if attempt.billiard_hall else None
                    ),
                    "total_score": attempt.total_score or 0,
                    "max_possible_score": attempt.max_possible_score or 0,
                }
            )
        return history
