"""L'handicap in triangoli per ELO (ADR-131), dalla storia al tabellone.

Il più debole parte col vantaggio che porta la partita più vicino al 50%. La
forza si calcola dalle stesse partite dell'ELO, partendo dalla categoria; l'ELO
di tutti resta quello di prima (SPECIFICHE.md, sezione «Match»).
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

from models import Match, User
from models.competition.round_service import RoundService
from models.exceptions import ConflictError, ValidationError
from models.match.handicap_triangoli import vantaggi_per_forza
from models.match.scoring_service import ScoringService
from models.match.vantaggio_service import VantaggioService
from models.rating import rack_engine
from models.rating.calculation_service import RatingCalculationService
from models.rating.forza_service import forze_per_la_gara, partenze
from models.rating.models import MatchRatingHistory, PlayerRating, RatingSystem
from models.status_enum import HandicapType, MatchStatus
from models.storia.etichette import valore
from models.storia.models import SettingsChange

from . import test_handicap_a_triangoli as per_categoria
from .test_handicap_a_triangoli import (
    _avviata,
    _categoria,
    _gara,
    _partita,
)

pytestmark = pytest.mark.integration

PER_ELO = HandicapType.TRIANGOLI_ELO.value
SENZA_HANDICAP = {"has_handicap": False}


def _chiudi(db_session, partita, del_primo) -> None:
    """Chiude la partita: `del_primo` sono i triangoli vinti dal primo."""
    parte1, parte2 = partita.start_scores
    racks = partita.distance_config.racks
    ScoringService.set_match_result_direct(
        partita.id, parte1 + del_primo, parte2 + racks - del_primo, True
    )
    db_session.commit()


def _con(db_session, giocatori, categorie, **campi):
    """Una gara per ELO con questi iscritti, ancora da avviare."""
    gara = _gara(db_session, "", handicap_type=PER_ELO, **campi)
    from models.categoria.service import CategoriaService
    from models.competition.inscription_service import InscriptionService

    for giocatore, categoria in zip(giocatori, categorie):
        InscriptionService.inscribe_user(giocatore, gara.id)
        _categoria(gara, giocatore, categoria)
    for categoria in CategoriaService.list_for_gara(gara):
        categoria.livello = "ABCD".index(categoria.name) + 1
    db_session.commit()
    return gara


class TestIlVantaggio:
    def test_senza_storia_decide_la_categoria(self, db_session):
        """Fra A e C due livelli: 200 punti, e su 5 triangoli fanno +3."""
        partita = _partita(db_session, "AC", handicap_type=PER_ELO)
        assert sum(partita.start_scores) == 3
        assert partita.score_limit == 8

    def test_i_punti_per_livello_sono_della_gara(self, db_session):
        partita = _partita(
            db_session, "AC", handicap_type=PER_ELO, handicap_points_per_level=0
        )
        assert partita.start_scores == (0, 0)

    def test_e_dalla_parte_del_piu_debole(self):
        assert vantaggi_per_forza(100, 5) == (0, 2)
        assert vantaggi_per_forza(-100, 5) == (2, 0)

    def test_senza_categoria_il_turno_non_parte(self, db_session):
        gara = _gara(db_session, "AB-", handicap_type=PER_ELO)
        with pytest.raises(ConflictError, match="Senza categoria"):
            RoundService.start_first_round(gara.id)

    def test_fra_pari_categoria_conta_la_storia(self, db_session):
        """Chi ha vinto molto dà un vantaggio anche a un pari categoria."""
        forte = debole = None
        for _ in range(8):
            if forte is None:
                partita = _partita(db_session, "BB", **SENZA_HANDICAP)
                forte, debole = partita.player1_id, partita.player2_id
                _chiudi(db_session, partita, 5)
                continue
            gara = _con(
                db_session,
                (forte, debole),
                "BB",
                matchmaking_strategy="random",
                rounds_count=1,
                **SENZA_HANDICAP,
            )
            RoundService.start_first_round(gara.id)
            partita = Match.query.filter_by(gara_id=gara.id).one()
            _chiudi(db_session, partita, 5 if partita.player1_id == forte else 0)
        gara = _con(
            db_session,
            (forte, debole),
            "BB",
            matchmaking_strategy="random",
            rounds_count=1,
        )
        RoundService.start_first_round(gara.id)
        partita = Match.query.filter_by(gara_id=gara.id).one()

        vantaggio = dict(
            zip((partita.player1_id, partita.player2_id), partita.start_scores)
        )
        assert vantaggio[forte] == 0
        assert vantaggio[debole] > 0


class TestLaForza:
    def test_ogni_categoria_parte_dal_suo_livello(self, db_session):
        gara = _gara(db_session, "ABD", handicap_type=PER_ELO)
        valori = sorted(partenze(gara).values())
        assert valori == [1200, 1400, 1500]

    def test_chi_non_e_iscritto_parte_dall_ultima_categoria(self, db_session):
        altra = _partita(db_session, "AC", **SENZA_HANDICAP)
        gara = _gara(db_session, "BC", handicap_type=PER_ELO)
        di_prima = {
            partenze(gara).get(uid) for uid in (altra.player1_id, altra.player2_id)
        }
        # La A nell'elenco di questa gara non c'è: di lui non si sa niente.
        assert di_prima == {1200, None}

    def test_vale_l_ultima_categoria_anche_se_qui_non_c_e(self, db_session):
        """Era A, poi B: dove la B non esiste non torna a essere un A."""
        prima = _partita(db_session, "AA", **SENZA_HANDICAP)
        chi = prima.player1_id
        altro = prima.player2_id
        _con(db_session, (chi, altro), "BA", **SENZA_HANDICAP)
        valori = partenze(_gara(db_session, "AC", handicap_type=PER_ELO))
        assert chi not in valori
        assert altro in valori

    def test_fra_pari_categoria_insegna_anche_l_handicap_al_tavolo(self, db_session):
        """Nessuno concede niente: è la stessa partita che muove l'ELO."""
        partita = _partita(db_session, "BB", handicap_type=HandicapType.AL_TAVOLO.value)
        prima = forze_per_la_gara(partita.gara).di(partita.player1_id)
        _chiudi(db_session, partita, 4)
        assert forze_per_la_gara(partita.gara).di(partita.player1_id) > prima
        assert MatchRatingHistory.query.filter_by(match_id=partita.id).count() > 0

    @pytest.mark.parametrize(
        "tipo, insegna",
        [
            (HandicapType.TRIANGOLI.value, True),
            (PER_ELO, True),
            (HandicapType.AL_TAVOLO.value, False),
        ],
    )
    def test_fra_categorie_insegnano_solo_i_triangoli_veri(
        self, db_session, tipo, insegna
    ):
        partita = _partita(db_session, "AC", handicap_type=tipo)
        gara = partita.gara
        uno, due = partita.player1_id, partita.player2_id
        prima = forze_per_la_gara(gara).differenza(uno, due)
        _chiudi(db_session, partita, 3)

        dopo = forze_per_la_gara(gara).differenza(uno, due)
        attesa = rack_engine.variazione(prima, 0, 3, 2)
        assert dopo - prima == pytest.approx(2 * attesa if insegna else 0)
        # L'ELO invece non si muove: sono categorie diverse (ADR-049).
        assert MatchRatingHistory.query.filter_by(match_id=partita.id).count() == 0

    @pytest.mark.parametrize(
        "nata, poi, insegna",
        [
            (HandicapType.AL_TAVOLO.value, PER_ELO, False),
            (HandicapType.TRIANGOLI.value, HandicapType.AL_TAVOLO.value, True),
        ],
    )
    def test_conta_il_tipo_con_cui_la_partita_e_nata(
        self, db_session, nata, poi, insegna
    ):
        """Cambiare l'handicap della gara non cambia le partite già giocate."""
        partita = _partita(db_session, "AC", handicap_type=nata)
        gara, uno = partita.gara, partita.player1_id
        prima = forze_per_la_gara(gara).di(uno)
        _chiudi(db_session, partita, 3)
        gara.handicap_type = poi
        db_session.commit()
        assert (forze_per_la_gara(gara).di(uno) != prima) is insegna

    def test_di_una_partita_senza_tipo_decide_il_vantaggio(self):
        assert Match(has_handicap=True, player2_handicap=2).handicap_in_triangoli
        assert not Match(has_handicap=True).handicap_in_triangoli

    def test_una_partita_a_tavolino_non_insegna(self, db_session):
        partita = _partita(db_session, "AC", handicap_type=PER_ELO)
        prima = forze_per_la_gara(partita.gara).di(partita.player1_id)
        ScoringService.forfeit_match(partita.id, partita.player2_id)
        db_session.commit()
        assert forze_per_la_gara(partita.gara).di(partita.player1_id) == prima

    def test_calcolarla_non_scrive_niente(self, db_session):
        partita = _partita(db_session, "BB", **SENZA_HANDICAP)
        _chiudi(db_session, partita, 4)
        elo = {(r.user_id, r.rating_value) for r in PlayerRating.query}
        forze_per_la_gara(_gara(db_session, "AB", handicap_type=PER_ELO))
        assert not db_session.dirty and not db_session.new
        assert {(r.user_id, r.rating_value) for r in PlayerRating.query} == elo


class TestLEloContaITriangoliVinti:
    def test_il_vantaggio_fra_pari_categoria_non_e_vinto(self, db_session):
        partita = _partita(db_session, "BB", handicap_type=PER_ELO)
        direttore = db_session.get(User, partita.gara.director_id)
        VantaggioService.correggi(partita.id, partita.player2_id, 2, direttore)
        _chiudi(db_session, partita, 3)
        assert (partita.player1_score, partita.player2_score) == (3, 4)

        def delta():
            return (
                MatchRatingHistory.query.filter_by(
                    match_id=partita.id,
                    user_id=partita.player1_id,
                    rating_system=RatingSystem.ELO,
                )
                .one()
                .delta
            )

        atteso = rack_engine.variazione(1200, 1200, 3, 2)
        assert delta() == pytest.approx(atteso)
        RatingCalculationService.recalculate_all_pools()
        assert delta() == pytest.approx(atteso)

    def test_interrotta_a_tempo_il_vantaggio_si_toglie(self, db_session):
        partita = _partita(db_session, "AC")
        parte1, parte2 = partita.start_scores
        partita.player1_score, partita.player2_score = parte1 + 1, parte2 + 2
        partita.status = MatchStatus.CLOSED_UNILATERALLY.value
        partita.closed_on_time = True
        assert partita.racks_won == (1, 2)


class TestLaCorrezioneDelDirettore:
    @pytest.fixture
    def partita(self, db_session) -> Match:
        return _partita(db_session, "AC", handicap_type=PER_ELO)

    def test_cambia_il_punteggio_e_lascia_la_traccia(self, db_session, partita):
        direttore = db_session.get(User, partita.gara.director_id)
        VantaggioService.correggi(partita.id, partita.player1_id, 1, direttore)

        assert partita.start_scores == (1, 0)
        assert (partita.player1_score, partita.player2_score) == (1, 0)
        assert partita.score_limit == 6
        voce = (
            SettingsChange.query.filter_by(gara_id=partita.gara_id)
            .order_by(SettingsChange.id.desc())
            .first()
        )
        assert voce.author_id == direttore.id
        (riga,) = voce.fields
        uno, due = partita.player1.username, partita.player2.username
        assert valore(riga.field, riga.new_value) == f"{uno} 1 · {due} 0"

    def test_si_puo_dare_tutta_la_distanza(self, db_session, partita):
        """Chi perde tutti i triangoli allora pareggia, non vince."""
        VantaggioService.correggi(partita.id, partita.player1_id, 5, None)
        assert partita.start_scores == (5, 0)
        assert partita.score_limit == 10

    def test_zero_toglie_il_vantaggio(self, db_session, partita):
        VantaggioService.correggi(partita.id, None, 0, None)
        assert partita.start_scores == (0, 0)
        assert partita.score_limit == 5

    def test_dopo_il_primo_triangolo_no(self, db_session, partita):
        parte1, parte2 = partita.start_scores
        ScoringService.set_match_result_direct(
            partita.id, parte1 + 1, parte2, parziale=True
        )
        with pytest.raises(ConflictError, match="primo triangolo"):
            VantaggioService.correggi(partita.id, partita.player1_id, 1, None)

    @pytest.mark.parametrize("triangoli", [-1, 6])
    def test_un_numero_impossibile_si_rifiuta(self, partita, triangoli):
        with pytest.raises(ValidationError):
            VantaggioService.correggi(partita.id, partita.player1_id, triangoli, None)

    def test_un_estraneo_si_rifiuta(self, partita):
        with pytest.raises(ValidationError, match="chi dei due"):
            VantaggioService.correggi(partita.id, partita.gara.director_id, 1, None)

    def test_con_l_handicap_al_tavolo_non_c_e(self, db_session):
        partita = _partita(db_session, "AC", handicap_type=HandicapType.AL_TAVOLO.value)
        with pytest.raises(ConflictError):
            VantaggioService.correggi(partita.id, partita.player1_id, 1, None)

    def test_dalla_card(self, client, db_session, partita):
        url = f"/admin/match/{partita.id}/vantaggio"
        dati = {"player_id": partita.player1_id, "triangoli": "2"}
        assert client.post(url, data=dati).status_code in (302, 401, 403)

        per_categoria.TestLeSchermate._entra(client, db_session, partita.gara)
        pagina = client.get(f"/admin/gara/{partita.gara_id}").get_data(as_text=True)
        assert f'data-vantaggio-url="{url}"' in pagina
        assert client.post(url, data={"player_id": "1"}).status_code == 400
        assert client.post(url, data=dati).json == {"success": True}
        db_session.expire_all()
        assert db_session.get(Match, partita.id).start_scores == (2, 0)


def test_le_forze_si_calcolano_una_volta_per_turno(db_session, monkeypatch):
    from models.rating import forza_service

    volte = []
    vera = forza_service.forze_per_la_gara
    monkeypatch.setattr(
        forza_service,
        "forze_per_la_gara",
        lambda gara: volte.append(gara.id) or vera(gara),
    )
    gara = _avviata(db_session, "AABBCC", handicap_type=PER_ELO)
    assert Match.query.filter_by(gara_id=gara.id).count() == 3
    assert volte == [gara.id]


def test_la_migration_aggiunge_la_colonna_ed_e_ripetibile(tmp_path):
    percorso = Path(__file__).parents[3] / "migrations" / "20270101_handicap_per_elo.py"
    spec = importlib.util.spec_from_file_location("m", percorso)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    db = str(tmp_path / "app.db")
    modulo.upgrade_sqlite(db)  # senza la tabella è un no-op
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE gara (id INTEGER PRIMARY KEY)")
        conn.execute("CREATE TABLE match (id INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO match DEFAULT VALUES")
        conn.execute("INSERT INTO gara DEFAULT VALUES")
    modulo.upgrade_sqlite(db)
    modulo.upgrade_sqlite(db)
    with sqlite3.connect(db) as conn:
        righe = conn.execute("SELECT handicap_points_per_level FROM gara").fetchall()
        assert conn.execute("SELECT handicap_type FROM match").fetchall() == [(None,)]
    assert righe == [(None,)]
