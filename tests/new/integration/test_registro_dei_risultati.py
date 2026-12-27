"""Il registro dei risultati (SPECIFICHE.md, «Correggere un risultato»; ADR-103).

Chi corregge o azzera una partita, annulla l'avvio di un turno o lo spareggio
lascia scritto chi, quando e che cosa. La traccia resta anche quando la
partita non c'è più.
"""

from __future__ import annotations

import pytest

from models.base import db
from models.competition.round_manager import AdvancedRoundManager
from models.competition.round_service import RoundService
from models.competition.state_service import StateService
from models.classification.models import GaraClassification
from models.match.correction_service import MatchCorrectionService
from models.match.models import Match, MatchCorrection, MatchCorrectionKind
from models.match.scoring_service import ScoringService
from models.match.trio_scoring_service import TrioScoringService
from models.status_enum import GaraStatus
from models.storia.models import SettingsChangeAction
from models.storia.registro import registro_della_gara
from tests.new.integration.test_classifica_segue_i_risultati import _chiudi, _partite
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import _gara, _login

pytestmark = pytest.mark.integration


@pytest.fixture
def giocata(db_session):
    """Il primo turno chiuso 5-2, e il direttore."""
    gara, direttore, _iscritti = _gara(db_session, giocatori=4, turni=3)
    _chiudi(gara.id, 1)
    db_session.commit()
    return gara, direttore


def _azzera(partita: Match, direttore) -> None:
    riuscito, motivo = AdvancedRoundManager.reset_match_with_validation(
        partita.id, autore_id=direttore.id
    )
    assert riuscito, motivo


def test_azzerare_lascia_il_punteggio_cancellato(giocata):
    gara, direttore = giocata
    partita = _partite(gara.id, 1)[0]
    giocatori = [partita.player1_id, partita.player2_id]

    _azzera(partita, direttore)

    (voce,) = registro_della_gara(gara.id)
    traccia = voce.partita
    assert traccia is not None and traccia.azzerata
    assert voce.autore.id == direttore.id
    assert [g.id for g in traccia.giocatori] == giocatori
    assert (traccia.previous_player1_score, traccia.previous_player2_score) == (5, 2)
    assert traccia.new_player1_score is None


def test_azzerare_una_partita_mai_giocata_non_lascia_niente(db_session):
    gara, direttore, _iscritti = _gara(db_session, giocatori=4)

    _azzera(_partite(gara.id, 1)[0], direttore)

    assert registro_della_gara(gara.id) == []


def test_una_partita_azzerata_e_rigiocata_non_e_corretta(giocata):
    gara, direttore = giocata
    partita = _partite(gara.id, 1)[0]
    _azzera(partita, direttore)
    assert not partita.is_corrected

    _chiudi(gara.id, 1)
    MatchCorrectionService.correct_result(partita.id, 1, 5, direttore.id)
    db.session.expire_all()

    assert db.session.get(Match, partita.id).is_corrected


def test_la_traccia_sopravvive_al_turno_annullato(giocata, db_session):
    """Prima annullare un turno con una partita corretta falliva: la riga
    della correzione non poteva stare senza la sua partita."""
    gara, direttore = giocata
    RoundService.start_next_round(gara.id, 2)
    _chiudi(gara.id, 2)
    corretta = _partite(gara.id, 2)[0]
    MatchCorrectionService.correct_result(corretta.id, 1, 5, direttore.id)
    AdvancedRoundManager.bulk_reset_round_matches(gara.id, 2, autore_id=direttore.id)

    RoundService.cancel_current_round_startup(gara.id, direttore)

    assert _partite(gara.id, 2) == []
    tracce = MatchCorrection.query.filter_by(gara_id=gara.id).all()
    assert [t.kind for t in tracce].count(MatchCorrectionKind.AZZERAMENTO) == 2
    assert [t.kind for t in tracce].count(MatchCorrectionKind.CORREZIONE) == 1
    assert all(t.match_id is None and t.round_number == 2 for t in tracce)
    atto = registro_della_gara(gara.id)[0].atto
    assert atto is not None and atto.action == SettingsChangeAction.ANNULLA_AVVIO
    assert atto.fields[0].old_value == "2"
    assert atto.author_id == direttore.id


@pytest.mark.parametrize("strada", ["avvio", "turno"])
def test_ogni_strada_per_annullare_il_primo_turno_lascia_traccia(db_session, strada):
    gara, direttore, _iscritti = _gara(db_session, giocatori=4)
    if strada == "avvio":
        RoundService.cancel_first_round_startup(gara.id, direttore)
    else:
        riuscito, motivo = AdvancedRoundManager.cancel_round(gara.id, 1, direttore)
        assert riuscito, motivo

    (voce,) = registro_della_gara(gara.id)
    assert voce.atto is not None and voce.atto.fields[0].old_value == "1"


def test_lo_spareggio_annullato_tiene_i_punteggi(giocata, db_session, client):
    gara, direttore = giocata
    chi = _partite(gara.id, 1)[0].player1
    GaraClassification.query.filter_by(gara_id=gara.id, user_id=chi.id).delete()
    db_session.add(
        GaraClassification(
            gara_id=gara.id, user_id=chi.id, position=1, spot_shot_wins=4
        )
    )
    gara.status = GaraStatus.AWAITING_SSR.value
    db_session.commit()

    StateService.cancel_ssr(gara, direttore)

    (voce,) = registro_della_gara(gara.id)
    assert voce.atto is not None
    assert voce.atto.action == SettingsChangeAction.ANNULLA_SPAREGGIO
    assert voce.atto.fields[0].old_value == f"{chi.id}:4"
    pagina = client.get(f"/gara/{gara.id}/registro").get_data(as_text=True)
    assert f"{chi.username} 4" in pagina


def test_la_pagina_la_legge_chiunque(giocata, client):
    gara, direttore = giocata
    prima, seconda = _partite(gara.id, 1)[:2]
    MatchCorrectionService.correct_result(
        prima.id, 1, 5, direttore.id, note="punteggio invertito"
    )
    _azzera(seconda, direttore)

    risposta = client.get(f"/gara/{gara.id}/registro")

    pagina = risposta.get_data(as_text=True)
    assert risposta.status_code == 200
    assert "punteggio invertito" in pagina
    assert "azzerata" in pagina
    assert pagina.count(direttore.username) >= 2
    assert f"/admin/match/{prima.id}#correzioni" in pagina


def test_il_trio_di_un_turno_superato_non_si_azzera(db_session, client):
    """L'indirizzo dell'azzeramento del trio non guardava il turno."""
    gara, direttore, _iscritti = _gara(db_session, giocatori=5, dispari="trio")
    partite = _partite(gara.id, 1)
    trio = next(m for m in partite if m.is_trio).trio_match
    for m in partite:
        if not m.is_trio:
            ScoringService.set_match_result_direct(m.id, 5, 2)
    giri = trio.trio_config.num_rounds
    TrioScoringService.set_result_direct(trio.id, 2 * giri, giri, 0)
    RoundService.start_next_round(gara.id, 2)
    db_session.commit()
    _login(client, direttore)

    risposta = client.post(f"/admin/gara/trio/{trio.id}/reset")

    assert risposta.status_code == 409
    assert MatchCorrection.query.filter_by(gara_id=gara.id).count() == 0
