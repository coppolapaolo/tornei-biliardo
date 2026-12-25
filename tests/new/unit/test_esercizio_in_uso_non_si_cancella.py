"""Un esercizio usato da qualcuno non si cancella davvero: si disattiva.

`ChallengeService.delete_challenge` sceglie fra cancellazione fisica e
disattivazione guardando **dove l'esercizio compare**. L'elenco era scritto a
mano e ha dimenticato, uno dopo l'altro, l'esercizio della X (#267), gli esami
e le schede. Per gli esami il danno erano i **risultati**, che la cancellazione
a cascata si portava via.

Dal 2026-12-25 l'elenco lo dà lo schema (`models/challenge/usi.py`, ADR-098), e
sono venuti fuori altri due posti dimenticati: gli obiettivi di allenamento,
cancellati a cascata, e l'esercizio dello spareggio di una gara, azzerato.
"""

from __future__ import annotations

import uuid
from datetime import date

from models.challenge.models import Challenge
from models.challenge.services import ChallengeService
from models.competition.models import Gara
from models.exam.models import Exam, ExamChallenge
from models.obiettivo.models import TrainingGoal
from models.status_enum import Discipline
from models.training_sheet import SheetItemSpec, SheetMeasure, TrainingSheetService
from models.user.models import User
from models.user.role_enum import UserRole


def _user(db_session, role=UserRole.PLAYER.value) -> User:
    uid = uuid.uuid4().hex[:8]
    user = User(username=f"del_{uid}", email=f"del_{uid}@test.local", role=role)
    user.set_password("p")
    db_session.add(user)
    db_session.flush()
    return user


def _challenge(db_session) -> Challenge:
    challenge = Challenge(
        title=f"Esercizio {uuid.uuid4().hex[:6]}",
        description="istruzioni",
        image_path="/static/challenges/x.png",
        pass_fail_only=True,  # «riusciti» vuole un esito netto (ADR-072)
    )
    db_session.add(challenge)
    db_session.flush()
    return challenge


def test_un_esercizio_mai_usato_si_cancella(db_session):
    """Il caso di controllo: senza usi, la cancellazione resta fisica."""
    challenge = _challenge(db_session)
    challenge_id = challenge.id

    ChallengeService.delete_challenge(challenge_id)
    assert db_session.get(Challenge, challenge_id) is None


def test_un_esercizio_dentro_un_esame_si_disattiva(db_session):
    """Cancellarlo porterebbe via la voce dell'esame, e i risultati con lei."""
    esaminatore = _user(db_session, UserRole.DIRECTOR.value)
    challenge = _challenge(db_session)
    exam = Exam(name="Certificazione", examiner_id=esaminatore.id)
    db_session.add(exam)
    db_session.flush()
    db_session.add(
        ExamChallenge(exam_id=exam.id, challenge_id=challenge.id, order=1, max_score=10)
    )
    db_session.flush()

    ChallengeService.delete_challenge(challenge.id)

    assert db_session.get(Challenge, challenge.id) is not None
    assert challenge.is_active is False
    assert (
        ExamChallenge.query.filter_by(exam_id=exam.id).count() == 1
    ), "la composizione dell'esame resta intera"


def test_un_esercizio_dentro_una_scheda_si_disattiva(db_session):
    giocatore = _user(db_session)
    challenge = _challenge(db_session)
    sheet = TrainingSheetService.create_sheet(giocatore, "Tecnica di base")
    TrainingSheetService.save_composition(
        sheet.id,
        giocatore,
        name="Tecnica di base",
        items=[
            SheetItemSpec(
                challenge_id=challenge.id, measure=SheetMeasure.MADE, amount=5
            )
        ],
    )

    ChallengeService.delete_challenge(challenge.id)

    assert db_session.get(Challenge, challenge.id) is not None
    assert challenge.is_active is False
    assert len(sheet.active_items) == 1, "la scheda di qualcuno resta intera"


def test_un_esercizio_di_un_obiettivo_si_disattiva(db_session):
    """L'obiettivo è di chi si allena: non sparisce perché cambia il catalogo."""
    giocatore = _user(db_session)
    challenge = _challenge(db_session)
    obiettivo = TrainingGoal(
        user_id=giocatore.id, kind="esercizio", challenge_id=challenge.id, target=10
    )
    db_session.add(obiettivo)
    db_session.flush()

    ChallengeService.delete_challenge(challenge.id)

    assert challenge.is_active is False
    assert TrainingGoal.query.filter_by(challenge_id=challenge.id).count() == 1


def test_un_esercizio_dello_spareggio_di_una_gara_si_disattiva(db_session):
    """Cancellarlo toglierebbe alla gara l'esercizio scelto per lo spareggio."""
    direttore = _user(db_session, UserRole.DIRECTOR.value)
    challenge = _challenge(db_session)
    gara = Gara(
        name=f"Gara {uuid.uuid4().hex[:6]}",
        number=1,
        date=date(2027, 1, 10),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        rounds_count=3,
        director_id=direttore.id,
        tiebreaker_challenge_id=challenge.id,
    )
    db_session.add(gara)
    db_session.flush()

    ChallengeService.delete_challenge(challenge.id)

    assert challenge.is_active is False
    assert gara.tiebreaker_challenge_id == challenge.id
