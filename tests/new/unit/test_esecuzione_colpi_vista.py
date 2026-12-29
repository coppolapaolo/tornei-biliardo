"""La prova in corso colpo per colpo, come la si vede (fase 5b; ADR-066).

`models/challenge/run_view.py` è di sola lettura: dice a che colpo si è, quanto
si è fatto finora, dove si è di solito a questo punto e da che parte ci si ferma.
La tendenza tace finché i colpi imbucati sono pochi.
"""

from __future__ import annotations

import json
import uuid

from models.challenge.models import Challenge, ChallengeAttempt
from models.challenge.recording import RecordingMode
from models.challenge.run_view import build_run
from models.challenge.shot_service import ShotRunService
from models.challenge.target import VISTA_INTERA
from models.user.models import User
from models.user.role_enum import UserRole

SCENA = json.dumps(
    {
        "v": 4,
        "items": [
            {"type": "target", "x": 600, "y": 200, "step": 50, "values": [3, 2, 1]}
        ],
    }
)


def _utente(db_session):
    u = User(
        username=f"u_{uuid.uuid4().hex[:8]}",
        email=f"u_{uuid.uuid4().hex[:8]}@test.com",
        role=UserRole.PLAYER.value,
    )
    u.set_password("test1234")
    db_session.add(u)
    db_session.flush()
    return u


def _esercizio(db_session, colpi=10):
    c = Challenge(
        title=f"Ferma {uuid.uuid4().hex[:5]}",
        description="x",
        image_path="t.png",
        diagram_scene=SCENA,
        pass_fail_only=False,
        recording_mode=RecordingMode.SHOTS.value,
        shots_count=colpi,
        max_score=colpi * 3,
        is_active=True,
    )
    db_session.add(c)
    db_session.flush()
    return c


def _tira(utente, esercizio, *punti):
    """Un colpo per valore: 3 al centro, 2 e 1 sugli anelli, 0 = mancata."""
    dove = {3: 600, 2: 660, 1: 720}
    for p in punti:
        if p:
            ShotRunService.record_shot(
                utente.id, esercizio.id, made=True, x=dove[p], y=200
            )
        else:
            ShotRunService.record_shot(utente.id, esercizio.id, made=False)
    return ShotRunService.current(utente.id, esercizio.id)


def _prova_chiusa(db_session, utente, esercizio, punteggio):
    db_session.add(
        ChallengeAttempt(
            user_id=utente.id,
            challenge_id=esercizio.id,
            score=punteggio,
            completed=True,
        )
    )
    db_session.flush()


class TestSenzaProvaAperta:
    def test_non_c_e_niente_da_mostrare(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        assert build_run(ShotRunService.current(u.id, c.id)) is None


class TestLaProvaInCorso:
    def test_dice_i_colpi_e_i_punti(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session, colpi=10)
        vista = build_run(_tira(u, c, 3, 2))
        assert vista is not None
        assert (vista.total, vista.shots_count, vista.is_full) == (5, 10, False)
        assert [(s.position, s.points) for s in vista.shots] == [(1, 3), (2, 2)]
        # Il punto d'arrivo viaggia col colpo: è quello che il panno disegna
        # come nuvola delle imbucate.
        assert (vista.shots[0].x, vista.shots[0].y) == (600, 200)
        assert vista.can_undo is True

    def test_tirati_tutti_invita_a_chiudere(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session, colpi=2)
        vista = build_run(_tira(u, c, 3, 3))
        assert vista is not None
        assert vista.is_full is True
        assert "chiudi la prova" in vista.sentence


class TestIlSolito:
    def test_senza_storia_e_la_prima_volta(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        vista = build_run(_tira(u, c, 3))
        assert vista is not None
        assert "prima prova" in vista.sentence

    def test_si_confronta_a_parita_di_colpi(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session, colpi=10)
        _prova_chiusa(db_session, u, c, 25)  # 2,5 a colpo
        vista = build_run(_tira(u, c, 3, 3, 3))
        assert vista is not None
        assert vista.sentence == "Di solito qui sei a 7,5."


class TestLaTendenza:
    def test_con_pochi_colpi_imbucati_tace(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        vista = build_run(_tira(u, c, 1, 1, 0))
        assert vista is not None and vista.tendenza is None

    def test_dice_da_che_parte_ci_si_ferma(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        vista = build_run(_tira(u, c, 1, 1, 1))
        assert vista is not None and vista.tendenza

    def test_senza_una_direzione_tace(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        vista = build_run(_tira(u, c, 3, 3, 3))
        assert vista is not None and vista.tendenza is None


class TestIlPezzoDiTavolo:
    def test_si_vede_la_meta_col_bersaglio(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        vista = build_run(_tira(u, c, 3))
        assert vista is not None and vista.target is not None
        assert vista.target.vista(vista.shots) == "230 -30 600 460"

    def test_un_colpo_dall_altra_parte_vuole_il_tavolo_intero(self, db_session):
        u, c = _utente(db_session), _esercizio(db_session)
        ShotRunService.record_shot(u.id, c.id, made=True, x=60, y=200)
        vista = build_run(ShotRunService.current(u.id, c.id))
        assert vista is not None and vista.target is not None
        assert vista.target.vista(vista.shots) == VISTA_INTERA
