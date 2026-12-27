"""Correggere un risultato in un turno superato (SPECIFICHE.md, «Correggere un
risultato»; ADR-101).

Un dato sbagliato si corregge anche se il turno dopo è già partito: gli
abbinamenti già fatti restano, le classifiche si ricalcolano e la correzione è
tracciata. Restano fermi il vincitore nel tabellone e i gironi quando la fase
finale è partita. Azzerare e riaprire, invece, solo nel turno corrente.
"""

from __future__ import annotations

import pytest

from models.base import db
from models.competition.models import Gara
from models.competition.round_manager import AdvancedRoundManager
from models.competition.round_service import RoundService
from models.exceptions import ConflictError
from models.match.correction_service import MatchCorrectionService
from models.match.match_service import MatchService
from models.match.models import Match, MatchCorrection, Rack
from models.match.scoring_service import ScoringService
from models.match.trio_scoring_service import TrioScoringService
from models.status_enum import GaraStatus, MatchStatus
from tests.new.integration.test_classifica_segue_i_risultati import (
    _chiudi,
    _in_pari,
    _partite,
    _righe,
)
from tests.new.integration.test_tabellone_dopo_i_gironi_pagine import (
    _fino_al_turno,
)
from tests.new.integration.test_tabellone_dopo_i_gironi_pagine import (
    _gara as gara_con_tabellone,
)
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import _gara, _login

pytestmark = pytest.mark.integration


def _al_turno(db_session, turno: int, **opzioni):
    """Una gara col turno indicato appena partito e i precedenti chiusi 5-2."""
    gara, direttore, _iscritti = _gara(db_session, **opzioni)
    for precedente in range(1, turno):
        _chiudi(gara.id, precedente)
        RoundService.start_next_round(gara.id, precedente + 1)
    db_session.commit()
    return gara, direttore


def _coppie(gara_id: int, turno: int) -> list[tuple]:
    return [(m.id, m.player1_id, m.player2_id) for m in _partite(gara_id, turno)]


def _ribalta(partita: Match, direttore) -> MatchCorrection:
    return MatchCorrectionService.correct_result(
        partita.id, 1, 5, corrected_by_id=direttore.id
    )


def _chiusa_dai_giocatori(partita: Match) -> None:
    p1, p2 = partita.player1_id, partita.player2_id
    for _ in range(5):
        ScoringService.add_rack_for_player(partita.id, p1, p1)
    MatchService.confirm_match_result(partita.id, p1)
    MatchService.confirm_match_result(partita.id, p2)


class TestAmalfi:
    def test_si_corregge_il_primo_turno_col_terzo_in_corso(self, db_session):
        gara, direttore = _al_turno(db_session, 3, giocatori=8, turni=4)
        partita = _partite(gara.id, 1)[0]
        perdente = partita.player2_id
        coppie = {t: _coppie(gara.id, t) for t in (2, 3)}
        prima = _righe(gara.id, 1)[perdente]

        traccia = _ribalta(partita, direttore)

        assert (traccia.previous_player1_score, traccia.new_player1_score) == (5, 1)
        assert traccia.corrected_by_id == direttore.id
        assert _in_pari(gara.id, 1)[perdente][1] == prima[1] + 1
        _in_pari(gara.id, 2)
        assert {t: _coppie(gara.id, t) for t in (2, 3)} == coppie
        assert db.session.get(Gara, gara.id).current_round == 3

    def test_il_turno_dopo_parte_dalla_classifica_corretta(self, db_session):
        """Il caso da cui nasce la regola: annullato il turno 3, si corregge il 1."""
        gara, direttore = _al_turno(db_session, 3, giocatori=8, turni=4)
        annullato, _messaggio = AdvancedRoundManager.cancel_round(gara.id, 3)
        assert annullato

        _ribalta(_partite(gara.id, 1)[0], direttore)
        _in_pari(gara.id, 2)
        RoundService.start_next_round(gara.id, 3)

        assert len(_partite(gara.id, 3)) == 4

    def test_azzerare_resta_del_turno_corrente(self, db_session):
        gara, _direttore = _al_turno(db_session, 2, giocatori=4)

        riuscito, motivo = AdvancedRoundManager.reset_match_with_validation(
            _partite(gara.id, 1)[0].id, autore_id=_direttore.id
        )

        assert not riuscito
        assert "Correggi il risultato" in motivo

    def test_durante_lo_spareggio_no(self, db_session):
        gara, _direttore = _al_turno(db_session, 2, giocatori=4)
        gara.status = GaraStatus.AWAITING_SSR.value
        db_session.commit()

        assert not MatchCorrectionService.can_correct(_partite(gara.id, 1)[0].id)[0]


class TestGironi:
    def test_il_girone_unico_si_corregge(self, db_session):
        gara, direttore = _al_turno(db_session, 2, giocatori=4, strategia="round_robin")
        partita = _partite(gara.id, 1)[0]

        _ribalta(partita, direttore)

        assert partita.winner_id == partita.player2_id

    def test_si_correggono_finche_la_fase_finale_non_parte(self, db_session):
        """Il tabellone è fatto dei qualificati: da lì i gironi sono fermi."""
        gara, _direttore, giocatori = gara_con_tabellone()
        gara = _fino_al_turno(gara, giocatori, 3)
        partita = _partite(gara.id, 1)[0]
        assert MatchCorrectionService.can_correct(partita.id)[0]

        RoundService.start_next_round(gara.id, 4)
        consentita, motivo = MatchCorrectionService.can_correct(partita.id)

        assert not consentita
        assert "fase finale" in motivo

    def test_nel_tabellone_dopo_i_gironi_il_vincitore_e_fermo(self, db_session):
        gara, _direttore, giocatori = gara_con_tabellone()
        gara = _fino_al_turno(gara, giocatori, 4)
        RoundService.start_next_round(gara.id, 5)

        perimetro = MatchCorrectionService.perimetro(_partite(gara.id, 4)[0])

        assert perimetro.consentita and perimetro.vincitore_fissato


class TestTabellone:
    @pytest.fixture
    def semifinali(self, db_session):
        return _al_turno(
            db_session, 2, giocatori=8, strategia="direct_elimination", turni=3
        )

    def test_il_punteggio_si_corregge(self, semifinali):
        gara, direttore = semifinali
        partita = _partite(gara.id, 1)[0]
        vincitore = partita.winner_id

        MatchCorrectionService.correct_result(
            partita.id, 5, 4, corrected_by_id=direttore.id
        )

        assert (partita.player2_score, partita.winner_id) == (4, vincitore)

    def test_il_vincitore_no(self, semifinali):
        gara, direttore = semifinali
        partita = _partite(gara.id, 1)[0]

        with pytest.raises(ConflictError):
            _ribalta(partita, direttore)

        db.session.expire_all()
        assert (partita.player1_score, partita.player2_score) == (5, 2)
        assert MatchCorrection.query.filter_by(match_id=partita.id).count() == 0

    def test_nel_turno_corrente_anche_il_vincitore(self, db_session):
        gara, direttore = _al_turno(
            db_session, 1, giocatori=8, strategia="direct_elimination", turni=3
        )
        partita = _chiudi(gara.id, 1)[0]

        _ribalta(partita, direttore)

        assert partita.winner_id == partita.player2_id


class TestIGiocatoriNonRiaprono:
    """La partita chiusa dalle due firme si riapre solo nel turno corrente."""

    def test_col_turno_dopo_partito(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        prima, ultima = _partite(gara.id)
        ScoringService.set_match_result_direct(prima.id, 5, 2)
        _chiusa_dai_giocatori(ultima)
        assert ultima.score_can_change

        RoundService.start_next_round(gara.id, 2)
        righe = _righe(gara.id, 1)

        assert not ultima.score_can_change
        with pytest.raises(ConflictError):
            ScoringService.remove_rack_for_player(
                ultima.id, ultima.player1_id, ultima.player1_id
            )
        assert ultima.status == MatchStatus.CONFIRMED_BY_BOTH.value
        assert _righe(gara.id, 1) == righe

    def test_nemmeno_il_trio(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=5, dispari="trio")
        partite = _partite(gara.id)
        trio = next(m for m in partite if m.is_trio).trio_match
        for m in partite:
            if not m.is_trio:
                ScoringService.set_match_result_direct(m.id, 5, 2)
        giri = trio.trio_config.num_rounds
        TrioScoringService.set_result_direct(trio.id, 2 * giri, giri, 0)
        partita = db.session.get(Match, trio.match_id)
        partita.status = MatchStatus.CONFIRMED_BY_BOTH.value
        RoundService.start_next_round(gara.id, 2)

        with pytest.raises(ConflictError):
            TrioScoringService.remove_last_rack(trio.id, trio.player1_id)

        assert partita.status == MatchStatus.CONFIRMED_BY_BOTH.value


class TestNessunaRiscritturaSenzaTraccia:
    def test_il_risultato_secco_rifiuta_la_partita_chiusa(self, db_session, client):
        gara, direttore = _al_turno(db_session, 2, giocatori=4)
        partita_id = _partite(gara.id, 1)[0].id
        _login(client, direttore)

        client.post(
            f"/admin/match/{partita_id}/set_result",
            data={"player1_score": 0, "player2_score": 5},
        )

        db.session.expire_all()
        partita = db.session.get(Match, partita_id)
        assert (partita.player1_score, partita.player2_score) == (5, 2)

    def test_il_triangolo_di_un_turno_superato_non_si_toglie(self, db_session, client):
        gara, direttore = _al_turno(db_session, 2, giocatori=4)
        partita_id = _partite(gara.id, 1)[0].id
        rack_id = Rack.query.filter_by(match_id=partita_id).first().id
        _login(client, direttore)

        risposta = client.post(f"/admin/match/rack/{rack_id}/remove")

        assert risposta.status_code == 409
        assert Rack.query.filter_by(match_id=partita_id).count() == 7


class TestLePagine:
    def test_la_riga_del_turno_superato_si_corregge(self, db_session, client):
        gara, direttore = _al_turno(db_session, 2, giocatori=4)
        gara_id, partita_id = gara.id, _partite(gara.id, 1)[0].id
        _ribalta(_partite(gara_id, 1)[0], direttore)
        db_session.commit()
        _login(client, direttore)

        pagina = client.get(f"/admin/gara/{gara_id}").get_data(as_text=True)

        assert 'data-turno-superato="1"' in pagina
        # «corretto» porta a chi, quando e che cosa.
        assert f"/admin/match/{partita_id}#correzioni" in pagina

    def test_la_partita_dice_chi_e_da_cosa_a_cosa(self, db_session, client):
        gara, direttore = _al_turno(db_session, 2, giocatori=4)
        partita = _partite(gara.id, 1)[0]
        partita_id, nome = partita.id, direttore.username
        _ribalta(partita, direttore)
        db_session.commit()
        _login(client, direttore)

        pagina = client.get(f"/admin/match/{partita_id}").get_data(as_text=True)

        riquadro = pagina.split('id="correzioni"')[1].split("</section>")[0]
        assert nome in riquadro
        assert "5–2" in riquadro and "1–5" in riquadro
        assert "Gli abbinamenti già fatti restano" in pagina
