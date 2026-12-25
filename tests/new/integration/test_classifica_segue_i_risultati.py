"""La classifica di turno la scrive chi cambia un risultato (ADR-097).

Una regola: **le righe di un turno esistono se e solo se il turno è chiuso**, e
dicono quello che dicono le partite. Qui c'è un test per ogni strada che cambia
un risultato, e nessuno apre la pagina della gara: fino al 2026-12-25 era
quella visita a scrivere la classifica.

`_in_pari` è il controllo comune: confronta le righe salvate con un calcolo
rifatto da capo sulle partite.
"""

from __future__ import annotations

import pytest
from sqlalchemy import event

from models.base import db
from models.classification.classifica_di_turno import (
    aggiorna_classifiche,
    classifica_corrente,
)
from models.classification.models import RoundClassification
from models.challenge.services import ChallengeService
from models.competition.models import Gara
from models.competition.round_service import RoundService
from models.competition.state_service import StateService
from models.competition.withdraw_policy_service import WithdrawPolicyService
from models.match.correction_service import MatchCorrectionService
from models.match.match_service import MatchService
from models.match.models import Match
from models.match.rack_service import RackService
from models.match.scoring_service import ScoringService
from models.match.trio_scoring_service import TrioScoringService
from models.status_enum import GaraStatus, MatchStatus
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import (
    _convalida_x,
    _gara,
    _login,
)

pytestmark = pytest.mark.integration


def _righe(gara_id: int, turno: int = 1) -> dict[int, tuple]:
    db.session.expire_all()
    return {
        r.user_id: (r.position, r.matches_won, r.rack_difference)
        for r in RoundClassification.query.filter_by(
            gara_id=gara_id, round_number=turno
        )
    }


def _in_pari(gara_id: int, turno: int = 1) -> dict[int, tuple]:
    """Le righe del turno, verificate contro un ricalcolo da capo."""
    salvate = _righe(gara_id, turno)
    RoundClassification.calculate_classification_after_round(gara_id, turno)
    db.session.flush()
    assert salvate == _righe(gara_id, turno)
    return salvate


def _partite(gara_id: int, turno: int = 1) -> list[Match]:
    return (
        Match.query.filter_by(gara_id=gara_id, round_number=turno, is_bye=False)
        .order_by(Match.id)
        .all()
    )


def _chiudi(gara_id: int, turno: int = 1) -> list[Match]:
    """Il direttore scrive 5-2 su ogni partita del turno."""
    partite = _partite(gara_id, turno)
    for m in partite:
        ScoringService.set_match_result_direct(m.id, 5, 2)
    return partite


class TestChiusura:
    def test_dal_direttore(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        prima, ultima = _partite(gara.id)

        ScoringService.set_match_result_direct(prima.id, 5, 2)
        assert _righe(gara.id) == {}, "a turno aperto niente classifica"

        ScoringService.set_match_result_direct(ultima.id, 5, 1)
        righe = _in_pari(gara.id)
        assert len(righe) == 4
        assert righe[ultima.player1_id] == (1, 1, 4)

    def test_dalle_due_firme_dei_giocatori(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        prima, ultima = _partite(gara.id)
        ScoringService.set_match_result_direct(prima.id, 5, 2)

        p1, p2 = ultima.player1_id, ultima.player2_id
        for _ in range(5):
            ScoringService.add_rack_for_player(ultima.id, p1, p1)
        MatchService.confirm_match_result(ultima.id, p1)
        assert _righe(gara.id) == {}, "manca una firma"

        MatchService.confirm_match_result(ultima.id, p2)
        chiusa = db.session.get(Match, ultima.id)
        assert chiusa.status == MatchStatus.CONFIRMED_BY_BOTH.value
        assert _in_pari(gara.id)[p1] == (1, 1, 5)

    def test_dal_ritiro_di_un_giocatore(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        prima, ultima = _partite(gara.id)
        ScoringService.set_match_result_direct(prima.id, 5, 2)

        WithdrawPolicyService.handle_forfeit(gara.id, ultima.player1_id)

        assert _in_pari(gara.id)[ultima.player2_id][1] == 1

    def test_dal_tavolino_a_tre(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=5, dispari="trio")
        trio = next(m for m in _partite(gara.id) if m.is_trio).trio_match
        for m in _partite(gara.id):
            if not m.is_trio:
                ScoringService.set_match_result_direct(m.id, 5, 2)
        assert _righe(gara.id) == {}

        giri = trio.trio_config.num_rounds
        TrioScoringService.set_result_direct(trio.id, 2 * giri, giri, 0)
        assert MatchStatus.is_finished(db.session.get(Match, trio.match_id).status)
        assert len(_in_pari(gara.id)) == 5

        TrioScoringService.reset(trio.id)
        assert _righe(gara.id) == {}


class TestRisultatoCambiatoATurnoChiuso:
    def test_riscritto(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        partita = _chiudi(gara.id)[0]

        ScoringService.set_match_result_direct(partita.id, 3, 5)

        assert _in_pari(gara.id)[partita.player2_id][1:] == (1, 2)

    def test_corretto(self, db_session):
        gara, direttore, _iscritti = _gara(db_session, giocatori=4)
        partita = _chiudi(gara.id)[0]

        MatchCorrectionService.correct_result(
            partita.id, 1, 5, corrected_by_id=direttore.id
        )

        assert _in_pari(gara.id)[partita.player2_id][1:] == (1, 4)

    def test_azzerato(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        partita = _chiudi(gara.id)[0]
        assert _righe(gara.id)

        RackService.reset_match_complete(partita.id)

        assert _righe(gara.id) == {}, "il turno è di nuovo aperto"

    def test_riaperto_dal_giocatore_che_toglie_un_triangolo(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)
        prima, ultima = _partite(gara.id)
        ScoringService.set_match_result_direct(prima.id, 5, 2)
        p1, p2 = ultima.player1_id, ultima.player2_id
        for _ in range(5):
            ScoringService.add_rack_for_player(ultima.id, p1, p1)
        MatchService.confirm_match_result(ultima.id, p1)
        MatchService.confirm_match_result(ultima.id, p2)
        assert _righe(gara.id)

        ScoringService.remove_rack_for_player(ultima.id, p1, p1)

        assert _righe(gara.id) == {}


class TestProvaAlPostoDellaX:
    def test_la_convalida_porta_la_differenza_in_classifica(self, db_session):
        gara, direttore, _iscritti = _gara(db_session, giocatori=5, x=True)
        _chiudi(gara.id)
        con_x = Match.query.filter_by(
            gara_id=gara.id, round_number=1, is_bye=True
        ).one()
        assert _righe(gara.id)[con_x.player1_id][1:] == (1, 0)

        _convalida_x(gara.id, 1, direttore)
        assert _in_pari(gara.id)[con_x.player1_id][1:] == (1, 2)

        ChallengeService.reset_x_replacement(
            gara_id=gara.id,
            round_number=1,
            user_id=con_x.player1_id,
        )
        assert _in_pari(gara.id)[con_x.player1_id][1:] == (1, 0)


class TestFormulaCasuale:
    def test_la_complessiva_si_aggiorna_a_ogni_partita(self, db_session):
        """I turni nascono tutti all'avvio: la complessiva sta sull'ultimo."""
        gara, _direttore, _iscritti = _gara(
            db_session, giocatori=6, strategia="random", turni=2
        )
        assert classifica_corrente(gara.id) == []

        for giocate, m in enumerate(_partite(gara.id), start=1):
            ScoringService.set_match_result_direct(m.id, 5, 2)
            righe = classifica_corrente(gara.id)
            assert {r.round_number for r in righe} == {2}
            assert sum(r.matches_won for r in righe) == giocate


class TestSpareggioAnnullato:
    def test_le_posizioni_tornano_quelle_delle_partite(self, db_session):
        from models.competition.spareggio_service import SpareggioService

        gara, _direttore, _iscritti = _gara(db_session, giocatori=4, turni=1)
        partite = _chiudi(gara.id)
        vincitori = [m.player1_id for m in partite]
        prima = _in_pari(gara.id)

        StateService.start_ssr(gara)
        ultimo = max(vincitori, key=lambda u: prima[u][0])
        SpareggioService.save_ssr_scores(
            gara.id, {u: 9 if u == ultimo else 1 for u in vincitori}
        )
        SpareggioService.finalize_classification(gara.id)
        assert _righe(gara.id)[ultimo][0] == 1

        StateService.cancel_ssr(db.session.get(Gara, gara.id))

        assert _in_pari(gara.id) == prima


class TestTurnoSuccessivo:
    def test_parte_anche_se_le_righe_mancano(self, db_session):
        """Una gara cominciata prima di ADR-097 può arrivarci senza righe."""
        gara, _direttore, _iscritti = _gara(db_session, giocatori=6)
        _chiudi(gara.id)
        RoundClassification.query.filter_by(gara_id=gara.id, round_number=1).delete()
        db.session.commit()

        RoundService.start_next_round(gara.id, 2)

        assert len(_partite(gara.id, 2)) == 3
        assert _righe(gara.id)
        assert _righe(gara.id, 2) == {}


class TestLettura:
    def test_la_classifica_di_partenza_non_e_un_risultato(self, db_session):
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4)

        assert _righe(gara.id, 0), "il turno 0 è l'ordine di partenza"
        assert classifica_corrente(gara.id) == []

    def test_nessuna_pagina_scrive_la_classifica(self, client, db_session):
        gara, direttore, iscritti = _gara(db_session, giocatori=4)
        gara.public_token = "sala-legge"
        _chiudi(gara.id)
        db.session.commit()
        scritture: list[str] = []

        def registra(_conn, _cur, istruzione, *_altro):
            if not istruzione.lstrip().upper().startswith("SELECT") and (
                "round_classification" in istruzione
            ):
                scritture.append(istruzione)

        event.listen(db.engine, "before_cursor_execute", registra)
        try:
            for url, chi in (
                (f"/admin/gara/{gara.id}", direttore),
                (f"/admin/gara/{gara.id}", iscritti[0]),
                ("/g/sala-legge/sala", None),
            ):
                client.get("/auth/logout")
                if chi is not None:
                    _login(client, chi)
                pagina = client.get(url)
                assert pagina.status_code == 200
                assert iscritti[0].username in pagina.get_data(as_text=True)
        finally:
            event.remove(db.engine, "before_cursor_execute", registra)

        assert scritture == []

    def test_una_gara_conclusa_non_si_ricalcola(self, db_session):
        """Le sue posizioni possono portare l'esito dello spareggio."""
        gara, _direttore, _iscritti = _gara(db_session, giocatori=4, turni=1)
        _chiudi(gara.id)
        gara.status = GaraStatus.COMPLETED.value
        riga = RoundClassification.query.filter_by(
            gara_id=gara.id, round_number=1, position=1
        ).first()
        riga.position = 4
        db.session.commit()

        aggiorna_classifiche(gara.id)

        assert db.session.get(RoundClassification, riga.id).position == 4
