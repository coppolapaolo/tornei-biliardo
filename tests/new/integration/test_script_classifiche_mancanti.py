"""Lo script che scrive le classifiche di turno rimaste indietro (ADR-097)."""

from __future__ import annotations

import pytest

from models.base import db
from models.classification.models import RoundClassification
from models.status_enum import GaraStatus
from scripts.scrivi_classifiche_di_turno_mancanti import scrivi, turni_mancanti
from tests.new.integration.test_classifica_segue_i_risultati import _chiudi, _righe
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import _gara

pytestmark = pytest.mark.integration


def _gara_conclusa(db_session, *, turni=1, strategia="amalfi"):
    gara, _direttore, _iscritti = _gara(
        db_session, giocatori=6, turni=turni, strategia=strategia
    )
    for turno in range(1, turni + 1):
        _chiudi(gara.id, turno)
    gara.status = GaraStatus.COMPLETED.value
    db.session.commit()
    return gara


def test_scrive_solo_i_turni_senza_righe(db_session):
    gara = _gara_conclusa(db_session)
    attese = _righe(gara.id)
    assert turni_mancanti(gara.id) == []

    RoundClassification.query.filter_by(gara_id=gara.id, round_number=1).delete()
    db.session.commit()
    mancanti = turni_mancanti(gara.id)
    assert mancanti == [(gara.id, [1])]
    assert _righe(gara.id) == {}, "elencare non scrive"

    scrivi(mancanti)

    assert _righe(gara.id) == attese
    assert turni_mancanti(gara.id) == []


def test_un_turno_aperto_non_manca(db_session):
    gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
    assert turni_mancanti(gara.id) == []


def test_nella_formula_casuale_conta_la_sola_complessiva(db_session):
    gara = _gara_conclusa(db_session, turni=2, strategia="random")
    RoundClassification.query.filter_by(gara_id=gara.id).delete()
    db.session.commit()

    assert turni_mancanti(gara.id) == [(gara.id, [2])]
