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
from models.exam.overview import ExamOverview
from models.exam.preparazione import MIN_SUPERATI, preparazioni
from models.exam.scala import prossimo_esame, scala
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


def _prossimo(player, esami, esclusi=()):
    standings = ExamOverview.standings(player.id, [e.id for e in esami])
    pronto = preparazioni(player.id, esami)
    return prossimo_esame(esami, pronto, standings, esclusi=esclusi)


def test_senza_livelli_il_prossimo_e_quello_a_cui_si_e_piu_vicini(esaminatore):
    lontano, vicino = _esame(esaminatore, "A", 2), _esame(esaminatore, "B", 2)
    vuoto = _esame(esaminatore, "C", 0)
    player = _utente()
    ChallengeService.record_attempt(player.id, _esercizi(vicino)[0].id, score=9)
    esami = [vuoto, lontano, vicino]
    assert _prossimo(player, esami) is vicino
    assert _prossimo(player, esami, {vicino.id}) is lontano
    assert _prossimo(player, [vuoto]) is None


def test_con_i_livelli_viene_il_gradino_dopo_il_piu_alto_superato(esaminatore):
    uno, due, tre = [_esame(esaminatore, nome, 1) for nome in "CBA"]
    libero = _esame(esaminatore, "D", 1)
    for livello, esame in enumerate((uno, due, tre), start=1):
        esame.level = livello
    db.session.commit()
    player, esami = _utente(), [tre, due, uno, libero]
    ChallengeService.record_attempt(player.id, _esercizi(libero)[0].id, score=10)

    assert _prossimo(player, esami) is uno
    _in_esame(due, player, 16, passed=True)  # un gradino si può saltare
    assert _prossimo(player, esami) is tre
    _in_esame(tre, player, 16, passed=True)
    assert _prossimo(player, esami) is libero

    standings = ExamOverview.standings(player.id, [e.id for e in esami])
    gradini, altri = scala(esami, standings, preparazioni(player.id, esami), libero)
    assert [(g.exam, g.superato) for g in gradini] == [
        (uno, False),
        (due, True),
        (tre, True),
    ]
    assert [(g.exam, g.adesso) for g in altri] == [(libero, True)]


def test_pronto_e_arrivare_dove_arriva_chi_e_passato(esaminatore):
    esame, player = _esame(esaminatore, "Uno", 1), _utente()

    def pronto() -> bool:
        return preparazioni(player.id, [esame])[esame.id].punti[0].pronto

    assert not pronto()
    ChallengeService.record_attempt(player.id, _esercizi(esame)[0].id, score=7)
    assert pronto(), "finché non sono passati in tre basta il 70%"
    for _ in range(MIN_SUPERATI):
        _in_esame(esame, _utente(), 16, passed=True)  # 80%
    assert not pronto()


def test_pronti_in_tutti_non_c_e_da_dove_cominciare(esaminatore):
    esame, player = _esame(esaminatore, "Uno", 2), _utente()
    for esercizio in _esercizi(esame):
        ChallengeService.record_attempt(player.id, esercizio.id, score=10)
    pronto = preparazioni(player.id, [esame])[esame.id]
    assert (pronto.mancano, pronto.comincia_da) == (0, None)


def _entra(client, user):
    db.session.commit()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True


def test_l_esito_racconta_il_punto_forte_e_cosa_viene_dopo(esaminatore, client):
    esame, dopo = _esame(esaminatore, "Primo", 3), _esame(esaminatore, "Secondo", 1)
    esame.level, dopo.level = 1, 2
    player = _utente()
    _in_esame(esame, player, 20, passed=True)
    tentativo = ExamAttempt.query.filter_by(user_id=player.id).one()
    _entra(client, player)

    pagina = client.get(f"/exam/sessions/{tentativo.id}").get_data(as_text=True)
    assert "c7-sigillo--grande" in pagina
    assert 'class="c7-radar"' in pagina
    assert "Il tuo punto forte" in pagina
    assert "Secondo" in pagina
    assert "data-condividi" in pagina


def test_chi_non_ha_superato_legge_da_dove_ripartire_senza_sigillo(esaminatore, client):
    esame, player = _esame(esaminatore, "Primo", 1), _utente()
    _in_esame(esame, player, 4, passed=False)
    tentativo = ExamAttempt.query.filter_by(user_id=player.id).one()
    _entra(client, player)

    pagina = client.get(f"/exam/sessions/{tentativo.id}").get_data(as_text=True)
    assert "c7-sigillo--grande" not in pagina
    assert "data-condividi" not in pagina
    assert f"/challenges/{_esercizi(esame)[0].id}/train" in pagina


@pytest.mark.parametrize("quanti", [2, 3])
def test_la_pagina_lo_mostra_solo_a_chi_ha_provato(esaminatore, client, quanti):
    esame, player = _esame(esaminatore, "Uno", quanti), _utente()
    _entra(client, player)
    segno = 'data-help="esame-come-sei-messo"'
    indirizzo = f"/exam/{esame.id}"
    assert segno not in client.get(indirizzo).get_data(as_text=True)

    ChallengeService.record_attempt(player.id, _esercizi(esame)[0].id, score=5)
    pagina = client.get(indirizzo).get_data(as_text=True)
    assert segno in pagina
    assert ('class="c7-radar"' in pagina) == (quanti >= 3)
