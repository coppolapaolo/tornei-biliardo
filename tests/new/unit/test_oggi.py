"""«Oggi»: una proposta sola in cima, i motivi sotto, i giorni accanto."""

from __future__ import annotations

import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from models.base import db, utc_now
from models.challenge.models import Challenge, ChallengeAttempt
from models.challenge.oggi import GIORNI, QUANTE, build_oggi
from models.training_sheet.measure import SheetMeasure
from models.training_sheet.models import TrainingSession
from models.training_sheet.services import SheetItemSpec, TrainingSheetService
from models.training_sheet.session_service import TrainingSessionService
from models.user.models import User

pytestmark = pytest.mark.unit

UTC = ZoneInfo("UTC")


@pytest.fixture(autouse=True)
def contesto(app):
    with app.test_request_context():
        yield


def _giocatore() -> int:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=f"o_{sigla}", email=f"o_{sigla}@test.local")
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    return user.id


def _esercizio(titolo="Prova", *, pass_fail=False) -> Challenge:
    esercizio = Challenge(
        title=titolo,
        description="x",
        image_path="x.png",
        pass_fail_only=pass_fail,
        max_score=None if pass_fail else 10,
        is_active=True,
    )
    db.session.add(esercizio)
    db.session.commit()
    return esercizio


def _prova(chi, esercizio, *, giorni_fa=0) -> None:
    db.session.add(
        ChallengeAttempt(
            challenge_id=esercizio.id,
            user_id=chi,
            completed=True,
            score=5,
            attempted_at=utc_now() - timedelta(days=giorni_fa),
        )
    )
    db.session.commit()


def _seduta_aperta(chi, *titoli) -> TrainingSession:
    attore = db.session.get(User, chi)
    assert attore is not None
    scheda = TrainingSheetService.create_sheet(attore, "Tecnica di base")
    TrainingSheetService.save_composition(
        scheda.id,
        attore,
        name="Tecnica di base",
        items=[
            SheetItemSpec(
                challenge_id=_esercizio(titolo, pass_fail=True).id,
                measure=SheetMeasure.MADE,
                amount=5,
            )
            for titolo in titoli
        ],
    )
    return TrainingSessionService.start(scheda.id, attore)


class TestInCima:
    def test_senza_storia_non_c_e_niente_da_riprendere(self, db_session):
        _esercizio()
        oggi = build_oggi(_giocatore(), UTC)
        assert (oggi.seduta, oggi.riprendi, oggi.catalogo_vuoto) == (None, None, False)

    def test_si_riprende_l_ultimo_provato(self, db_session):
        chi, prima, dopo = _giocatore(), _esercizio(), _esercizio()
        _prova(chi, prima, giorni_fa=2)
        _prova(chi, dopo, giorni_fa=1)
        oggi = build_oggi(chi, UTC)
        assert oggi.riprendi is not None
        assert oggi.riprendi.challenge.id == dopo.id
        assert dopo.id not in [p.challenge.id for p in oggi.per_te]

    def test_la_seduta_a_meta_prende_il_posto_dell_esercizio(self, db_session):
        chi, provato = _giocatore(), _esercizio()
        _prova(chi, provato)
        seduta = _seduta_aperta(chi, "Uno", "Due")
        oggi = build_oggi(chi, UTC)
        assert oggi.riprendi is None
        assert oggi.seduta is not None
        assert oggi.seduta.id == seduta.id
        assert oggi.seduta.passi == [False, False]
        # In cima c'è il disegno dell'esercizio da cui si riprende.
        assert oggi.seduta.prossimo is not None
        assert oggi.seduta.prossimo.title == "Uno"
        assert oggi.seduta.restano == ["Uno", "Due"]
        # L'esercizio non si perde: scende in testa a «Per te».
        assert oggi.per_te[0].challenge.id == provato.id


class TestPerTe:
    def test_poche_righe_senza_doppioni_e_tutte_col_motivo(self, db_session):
        chi, altro = _giocatore(), _giocatore()
        for _n in range(QUANTE + 2):
            _prova(altro, _esercizio())
        per_te = build_oggi(chi, UTC).per_te
        assert len(per_te) == QUANTE
        assert len({p.challenge.id for p in per_te}) == QUANTE
        assert all(p.reason for p in per_te)


class TestSetteGiorni:
    def test_conta_i_giorni_e_non_le_prove(self, db_session):
        chi, esercizio = _giocatore(), _esercizio()
        for giorni_fa in (0, 0, 2, GIORNI):
            _prova(chi, esercizio, giorni_fa=giorni_fa)
        oggi = build_oggi(chi, UTC)
        assert [g.allenato for g in oggi.settimana] == [
            False,
            False,
            False,
            False,
            True,
            False,
            True,
        ]
        assert oggi.giorni_allenati == 2
        assert [g.oggi for g in oggi.settimana] == [False] * 6 + [True]
