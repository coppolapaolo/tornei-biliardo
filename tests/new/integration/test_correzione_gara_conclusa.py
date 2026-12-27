"""Correggere un risultato a gara conclusa (SPECIFICHE.md, «Correggere un
risultato»; ADR-104).

La gara di questi test, sei giocatori, «esattamente 5», due turni:

    turno 1   A–B 5-0   C–D 3-2 (sbagliato: era 2-3)   E–F 3-2
    turno 2   A–E 3-2   C–F 2-3                        B–D 3-2

Prima: A 1º; C, E, F 2º pari merito (una vinta, differenza 0); B 5º; D 6º.
Dopo:  A 1º; D, E, F 2º pari merito; B 5º; C 6º.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from models.base import db, utc_now
from models.matchmaking.configuration import MatchmakingStrategy
from models.status_enum import GaraStatus, MatchStatus
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import _login

pytestmark = pytest.mark.integration

RISULTATI = [
    # (turno, giocatore1, giocatore2, triangoli1, triangoli2)
    (1, "A", "B", 5, 0),
    (1, "C", "D", 3, 2),
    (1, "E", "F", 3, 2),
    (2, "A", "E", 3, 2),
    (2, "C", "F", 2, 3),
    (2, "B", "D", 3, 2),
]


def _gara_conclusa(db_session, giocatori, campionato=None):
    from models.classification.gara_classification import (
        StrategyBasedClassificationService,
    )
    from models.classification.seeding_service import SeedingService
    from models.competition.models import Gara, Inscription
    from models.competition.state_service import StateService
    from models.match.models import Match, Rack
    from models.rating.calculation_service import RatingCalculationService

    nomi = dict(zip("ABCDEF", giocatori[:6]))
    gara = Gara(
        number=1,
        name="Gara da correggere",
        date=utc_now().date(),
        time=utc_now().time(),
        discipline="8_ball",
        distance=5,
        is_race_to=False,
        status=GaraStatus.PLAYING.value,
        current_round=2,
        rounds_count=2,
        matchmaking_strategy="amalfi",
        campionato_id=campionato.id if campionato else None,
    )
    db_session.add(gara)
    db_session.flush()
    for g in nomi.values():
        db_session.add(Inscription(gara_id=gara.id, user_id=g.id))
    SeedingService.ensure_seeding(gara.id, [g.id for g in nomi.values()])

    partite = {}
    quando = utc_now() - timedelta(days=1)
    for i, (turno, a, b, ta, tb) in enumerate(RISULTATI):
        p1, p2 = nomi[a], nomi[b]
        match = Match(
            gara_id=gara.id,
            round_number=turno,
            player1_id=p1.id,
            player2_id=p2.id,
            player1_score=ta,
            player2_score=tb,
            winner_id=p1.id if ta > tb else p2.id,
            match_distance=5,
            status=MatchStatus.CONFIRMED_BY_BOTH.value,
            ended_at=quando + timedelta(minutes=i),
        )
        db_session.add(match)
        db_session.flush()
        numero = 1
        for vincitore, quanti in ((p1, ta), (p2, tb)):
            for _ in range(quanti):
                db_session.add(
                    Rack(
                        match_id=match.id,
                        rack_number=numero,
                        winner_id=vincitore.id,
                        validated_by_admin=True,
                    )
                )
                numero += 1
        partite[(a, b)] = match
    db_session.commit()

    servizio = StrategyBasedClassificationService()
    servizio.calculate_round_classification(gara.id, 1)
    servizio.calculate_round_classification(gara.id, 2)
    servizio.calculate_gara_classification(gara.id)
    StateService.complete(gara)
    RatingCalculationService.recalculate_all_pools()
    db_session.commit()
    return gara, nomi, partite


@pytest.fixture
def gara(db_session, isolated_players):
    return _gara_conclusa(db_session, isolated_players)


@pytest.fixture
def autore(isolated_players):
    return isolated_players[11]


def _posizioni(gara_id):
    from models.classification.models import GaraClassification

    return {
        r.user_id: r.position
        for r in GaraClassification.query.filter_by(gara_id=gara_id).all()
    }


@pytest.fixture
def gara_di_campionato(db_session, isolated_players):
    from models.campionato.models import Campionato

    campionato = Campionato(name="Campionato da correggere", planned_gare_count=4)
    db_session.add(campionato)
    db_session.commit()
    return _gara_conclusa(db_session, isolated_players, campionato)


def _correggi(partita, p1, p2, autore, nota=None):
    from models.match.correction_service import MatchCorrectionService

    MatchCorrectionService.correct_result(partita.id, p1, p2, autore.id, note=nota)
    db.session.expire_all()


def _anteprima(partita, p1, p2, autore):
    from models.match.correzione_gara_conclusa import anteprima

    esito = anteprima(partita.id, p1, p2, autore.id)
    db.session.expire_all()
    return esito


def _premi(gara_id, tipo):
    from models.match.correzione_gara_conclusa import _premi_della_gara

    return {riga.user_id for riga in _premi_della_gara(gara_id, tipo)}


def _podi(gara_id):
    from models.gamification.models import XPTransactionType

    return _premi(gara_id, XPTransactionType.TOURNAMENT_PODIUM)


def _vittorie(gara_id):
    from models.gamification.models import XPTransactionType

    return _premi(gara_id, XPTransactionType.TOURNAMENT_WIN)


def _elo():
    """I rating e i triangoli di tutti, in ogni pool."""
    from models.rating.models import PlayerRating

    return {
        (r.user_id, r.rating_system.value): (round(r.rating_value, 6), r.robustness)
        for r in PlayerRating.query.all()
    }


def _registro(gara_id):
    from models.storia.registro import registro_della_gara

    return registro_della_gara(gara_id)


class TestLaSituazioneDiPartenza:
    def test_la_gara_e_quella_descritta(self, gara):
        g, nomi, _partite = gara
        posizioni = _posizioni(g.id)

        assert [posizioni[nomi[n].id] for n in "ABCDEF"] == [1, 5, 2, 6, 2, 2]
        assert _vittorie(g.id) == {nomi["A"].id}
        assert _podi(g.id) <= {nomi["C"].id, nomi["E"].id, nomi["F"].id}


class TestLaCorrezione:
    def test_classifica_partita_e_traccia(self, db_session, gara, autore):
        g, nomi, partite = gara

        _correggi(partite[("C", "D")], 2, 3, autore, "invertito")

        partita = partite[("C", "D")]
        assert partita.winner_id == nomi["D"].id
        assert [r.winner_id for r in partita.racks].count(nomi["D"].id) == 3
        posizioni = _posizioni(g.id)
        assert [posizioni[nomi[n].id] for n in "ABCDEF"] == [1, 5, 6, 2, 2, 2]
        (voce,) = _registro(g.id)
        assert voce.partita is not None and voce.partita.a_gara_conclusa
        assert voce.partita.note == "invertito"
        assert g.status == GaraStatus.COMPLETED.value

    def test_il_podio_passa_da_chi_esce_a_chi_entra(self, gara, autore):
        g, nomi, partite = gara
        avevano = _podi(g.id)

        _correggi(partite[("C", "D")], 2, 3, autore)

        assert _podi(g.id) == (avevano - {nomi["C"].id}) | {nomi["D"].id}
        assert _vittorie(g.id) == {nomi["A"].id}

    @pytest.mark.parametrize(
        "chiave,punti", [(("C", "D"), (2, 3)), (("A", "B"), (4, 1))]
    )
    def test_l_elo_e_quello_del_ricalcolo_da_zero(
        self, db_session, gara, autore, chiave, punti
    ):
        """Si rigioca solo da quella partita in poi, e il risultato è lo stesso."""
        from models.rating.calculation_service import RatingCalculationService

        _g, _nomi, partite = gara
        di_prima = _elo()

        _correggi(partite[chiave], *punti, autore)
        corretto = _elo()
        RatingCalculationService.recalculate_all_pools()
        db_session.flush()

        assert corretto != di_prima
        assert corretto == _elo()

    def test_correggere_e_tornare_indietro_rimette_tutto(self, gara, autore):
        g, _nomi, partite = gara
        posizioni, elo = _posizioni(g.id), _elo()

        _correggi(partite[("C", "D")], 2, 3, autore)
        _correggi(partite[("C", "D")], 3, 2, autore)

        assert _posizioni(g.id) == posizioni
        assert _elo() == elo
        assert len(_registro(g.id)) == 2

    def test_chi_cambia_posto_sul_podio_riceve_un_avviso(self, gara, autore):
        from models.notification.models import Notification

        g, nomi, partite = gara
        _correggi(partite[("C", "D")], 2, 3, autore, "foglio letto male")

        avvisi = {
            n.user_id: n.message
            for n in Notification.query.filter_by(
                action_url=f"/gara/{g.id}/registro"
            ).all()
        }
        assert set(avvisi) == {nomi["C"].id, nomi["D"].id}
        assert "foglio letto male" in avvisi[nomi["D"].id]
        assert "2°" in avvisi[nomi["D"].id] and "6°" in avvisi[nomi["D"].id]


class TestCambiaChiHaVinto:
    """A perde 0-5 con B: vince la gara B, con due vittorie."""

    def test_senza_motivo_non_si_scrive_niente(self, gara, autore):
        from models.match.correzione_gara_conclusa import MotivoMancante

        g, _nomi, partite = gara
        posizioni, elo = _posizioni(g.id), _elo()

        with pytest.raises(MotivoMancante):
            _correggi(partite[("A", "B")], 0, 5, autore, "  ")

        assert _posizioni(g.id) == posizioni
        assert _elo() == elo
        assert partite[("A", "B")].player1_score == 5
        assert _registro(g.id) == []

    def test_col_motivo_la_vittoria_passa(self, gara, autore):
        g, nomi, partite = gara

        _correggi(partite[("A", "B")], 0, 5, autore, "invertito")

        assert _posizioni(g.id)[nomi["B"].id] == 1
        assert _vittorie(g.id) == {nomi["B"].id}
        assert nomi["B"].id not in _podi(g.id)


class TestLAnteprima:
    def test_dice_quello_che_succede_e_non_scrive_niente(self, gara, autore):
        from models.match.correzione_gara_conclusa import Fotografia
        from models.notification.models import Notification

        g, nomi, partite = gara
        elo, podi, avvisi = _elo(), _podi(g.id), Notification.query.count()
        foto = Fotografia.di(g)

        esito = _anteprima(partite[("A", "B")], 0, 5, autore)

        assert esito.cambia_vincitore
        assert esito.vincitori == (nomi["A"].username, nomi["B"].username)
        assert Fotografia.di(g) == foto
        assert (_elo(), _podi(g.id)) == (elo, podi)
        assert Notification.query.count() == avvisi
        assert _registro(g.id) == []
        assert partite[("A", "B")].player1_score == 5

        _correggi(partite[("A", "B")], 0, 5, autore, "invertito")
        assert Fotografia.di(g) == esito.dopo

    def test_nessun_grido_nel_log(self, gara, autore, caplog):
        _g, _nomi, partite = gara
        with caplog.at_level("ERROR"):
            _anteprima(partite[("C", "D")], 2, 3, autore)
        assert [r.message for r in caplog.records] == []


class TestLaPagina:
    @pytest.fixture
    def direttore(self, db_session, gara, isolated_players):
        chi = isolated_players[11]
        chi.role = "director"
        chi.set_password("test1234")
        gara[0].director_id = chi.id
        db_session.commit()
        return chi

    def test_prima_l_anteprima_poi_la_conferma(self, client, gara, direttore):
        g, nomi, partite = gara
        _login(client, direttore)
        url = f"/admin/match/{partite[('A', 'B')].id}/correct"
        dati = {"player1_score": 0, "player2_score": 5, "next": f"/gara/{g.id}"}

        pagina = client.post(url, data=dati)

        testo = pagina.get_data(as_text=True)
        assert pagina.status_code == 200
        assert 'id="cambiaVincitore"' in testo
        assert 'name="player2_score" value="5"' in testo
        assert _registro(g.id) == []

        # Senza motivo si resta sull'anteprima.
        senza = client.post(url, data={**dati, "conferma": "1", "note": ""})
        assert senza.status_code == 200
        assert _registro(g.id) == []

        fatta = client.post(url, data={**dati, "conferma": "1", "note": "invertito"})
        assert fatta.status_code == 302
        db.session.expire_all()
        assert _posizioni(g.id)[nomi["B"].id] == 1

    def test_la_gara_conclusa_offre_la_matita(self, client, gara, direttore):
        g, _nomi, _partite = gara
        _login(client, direttore)
        testo = client.get(f"/admin/gara/{g.id}", follow_redirects=True).get_data(
            as_text=True
        )
        assert 'onclick="apriCorrezione(this)"' in testo
        assert "Vedi che cosa cambia" in testo

    def test_un_giocatore_no(self, client, gara, isolated_players):
        g, _nomi, partite = gara
        isolated_players[0].set_password("test1234")
        db.session.commit()
        _login(client, isolated_players[0])
        risposta = client.post(
            f"/admin/match/{partite[('A', 'B')].id}/correct",
            data={"player1_score": 0, "player2_score": 5, "conferma": "1"},
        )
        assert risposta.status_code == 403


class TestLoSpareggio:
    """C, E, F secondi a pari merito; lo spareggio mette in fila il podio."""

    def _tira(self, gara, autore, **punti):
        from models.match.correzione_gara_conclusa import registra_spareggio

        g, nomi, _partite = gara
        registra_spareggio(g.id, 2, {nomi[n].id: p for n, p in punti.items()}, autore)
        db.session.expire_all()

    def test_dopo_la_chiusura_scioglie_il_pari_e_lascia_traccia(self, gara, autore):
        g, nomi, _partite = gara
        elo = _elo()

        self._tira(gara, autore, C=5, E=3, F=1)

        posizioni = _posizioni(g.id)
        assert [posizioni[nomi[n].id] for n in "CEF"] == [2, 3, 4]
        assert nomi["F"].id not in _podi(g.id)
        assert _elo() == elo
        (voce,) = _registro(g.id)
        assert voce.atto is not None and voce.atto.action == "spareggio_dopo"
        # Non si era ancora tirato: non c'è un punteggio di prima da mostrare.
        assert not voce.atto.fields[0].old_value

    def test_chi_cambia_posto_sul_podio_lo_viene_a_sapere(self, gara, autore):
        from models.notification.models import Notification

        g, nomi, _partite = gara
        self._tira(gara, autore, C=5, E=3, F=1)

        avvisati = {
            n.user_id: n.message
            for n in Notification.query.all()
            if "spareggio" in n.message and g.name in n.message
        }
        # C era 2º e lo resta: niente da dirgli.
        assert set(avvisati) == {nomi["E"].id, nomi["F"].id}
        assert "ora sei 4°, eri 2°" in avvisati[nomi["F"].id]

    def test_punteggi_pari_si_rifiutano(self, gara, autore):
        from models.exceptions import ValidationError

        with pytest.raises(ValidationError):
            self._tira(gara, autore, C=3, E=3, F=1)

    def test_vale_ancora_fra_chi_resta_pari(self, gara, autore):
        """C batte F 3-2 invece di perdere: sale da solo, E resta dov'era."""
        g, nomi, partite = gara
        self._tira(gara, autore, C=1, E=3, F=5)

        _correggi(partite[("A", "B")], 4, 1, autore)

        posizioni = _posizioni(g.id)
        assert [posizioni[nomi[n].id] for n in "FEC"] == [2, 3, 4]

    def test_se_arriva_chi_non_ha_tirato_non_decide_piu(self, gara, autore):
        """D entra nel pari merito di E e F, che avevano tirato con C."""
        g, nomi, partite = gara
        self._tira(gara, autore, C=5, E=3, F=1)

        esito = _anteprima(partite[("C", "D")], 2, 3, autore)
        assert any("spareggio" in a for a in esito.avvisi)
        _correggi(partite[("C", "D")], 2, 3, autore)

        posizioni = _posizioni(g.id)
        assert [posizioni[nomi[n].id] for n in "DEF"] == [2, 2, 2]
        azioni = [v.atto.action for v in _registro(g.id) if v.atto]
        assert "annulla_spareggio" in azioni


class TestDentroUnCampionato:
    def test_la_classifica_generale_segue_e_la_pagina_lo_dice(
        self, client, gara_di_campionato, autore
    ):
        from models.classification.models import Classification

        g, nomi, partite = gara_di_campionato
        _correggi(partite[("C", "D")], 2, 3, autore, "foglio")

        vinte = {
            r.user_id: r.total_matches_won
            for r in Classification.query.filter_by(campionato_id=g.campionato_id)
        }
        assert (vinte[nomi["C"].id], vinte[nomi["D"].id]) == (0, 1)
        from models.storia.ricalcolo import ricalcoli_del_campionato

        (traccia,) = ricalcoli_del_campionato(g.campionato).risultati
        assert traccia.note == "foglio"


class TestIlPerimetro:
    """Cosa resta fermo a gara conclusa."""

    def _gara(self, strategia, turni=2):
        from models.competition.correzione_turni import perimetro_correzione
        from models.competition.models import Gara
        from models.match.models import Match

        gara = Gara(
            number=1,
            name="Tabellone",
            date=utc_now().date(),
            time=utc_now().time(),
            discipline="8_ball",
            distance=5,
            status=GaraStatus.COMPLETED.value,
            rounds_count=turni,
            current_round=turni,
            matchmaking_strategy=strategia,
        )
        db.session.add(gara)
        db.session.flush()
        for turno in range(1, turni + 1):
            db.session.add(Match(gara_id=gara.id, round_number=turno))
        db.session.flush()
        return lambda turno: perimetro_correzione(gara, turno)

    def test_nel_tabellone_solo_la_finale_cambia_vincitore(self, db_session):
        perimetro = self._gara(MatchmakingStrategy.DIRECT_ELIMINATION.value)

        assert perimetro(1).consentita and perimetro(1).vincitore_fissato
        assert perimetro(2).consentita and not perimetro(2).vincitore_fissato

    def test_in_amalfi_ogni_turno_e_libero(self, db_session):
        perimetro = self._gara("amalfi")

        assert perimetro(1).gara_conclusa and not perimetro(1).vincitore_fissato

    def test_giocata_la_fase_finale_i_gironi_sono_fermi(self, db_session, monkeypatch):
        from models.competition import fase_finale_service

        monkeypatch.setattr(
            fase_finale_service, "e_della_fase_finale", lambda gara, turno: turno > 1
        )
        perimetro = self._gara(MatchmakingStrategy.ROUND_ROBIN.value)

        assert not perimetro(1).consentita
        assert "gironi" in perimetro(1).motivo
        assert perimetro(2).consentita
