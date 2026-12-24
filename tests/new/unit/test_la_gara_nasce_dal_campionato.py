"""Con quali valori nasce una gara di campionato (ADR-075, ADR-094).

Il campionato propone: ciò che chi crea la gara non ha scelto arriva da lì, e
si scrive sulla gara. Le attese sono per esteso, non ricavate dal registro.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from models.base import db
from models.campionato.models import Campionato
from models.competition.services import GaraService
from models.matchmaking.configuration import MatchmakingStrategy
from models.playoff.models import PlayoffConfiguration, PlayoffType

GIRONE = MatchmakingStrategy.ROUND_ROBIN.value
AMALFI = MatchmakingStrategy.AMALFI.value

#: I valori del campionato, tutti diversi da quelli di partenza dell'app.
DEL_CAMPIONATO = {
    "default_first_round_policy": "classification",
    "default_start_rule": "first_player",
    "default_break_rule": "winner_breaks",
    "has_handicap": True,
    "default_time_limit_minutes": 45,
    "default_points_win": 5,
    "default_points_draw": 3,
    "default_points_loss": 1,
    "default_catena_turno": '["differenza"]',
    "default_catena_gara": '["differenza"]',
    "default_max_groups": 2,
    "default_group_seeding": "elo",
    "default_final_phase_mode": "tabellone",
    "default_qualifiers_per_group": 3,
    "default_third_place_match": True,
    "default_final_phase_time_limit_minutes": 50,
    "default_final_phase_distance": 6,
    "default_final_time_limit_minutes": 0,
    "default_final_distance": 9,
}

ALLA_GARA = {
    "start_rule": "first_player",
    "break_rule": "winner_breaks",
    "has_handicap": True,
    "time_limit_minutes": 45,
    "points_win": 5,
    "points_draw": 3,
    "points_loss": 1,
    "max_groups": 2,
    "group_seeding": "elo",
    "final_phase_mode": "tabellone",
    "qualifiers_per_group": 3,
    "third_place_match": True,
    "final_phase_time_limit_minutes": 50,
    "final_phase_distance": 6,
    "final_time_limit_minutes": 0,
    "final_distance": 9,
}


def _campionato(**valori) -> Campionato:
    """A piazzamenti: è il solo che ammette gironi e fase finale."""
    campionato = Campionato(
        name=f"Lunedì {uuid.uuid4().hex[:6]}",
        campionato_type=GIRONE,
        default_classification_system="POSITION",
        is_active=True,
        **{**DEL_CAMPIONATO, **valori},
    )
    db.session.add(campionato)
    db.session.commit()
    return campionato


def _gara(campionato, strategia=GIRONE, **scelte):
    return GaraService.create_gara(
        campionato_id=campionato.id,
        number=1,
        name="Gara 1",
        date=date.today() + timedelta(days=7),
        discipline="8_ball",
        distance=3,
        is_race_to=True,
        matchmaking_strategy=strategia,
        classification_system="WINS",
        odd_number_policy="bye",
        rounds_count=3,
        **scelte,
    )


def _valori(gara, campi) -> dict:
    return {campo: getattr(gara, campo) for campo in campi}


@pytest.mark.unit
class TestSenzaScelte:
    def test_la_gara_prende_i_valori_del_campionato(self, db_session):
        assert _valori(_gara(_campionato()), ALLA_GARA) == ALLA_GARA

    def test_un_none_non_e_una_scelta(self, db_session):
        nulli = {
            campo: None
            for campo in ALLA_GARA
            if campo not in TestNullCheVuolDireQualcosa.CAMPI
        }
        gara = _gara(_campionato(), **nulli)
        assert _valori(gara, nulli) == {c: ALLA_GARA[c] for c in nulli}

    def test_le_catene_arrivano_ammesse_al_livello(self, db_session):
        from models.classification.catene import catena_proposta
        from models.classification.ordinamento import Livello, testo_della_catena

        campionato = _campionato()
        gara = _gara(campionato)
        assert gara.catena_turno == testo_della_catena(
            catena_proposta(campionato, Livello.TURNO)
        )
        assert gara.catena_gara == testo_della_catena(
            catena_proposta(campionato, Livello.GARA)
        )

    def test_quota_e_turni_li_decide_chi_crea_la_gara(self, db_session):
        """Li propone il modulo: il servizio non li prende dal campionato."""
        gara = _gara(_campionato(default_entry_fee=12.5, default_rounds_count=7))
        assert gara.rounds_count == 3
        assert gara.entry_fee != 12.5


@pytest.mark.unit
def test_la_scelta_di_chi_crea_la_gara_vince(db_session):
    scelte = {
        "start_rule": "lag",
        "break_rule": "alternate",
        "has_handicap": False,
        "time_limit_minutes": 0,
        "points_win": 3,
        "points_draw": 2,
        "points_loss": 0,
        "max_groups": 3,
        "group_seeding": "sorteggio",
        "final_phase_mode": "nessuna",
        "qualifiers_per_group": 1,
        "third_place_match": False,
        "final_phase_time_limit_minutes": 0,
        "final_phase_distance": 4,
        "final_time_limit_minutes": 30,
        "final_distance": 5,
    }
    assert _valori(_gara(_campionato(), **scelte), scelte) == scelte


@pytest.mark.unit
class TestNullCheVuolDireQualcosa:
    """«Come i gironi» e «come la fase finale» sono scelte: non si sovrascrivono."""

    CAMPI = (
        "final_phase_time_limit_minutes",
        "final_phase_distance",
        "final_time_limit_minutes",
        "final_distance",
    )

    def test_resta_null(self, db_session):
        nulli = dict.fromkeys(self.CAMPI)
        assert _valori(_gara(_campionato(), **nulli), nulli) == nulli


@pytest.mark.unit
class TestLePropostePerFormato:
    def test_il_primo_abbinamento_segue_la_strategia(self, db_session):
        campionato = _campionato(default_max_groups=1)
        assert _gara(campionato, AMALFI).first_round_policy == "classification"

    def test_il_girone_sorteggia(self, db_session):
        assert _gara(_campionato()).first_round_policy == "random"

    def test_la_finalina_del_campionato_e_solo_del_girone(self, db_session):
        campionato = _campionato(default_max_groups=1)
        assert _gara(campionato, AMALFI).third_place_match is False

    def test_a_girone_unico_niente_fase_finale(self, db_session):
        assert _gara(_campionato(), max_groups=1).final_phase_mode == "nessuna"

    @pytest.mark.parametrize("gironi, fase", [(2, "piazzamento"), (3, "nessuna")])
    def test_il_piazzamento_vuole_due_gironi(self, db_session, gironi, fase):
        campionato = _campionato(default_final_phase_mode="piazzamento")
        assert _gara(campionato, max_groups=gironi).final_phase_mode == fase

    def test_la_finale_dei_playoff_ha_il_suo_primo_abbinamento(self, db_session):
        campionato = _campionato(default_max_groups=1)
        configurazione = PlayoffConfiguration(
            campionato_id=campionato.id,
            name="Elite",
            playoff_type=PlayoffType.TOP_N,
            max_participants=8,
        )
        db.session.add(configurazione)
        db.session.commit()
        gara = _gara(campionato, AMALFI, playoff_config_id=configurazione.id)
        assert gara.first_round_policy == "random"


@pytest.mark.unit
def test_regole_sconosciute_valgono_quelle_di_sempre(db_session):
    campionato = _campionato(default_start_rule="boh", default_break_rule="boh")
    gara = _gara(campionato)
    assert (gara.start_rule, gara.break_rule) == ("first_player", "alternate")
