"""`SpareggioService.stato`: a che punto è lo spareggio, per la pagina."""

from __future__ import annotations

import pytest

from models.base import db
from models.competition.models import Gara
from models.competition.spareggio_service import SpareggioService, StatoSpareggio
from models.competition.state_service import StateService
from models.status_enum import GaraStatus
from tests.new.integration.test_classifica_segue_i_risultati import _chiudi
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import _gara

pytestmark = pytest.mark.integration


def _stato(gara_id: int) -> StatoSpareggio:
    db.session.expire_all()
    return SpareggioService.stato(db.session.get(Gara, gara_id))


def test_dal_pari_merito_alla_gara_conclusa(db_session):
    """Due vittorie 5-2: pari per il 1° e 2° posto, e i due sconfitti per il 3°."""
    gara, _direttore, _iscritti = _gara(db_session, giocatori=4, turni=1)
    assert _stato(gara.id).gruppi == [], "nessun turno chiuso, nessun pari merito"

    partite = _chiudi(gara.id)
    stato = _stato(gara.id)
    assert [g["position"] for g in stato.gruppi] == [1, 3]
    assert (stato.da_sciogliere, stato.in_corso, stato.modificabile) == (
        True,
        False,
        True,
    )
    assert stato.punteggi == {}

    StateService.start_ssr(gara)
    assert _stato(gara.id).in_corso

    vince, perde = partite[0].player1_id, partite[1].player1_id
    SpareggioService.save_ssr_scores_for_group(gara.id, 1, {vince: 3, perde: 0})
    stato = _stato(gara.id)
    assert stato.punteggi == {vince: 3, perde: 0}, "zero è un punteggio"
    assert stato.da_sciogliere, "manca il gruppo del 3° posto"

    terzo, quarto = partite[0].player2_id, partite[1].player2_id
    SpareggioService.save_ssr_scores_for_group(gara.id, 3, {terzo: 2, quarto: 1})
    assert not _stato(gara.id).da_sciogliere

    db.session.get(Gara, gara.id).status = GaraStatus.COMPLETED.value
    db.session.commit()
    stato = _stato(gara.id)
    assert len(stato.gruppi) == 2, "a gara conclusa i gruppi si vedono ancora"
    # Anche dopo la chiusura si registra o si corregge, con la traccia (ADR-104).
    assert stato.modificabile


def test_prima_dell_avvio_non_c_e_niente(db_session):
    gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
    gara.status = GaraStatus.INSCRIPTION.value
    assert SpareggioService.stato(gara) == StatoSpareggio()
