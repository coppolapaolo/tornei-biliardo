"""«Ho finito»: oggi contro il solito, il record, e l'esercizio dopo."""

from __future__ import annotations

import uuid
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from models.base import db, utc_now
from models.challenge.consigli import prossimo_esercizio
from models.challenge.fine_esercizio import (
    FineEsercizio,
    VersoIlPasso,
    e_adesso,
    fine_esercizio,
)
from models.challenge.models import Challenge, ChallengeAttempt
from models.challenge.profile_service import ChallengeProfileService
from models.challenge.vocabulary import Abilita
from models.grafici.biglie import MASSIMO, Bilia, biglie
from models.obiettivo import GoalKind, TrainingGoalService
from models.user.models import User

pytestmark = pytest.mark.unit

UTC = ZoneInfo("UTC")


@pytest.fixture(autouse=True)
def contesto(app):
    with app.test_request_context():
        yield


def _giocatore() -> int:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=f"f_{sigla}", email=f"f_{sigla}@test.local")
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    return user.id


def _esercizio(*, massimo=10, livello=None, abilita=None) -> Challenge:
    esercizio = Challenge(
        title="Prova",
        description="x",
        image_path="x.png",
        pass_fail_only=massimo is None,
        max_score=massimo,
        declared_level=livello,
        is_active=True,
    )
    db.session.add(esercizio)
    db.session.commit()
    if abilita:
        ChallengeProfileService.set_profile(esercizio.id, abilita=[abilita.value])
        esercizio.declared_level = livello
        db.session.commit()
    return esercizio


def _prove(esercizio, chi, valori, *, giorni_fa=0) -> None:
    for valore in valori:
        db.session.add(
            ChallengeAttempt(
                challenge_id=esercizio.id,
                user_id=chi,
                completed=True,
                score=None if esercizio.pass_fail_only else valore,
                passed=bool(valore) if esercizio.pass_fail_only else None,
                attempted_at=utc_now() - timedelta(days=giorni_fa),
            )
        )
    db.session.commit()


def _fine(esercizio, chi) -> FineEsercizio:
    fine = fine_esercizio(esercizio, chi, UTC)
    assert fine is not None
    return fine


class TestOggiControIlSolito:
    def test_senza_prove_di_oggi_non_c_e_riepilogo(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        _prove(esercizio, chi, [5], giorni_fa=2)
        assert fine_esercizio(esercizio, chi, UTC) is None

    @pytest.mark.parametrize(
        "oggi, frase",
        [
            ([6, 8], "2 sopra la tua media di prima: 5."),
            ([4, 5], "0,5 sotto la tua media di prima: 5."),
            ([5], "Come la tua media di prima: 5."),
        ],
    )
    def test_il_solito_non_contiene_oggi(self, db_session, oggi, frase):
        esercizio, chi = _esercizio(), _giocatore()
        _prove(esercizio, chi, [4, 6], giorni_fa=2)
        _prove(esercizio, chi, oggi)
        assert _fine(esercizio, chi).frase == frase

    def test_la_prima_volta_non_c_e_un_solito_ne_un_record(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        _prove(esercizio, chi, [3, 9])
        fine = _fine(esercizio, chi)
        assert (fine.cifra, fine.accanto) == ("6", "su 10, in 2 prove")
        assert fine.frase == "È la tua prima volta su questo esercizio."
        assert fine.record is None
        assert fine.grafico.riferimento is None

    def test_riuscito_o_no_conta_le_riuscite(self, db_session):
        esercizio, chi = _esercizio(massimo=None), _giocatore()
        _prove(esercizio, chi, [1, 0, 0, 0], giorni_fa=2)
        _prove(esercizio, chi, [1, 0, 1])
        fine = _fine(esercizio, chi)
        assert (fine.cifra, fine.accanto) == ("2", "riuscite su 3 prove")
        assert fine.frase == "Di solito ne riesci 25 su 100."


class TestRecord:
    def test_si_accende_solo_se_batte_quello_di_prima(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        _prove(esercizio, chi, [8], giorni_fa=3)
        _prove(esercizio, chi, [8, 4])
        assert _fine(esercizio, chi).record is None
        _prove(esercizio, chi, [9, 5])
        fine = _fine(esercizio, chi)
        assert fine.record is not None
        assert (fine.record.valore, fine.record.prima) == (9, 8)
        assert [p.bilia.oro for p in fine.grafico.posate] == [
            False,
            False,
            True,
            False,
        ]


class TestLaMigliore:
    def test_batte_ogni_altro_giorno(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        _prove(esercizio, chi, [5, 7], giorni_fa=3)
        _prove(esercizio, chi, [6], giorni_fa=2)
        _prove(esercizio, chi, [7])
        assert _fine(esercizio, chi).migliore is True
        _prove(esercizio, chi, [2])
        assert _fine(esercizio, chi).migliore is False

    def test_con_un_giorno_solo_alle_spalle_non_e_un_primato(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        _prove(esercizio, chi, [2], giorni_fa=2)
        _prove(esercizio, chi, [9])
        assert _fine(esercizio, chi).migliore is False


class TestVersoIlPasso:
    @pytest.mark.parametrize(
        "quota, pronto, riempito", [(35, False, 50), (80, True, 100)]
    )
    def test_dice_quanto_manca(self, quota, pronto, riempito):
        passo = VersoIlPasso(Challenge(title="x"), quota)
        assert (passo.pronto, passo.riempito) == (pronto, riempito)

    def test_e_quello_dopo_nella_famiglia(self, db_session):
        chi, primo, secondo = _giocatore(), _esercizio(), _esercizio()
        for posto, esercizio in enumerate((primo, secondo), start=1):
            esercizio.family, esercizio.family_step = "Ferma", posto
        db.session.commit()
        passo = e_adesso(primo, chi, 60).passo
        assert passo is not None
        assert (passo.challenge.id, passo.pronto) == (secondo.id, False)
        assert e_adesso(primo, chi, None).passo is None
        assert e_adesso(secondo, chi, 60).passo is None


class TestObiettivo:
    def test_compare_solo_quello_di_questo_esercizio(self, db_session):
        esercizio, altro, chi = _esercizio(), _esercizio(), _giocatore()
        for ognuno in (esercizio, altro):
            TrainingGoalService.create(
                chi, kind=GoalKind.ESERCIZIO, target=9, challenge_id=ognuno.id
            )
        _prove(esercizio, chi, [5])
        obiettivi = _fine(esercizio, chi).obiettivi
        assert [o.goal.challenge_id for o in obiettivi] == [esercizio.id]


class TestEsercizioDopo:
    @pytest.mark.parametrize("quota, atteso", [(80, 3), (20, 1)])
    def test_un_gradino_sopra_o_sotto_nella_stessa_abilita(
        self, db_session, quota, atteso
    ):
        chi = _giocatore()
        fatto = _esercizio(livello=2, abilita=Abilita.DIFESA)
        for livello in (1, 2, 3):
            _esercizio(livello=livello, abilita=Abilita.DIFESA)
        dopo = prossimo_esercizio(fatto, chi, quota=quota)
        assert dopo is not None
        assert dopo.challenge.declared_level == atteso
        assert Abilita.DIFESA in dopo.challenge.abilita

    def test_senza_altri_consigli_resta_la_stessa_abilita(self, db_session):
        chi = _giocatore()
        fatto = _esercizio(livello=2, abilita=Abilita.SPACCATA)
        altro = _esercizio(livello=5, abilita=Abilita.SPACCATA)
        dopo = prossimo_esercizio(fatto, chi, quota=50)
        assert dopo is not None
        assert dopo.challenge.id == altro.id

    def test_non_ripropone_l_esercizio_appena_finito(self, db_session):
        chi = _giocatore()
        fatto = _esercizio()
        TrainingGoalService.create(
            chi, kind=GoalKind.ESERCIZIO, target=9, challenge_id=fatto.id
        )
        dopo = prossimo_esercizio(fatto, chi, quota=50)
        assert dopo is None or dopo.challenge.id != fatto.id


class TestBiglie:
    def test_restano_le_ultime_e_le_migliori_stanno_in_alto(self):
        fila = biglie([Bilia(str(n), n / 10) for n in range(MASSIMO + 2)])
        assert [p.bilia.scritta for p in fila.posate][0] == "2"
        assert len(fila.posate) == MASSIMO
        assert fila.posate[0].y > fila.posate[-1].y

    def test_uno_scarto_piccolo_resta_piccolo(self):
        fila = biglie([Bilia("80", 0.80), Bilia("81", 0.81)])
        assert abs(fila.posate[0].y - fila.posate[1].y) < 5

    def test_i_posti_vuoti_stanno_in_coda_sulla_linea(self):
        fila = biglie([Bilia("5", 0.5)], 0.7, posti=4)
        assert len(fila.vuote) == 3
        assert {y for _x, y in fila.vuote} == {fila.riferimento}
        assert min(x for x, _y in fila.vuote) > fila.posate[0].x

    def test_prove_tutte_uguali_stanno_a_mezza_altezza(self):
        fila = biglie([Bilia("5", 0.5)] * 3, 0.5)
        assert {p.y for p in fila.posate} == {fila.altezza / 2}
        assert fila.riferimento == fila.altezza / 2
