"""La storia di un giocatore su un esercizio, per la sua pagina."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from models.base import db
from models.challenge.difficulty import measure
from models.challenge.models import Challenge, ChallengeAttempt
from models.challenge.storia import MAX_PUNTI, confronto, giorni_di_prove, storia
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.unit

ROMA = ZoneInfo("Europe/Rome")
INIZIO = datetime(2026, 1, 10, 20, 0)


@pytest.fixture(autouse=True)
def contesto(app):
    with app.test_request_context():
        yield


def _giocatore() -> int:
    sigla = uuid.uuid4().hex[:8]
    user = User(
        username=f"s_{sigla}", email=f"s_{sigla}@test.local", role=UserRole.PLAYER.value
    )
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    return user.id


def _esercizio(**campi) -> Challenge:
    valori = dict(
        title="Prova",
        description="x",
        image_path="x.png",
        pass_fail_only=False,
        max_score=10,
        is_active=True,
    )
    esercizio = Challenge(**{**valori, **campi})
    db.session.add(esercizio)
    db.session.commit()
    return esercizio


def _prove(esercizio, user_id, valori, *, ogni=timedelta(days=1)) -> None:
    for n, valore in enumerate(valori):
        netto = esercizio.pass_fail_only
        db.session.add(
            ChallengeAttempt(
                challenge_id=esercizio.id,
                user_id=user_id,
                completed=True,
                score=int(valore),
                passed=bool(valore) if netto else None,
                attempted_at=INIZIO + ogni * n,
            )
        )
    db.session.commit()


def test_senza_prove_non_c_e_niente_da_raccontare(db_session):
    vuota = storia(_esercizio(), _giocatore(), ROMA)
    assert not vuota.provato
    assert vuota.cifra is None and vuota.grafico is None


def test_la_cifra_e_la_media_delle_ultime_cinque(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [0, 6, 6, 6, 6, 7])
    sua = storia(esercizio, chi, ROMA)
    assert (sua.cifra, sua.contate, sua.record) == ("6,2", 5, 7)
    # Con sei prove i due gruppi di cinque si toccano: il cambio non si dice.
    assert sua.cambio is None


def test_il_cambio_confronta_le_ultime_cinque_con_le_prime(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [4] * 5 + [6, 6, 5, 6, 5])
    sua = storia(esercizio, chi, ROMA)
    assert sua.cambio == 1.6
    assert sua.cambio_scritto == "+1,6"
    assert sua.dal == INIZIO.date()


def test_dieci_prove_della_stessa_sera_non_sono_un_miglioramento(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [2] * 5 + [9] * 5, ogni=timedelta(minutes=2))
    sua = storia(esercizio, chi, ROMA)
    assert sua.cambio is None
    # Nel grafico stanno in fila, non una sopra l'altra.
    assert sua.grafico is not None
    ascisse = [p.x for p in sua.grafico.punti]
    assert ascisse == sorted(set(ascisse)) and len(ascisse) == 10


def test_il_record_si_accende_una_volta_sola_sull_ultima_prova_che_l_ha_fatto(
    db_session,
):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [8, 3, 8, 5])
    grafico = storia(esercizio, chi, ROMA).grafico
    assert grafico is not None
    assert [p.segno.record for p in grafico.punti] == [False, False, True, False]


def test_riuscito_o_no_conta_le_riuscite_e_non_ha_record(db_session):
    esercizio = _esercizio(pass_fail_only=True, max_score=None)
    chi = _giocatore()
    _prove(esercizio, chi, [0] * 5 + [1, 0, 1, 1, 0])
    sua = storia(esercizio, chi, ROMA)
    assert (sua.cifra, sua.contate, sua.record) == ("3", 5, None)
    assert sua.cambio == 3
    assert sua.grafico is not None
    assert not any(p.segno.record for p in sua.grafico.punti)


def test_senza_un_massimo_il_fondoscala_e_il_proprio_record(db_session):
    esercizio, chi = _esercizio(max_score=None), _giocatore()
    _prove(esercizio, chi, [10, 20, 40])
    grafico = storia(esercizio, chi, ROMA).grafico
    assert grafico is not None
    assert [p.segno.quota for p in grafico.punti] == [0.25, 0.5, 1.0]


def test_con_due_prove_c_e_la_cifra_ma_non_il_grafico(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [4, 8])
    sua = storia(esercizio, chi, ROMA)
    assert (sua.cifra, sua.grafico) == ("6", None)


def test_tutte_prove_a_zero_si_disegnano_sul_fondo(db_session):
    esercizio, chi = _esercizio(max_score=None), _giocatore()
    _prove(esercizio, chi, [0, 0, 0])
    grafico = storia(esercizio, chi, ROMA).grafico
    assert grafico is not None
    assert {p.segno.quota for p in grafico.punti} == {0.0}


def test_il_grafico_si_ferma_alle_piu_recenti(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [n % 10 for n in range(MAX_PUNTI + 7)])
    sua = storia(esercizio, chi, ROMA)
    assert sua.grafico is not None
    assert len(sua.grafico.punti) == MAX_PUNTI
    assert len(sua.prove) == MAX_PUNTI + 7


def test_le_prove_degli_altri_non_entrano(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, _giocatore(), [9, 9])
    assert not storia(esercizio, chi, ROMA).provato


def test_i_mesi_seguono_il_fuso_di_chi_legge(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    db.session.add(
        ChallengeAttempt(
            challenge_id=esercizio.id,
            user_id=chi,
            completed=True,
            score=5,
            # Le 23:30 UTC del 31 gennaio a Roma sono già febbraio.
            attempted_at=datetime(2026, 1, 31, 23, 30),
        )
    )
    db.session.commit()
    _prove(esercizio, chi, [4])
    mesi = giorni_di_prove(esercizio, chi, ROMA)
    assert [(m.month, len(giorni)) for m, giorni in mesi] == [(2, 1), (1, 1)]


def test_un_giorno_ha_le_sue_prove_in_ordine_la_media_e_le_note(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    _prove(esercizio, chi, [4, 9, 6], ogni=timedelta(minutes=5))
    ultima = ChallengeAttempt.query.filter_by(user_id=chi, score=6).one()
    ultima.notes = "panno lento"
    db.session.commit()
    [(_mese, [giorno])] = giorni_di_prove(esercizio, chi, ROMA)
    assert [(p.scritta, p.record) for p in giorno.prove] == [
        ("4", False),
        ("9", True),
        ("6", False),
    ]
    assert giorno.prove[0].testo == "21:00, 4 su 10"
    assert (giorno.cifra, giorno.note, giorno.dove) == ("6,3", ["panno lento"], [])
    # Il riepilogo suo ce l'ha solo chi si registra colpo per colpo.
    assert {p.attempt_id for p in giorno.prove} == {None}


def test_riuscito_o_no_conta_le_riuscite_del_giorno(db_session):
    esercizio = _esercizio(pass_fail_only=True, max_score=None)
    chi = _giocatore()
    _prove(esercizio, chi, [1, 0, 1], ogni=timedelta(minutes=5))
    [(_mese, [giorno])] = giorni_di_prove(esercizio, chi, ROMA)
    assert giorno.cifra == "2 su 3"
    assert [p.scritta for p in giorno.prove] == ["✓", "✗", "✓"]


def test_il_confronto_e_nella_stessa_unita_della_propria_cifra(db_session):
    esercizio, chi = _esercizio(max_score=20), _giocatore()
    for valore in (10, 10, 13):
        _prove(esercizio, _giocatore(), [valore] * 2)
    altri = confronto(esercizio, chi, measure(esercizio))
    assert altri is not None
    assert (altri.titolo, altri.giocatori, altri.cifra) == ("Chi l'ha provato", 3, "11")


def test_con_due_giocatori_il_confronto_tace(db_session):
    esercizio, chi = _esercizio(), _giocatore()
    for valore in (4, 6):
        _prove(esercizio, _giocatore(), [valore] * 4)
    assert confronto(esercizio, chi, measure(esercizio)) is None
