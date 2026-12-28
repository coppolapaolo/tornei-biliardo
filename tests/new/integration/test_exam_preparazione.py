"""«Come sei messo» su un esame: da dove vengono i numeri, e che cosa si tace.

L'esame non ha una soglia (ADR-042), quindi la pagina non ne inventa una: dice a
quanto arriva chi l'ha superato, e solo se sono almeno tre.
"""

from __future__ import annotations

import uuid

import pytest

from models.base import db, utc_now
from models.challenge.models import Challenge
from models.challenge.services import ChallengeService
from models.exam.models import ExamAttempt, ExamChallengeResult
from models.exam.preparazione import MIN_SUPERATI, preparazioni, prossimo_esame
from models.exam.services import ExamService
from models.status_enum import ExamAttemptMode, ExamAttemptStatus
from models.user.models import User
from models.user.role_enum import GrantableRole, UserRole
from models.user.role_grant_service import RoleGrantService


def _utente(ruolo=UserRole.PLAYER.value) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(
        username=f"u_{suffix}",
        email=f"{suffix}@example.com",
        role=ruolo,
        is_verified=True,
        onboarding_completed=True,
    )
    user.set_password("prova123")
    db.session.add(user)
    db.session.flush()
    return user


@pytest.fixture
def esaminatore(db_session):
    user = _utente()
    RoleGrantService.grant(
        user.id, GrantableRole.EXAMINER, _utente(UserRole.ADMIN.value)
    )
    db_session.commit()
    return user


def _esame(esaminatore: User, nome: str, quanti: int):
    esame = ExamService.create_exam(esaminatore, nome)
    for numero in range(1, quanti + 1):
        challenge = Challenge(
            title=f"{nome} {numero}",
            description="x",
            image_path="x.png",
            max_score=10,
        )
        db.session.add(challenge)
        db.session.flush()
        ExamService.add_challenge_to_exam(
            esame.id, challenge.id, esaminatore, max_score=20
        )
    db.session.commit()
    return esame


def _esercizi(esame):
    return [voce.challenge for voce in esame.challenges.all()]


def _in_esame(esame, user, punteggio, *, passed=None):
    tentativo = ExamAttempt(
        exam_id=esame.id,
        user_id=user.id,
        mode=(
            ExamAttemptMode.SELF_PRACTICE.value
            if passed is None
            else ExamAttemptMode.CERTIFIED.value
        ),
        status=ExamAttemptStatus.COMPLETED.value,
        completed_at=utc_now(),
        passed=passed,
    )
    db.session.add(tentativo)
    db.session.flush()
    for voce in esame.challenges.all():
        db.session.add(
            ExamChallengeResult(
                exam_attempt_id=tentativo.id,
                exam_challenge_id=voce.id,
                score=punteggio,
                attempted_at=utc_now(),
            )
        )
    db.session.commit()


def test_contano_le_prove_da_solo_e_quelle_d_esame_ognuna_sul_suo_massimo(
    esaminatore,
):
    esame, player = _esame(esaminatore, "Uno", 3), _utente()
    primo = _esercizi(esame)[0]
    ChallengeService.record_attempt(player.id, primo.id, score=8)  # 80% su 10
    _in_esame(esame, player, 8)  # 40% su 20

    punti = preparazioni(player.id, [esame])[esame.id].punti
    assert [p.quota for p in punti] == [60, 40, 40]


def test_contano_le_ultime_cinque(esaminatore):
    esame, player = _esame(esaminatore, "Uno", 1), _utente()
    esercizio = _esercizi(esame)[0]
    for punteggio in (0, 0, 10, 10, 10, 10, 10):
        ChallengeService.record_attempt(player.id, esercizio.id, score=punteggio)
    assert preparazioni(player.id, [esame])[esame.id].punti[0].quota == 100


def test_si_comincia_dal_mai_provato_poi_dal_piu_debole(esaminatore):
    esame, player = _esame(esaminatore, "Uno", 3), _utente()
    a, b, c = _esercizi(esame)
    ChallengeService.record_attempt(player.id, a.id, score=9)
    ChallengeService.record_attempt(player.id, b.id, score=2)
    comincia_da = preparazioni(player.id, [esame])[esame.id].comincia_da
    assert comincia_da is not None and comincia_da.challenge.id == c.id
    ChallengeService.record_attempt(player.id, c.id, score=5)
    comincia_da = preparazioni(player.id, [esame])[esame.id].comincia_da
    assert comincia_da is not None and comincia_da.challenge.id == b.id


def test_il_radar_vuole_tre_esercizi_e_almeno_una_prova(esaminatore):
    corto, lungo = _esame(esaminatore, "Corto", 2), _esame(esaminatore, "Lungo", 3)
    player = _utente()
    assert preparazioni(player.id, [lungo])[lungo.id].grafico is None
    for esame in (corto, lungo):
        ChallengeService.record_attempt(player.id, _esercizi(esame)[0].id, score=5)
    pronto = preparazioni(player.id, [corto, lungo])
    assert pronto[corto.id].grafico is None
    assert pronto[lungo.id].grafico is not None


def test_chi_l_ha_superato_si_dice_da_tre_persone(esaminatore):
    esame, player = _esame(esaminatore, "Uno", 3), _utente()
    _in_esame(esame, _utente(), 2, passed=False)
    for quanti in range(1, MIN_SUPERATI + 1):
        _in_esame(esame, _utente(), 16, passed=True)
        punti = preparazioni(player.id, [esame])[esame.id].punti
        atteso = 80 if quanti >= MIN_SUPERATI else None
        assert [p.di_chi_l_ha_superato for p in punti] == [atteso] * 3


def test_il_prossimo_e_quello_a_cui_si_e_piu_vicini(esaminatore):
    lontano, vicino = _esame(esaminatore, "A", 2), _esame(esaminatore, "B", 2)
    vuoto = _esame(esaminatore, "C", 0)
    player = _utente()
    ChallengeService.record_attempt(player.id, _esercizi(vicino)[0].id, score=9)
    esami = [vuoto, lontano, vicino]
    pronto = preparazioni(player.id, esami)
    assert prossimo_esame(esami, pronto, esclusi=()) is vicino
    assert prossimo_esame(esami, pronto, esclusi={vicino.id}) is lontano
    assert prossimo_esame([vuoto], pronto, esclusi=()) is None


@pytest.mark.parametrize("quanti", [2, 3])
def test_le_pagine_lo_mostrano_solo_a_chi_ha_provato(esaminatore, client, quanti):
    esame, player = _esame(esaminatore, "Uno", quanti), _utente()
    db.session.commit()
    with client.session_transaction() as sess:
        sess["_user_id"] = player.get_id()
        sess["_fresh"] = True
    segno = 'data-help="esame-come-sei-messo"'
    indirizzi = ("/exam/", f"/exam/{esame.id}")
    for indirizzo in indirizzi:
        assert segno not in client.get(indirizzo).get_data(as_text=True)

    ChallengeService.record_attempt(player.id, _esercizi(esame)[0].id, score=5)
    for indirizzo in indirizzi:
        pagina = client.get(indirizzo).get_data(as_text=True)
        assert segno in pagina
        assert ('class="c7-radar"' in pagina) == (quanti >= 3)
