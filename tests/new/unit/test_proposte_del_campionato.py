"""Cosa il campionato propone alle gare già create, campo per campo (ADR-075).

Le attese sono scritte per esteso e non ricavate dal registro delle
impostazioni (ADR-094): se il registro cambia una mappa, una conversione o un
formato, qui si vede.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from models.base import db
from models.campionato.models import Campionato
from models.campionato.proposte import (
    CAMPI_PROPOSTI,
    _valore_da_scrivere,
    applica,
    proposta,
)
from models.competition.services import GaraService
from models.location.models import BilliardHall
from models.matchmaking.configuration import MatchmakingStrategy
from models.preset.payload import esplicita

GIRONE = MatchmakingStrategy.ROUND_ROBIN.value

DAL_CAMPIONATO_ALLA_GARA = {
    "default_venue_id": "billiard_hall_id",
    "default_entry_fee": "entry_fee",
    "default_rounds_count": "rounds_count",
    "default_odd_policy": "odd_number_policy",
    "default_first_round_policy": "first_round_policy",
    "default_anti_rematch": "anti_rematch_enabled",
    "default_start_rule": "start_rule",
    "default_break_rule": "break_rule",
    "has_handicap": "has_handicap",
    "default_time_limit_minutes": "time_limit_minutes",
    "default_catena_turno": "catena_turno",
    "default_catena_gara": "catena_gara",
    "default_points_win": "points_win",
    "default_points_draw": "points_draw",
    "default_points_loss": "points_loss",
    "default_max_groups": "max_groups",
    "default_group_seeding": "group_seeding",
    "default_final_phase_mode": "final_phase_mode",
    "default_qualifiers_per_group": "qualifiers_per_group",
    "default_third_place_match": "third_place_match",
    "default_final_phase_time_limit_minutes": "final_phase_time_limit_minutes",
    "default_final_phase_distance": "final_phase_distance",
    "default_final_time_limit_minutes": "final_time_limit_minutes",
    "default_final_distance": "final_distance",
    "default_gara_classification_system": "classification_system",
}

#: I valori nuovi del campionato, tutti diversi da quelli di una gara appena nata.
VALORI_NUOVI = {
    "default_venue_id": 999,
    "default_entry_fee": 12.5,
    "default_rounds_count": 7,
    "default_odd_policy": "bye_with_challenge",
    "default_first_round_policy": "classification",
    "default_anti_rematch": False,
    "default_start_rule": "first_player",
    "default_break_rule": "winner_breaks",
    "has_handicap": True,
    "default_time_limit_minutes": 45,
    "default_catena_turno": "[]",
    "default_catena_gara": "[]",
    "default_points_win": 5,
    "default_points_draw": 4,
    "default_points_loss": 2,
    "default_max_groups": 4,
    "default_group_seeding": "elo",
    "default_final_phase_mode": "tabellone",
    "default_qualifiers_per_group": 3,
    "default_third_place_match": True,
    "default_final_phase_time_limit_minutes": 50,
    "default_final_phase_distance": 6,
    "default_final_time_limit_minutes": 0,
    "default_final_distance": 9,
    "default_gara_classification_system": "RACK",
}

DEI_GIRONI = {"max_groups", "group_seeding"}
DELLA_FASE_FINALE = {
    "final_phase_mode",
    "qualifiers_per_group",
    "third_place_match",
    "final_phase_time_limit_minutes",
    "final_phase_distance",
    "final_time_limit_minutes",
    "final_distance",
}
DI_OGNI_FORMATO = (
    set(DAL_CAMPIONATO_ALLA_GARA.values()) - DEI_GIRONI - DELLA_FASE_FINALE
)

#: Sul tabellone discendono dal formato (`bracket_derived_fields`, ADR-080).
DECISI_DAL_TABELLONE = {
    "rounds_count",
    "odd_number_policy",
    "anti_rematch_enabled",
    "classification_system",
}


@pytest.fixture
def gara_non_avviata(db_session):
    def crea(strategia: str, gironi: int = 1):
        a_tabellone = strategia in ("direct_elimination", "double_knockout")
        sistema = "POSITION" if a_tabellone else "WINS"
        campionato = Campionato(
            name=f"Lunedì {uuid.uuid4().hex[:6]}",
            campionato_type=strategia,
            default_classification_system=sistema,
            is_active=True,
        )
        db.session.add(campionato)
        db.session.commit()
        gara = GaraService.create_gara(
            campionato_id=campionato.id,
            number=1,
            name="Gara 1",
            date=date.today() + timedelta(days=7),
            discipline="8_ball",
            distance=3,
            is_race_to=True,
            matchmaking_strategy=strategia,
            classification_system=sistema,
            odd_number_policy="bye",
            rounds_count=3,
            max_participants=8,
        )
        # Dopo la nascita: il servizio vieta più gironi dove si sommano i totali.
        gara.max_groups = gironi
        db.session.commit()
        return gara

    return crea


def _proposti(gara, tranne=()):
    cambi = {c: (None, v) for c, v in VALORI_NUOVI.items() if c not in tranne}
    righe = proposta(gara.campionato, cambi)
    return {c.campo_gara: c.nuovo for riga in righe for c in riga.campi}


@pytest.mark.unit
def test_quale_valore_del_campionato_va_in_quale_campo():
    assert CAMPI_PROPOSTI == DAL_CAMPIONATO_ALLA_GARA


@pytest.mark.unit
class TestAQualiGareSiPropone:
    def test_amalfi_non_riceve_gironi_ne_fase_finale(self, gara_non_avviata):
        proposti = _proposti(gara_non_avviata("amalfi"))
        # L'anti-reincontro spento no: Amalfi lo richiede.
        assert set(proposti) == DI_OGNI_FORMATO - {"anti_rematch_enabled"}
        assert proposti["odd_number_policy"] == "bye_with_challenge"
        assert proposti["first_round_policy"] == "classification"

    @pytest.mark.parametrize("strategia", ["direct_elimination", "double_knockout"])
    def test_il_tabellone_non_riceve_cio_che_decide_il_formato(
        self, gara_non_avviata, strategia
    ):
        proposti = _proposti(gara_non_avviata(strategia))
        assert set(proposti) == DI_OGNI_FORMATO - DECISI_DAL_TABELLONE

    def test_piu_gironi_ricevono_anche_la_fase_finale(self, gara_non_avviata):
        proposti = _proposti(gara_non_avviata(GIRONE, gironi=2))
        # X con prova e primo turno da classifica col girone non esistono: si
        # propone ciò che la gara terrebbe, e la gara ce l'ha già.
        assert set(proposti) == (DI_OGNI_FORMATO | DEI_GIRONI | DELLA_FASE_FINALE) - {
            "odd_number_policy",
            "first_round_policy",
        }

    def test_girone_unico_senza_nuovi_gironi_non_riceve_la_fase_finale(
        self, gara_non_avviata
    ):
        proposti = _proposti(gara_non_avviata(GIRONE), tranne={"default_max_groups"})
        assert DELLA_FASE_FINALE.isdisjoint(proposti)
        assert "group_seeding" in proposti

    def test_girone_unico_la_riceve_insieme_ai_gironi(self, gara_non_avviata):
        proposti = _proposti(gara_non_avviata(GIRONE))
        assert DELLA_FASE_FINALE | DEI_GIRONI <= set(proposti)


@pytest.mark.unit
class TestLAntiReincontro:
    """La storia dà il valore nuovo come testo: «false» non è un sì."""

    CAMBIO = {"default_anti_rematch": ("true", "false")}

    def test_spento_nel_campionato_non_si_propone_a_una_gara_amalfi(
        self, gara_non_avviata
    ):
        gara = gara_non_avviata("amalfi")
        assert proposta(gara.campionato, self.CAMBIO) == []

    def test_a_una_gara_random_si_propone_e_si_spegne(self, gara_non_avviata):
        gara = gara_non_avviata("random")
        assert [r.gara for r in proposta(gara.campionato, self.CAMBIO)] == [gara]
        applica(
            gara.campionato,
            {gara.id: ["anti_rematch_enabled"]},
            {"anti_rematch_enabled": "false"},
        )
        assert gara.anti_rematch_enabled is False

    def test_a_una_gara_amalfi_spenta_si_applica_cio_che_si_propone(
        self, gara_non_avviata
    ):
        """Una gara spenta da una proposta di prima si riaccende, non si rispegne."""
        gara = gara_non_avviata("amalfi")
        gara.anti_rematch_enabled = False
        db.session.commit()
        (riga,) = proposta(gara.campionato, self.CAMBIO)
        assert [(c.attuale, c.nuovo) for c in riga.campi] == [("false", "true")]
        applica(
            gara.campionato,
            {gara.id: ["anti_rematch_enabled"]},
            {"anti_rematch_enabled": "false"},
        )
        assert gara.anti_rematch_enabled is True


@pytest.mark.unit
class TestDalTestoDellaStoriaAlValore:
    @pytest.mark.parametrize(
        "campo", ["has_handicap", "anti_rematch_enabled", "third_place_match"]
    )
    @pytest.mark.parametrize(
        "testo, valore",
        [("True", True), ("1", True), (True, True), ("False", False), (None, False)],
    )
    def test_si_o_no(self, campo, testo, valore):
        assert _valore_da_scrivere(campo, testo) == {campo: valore}

    @pytest.mark.parametrize(
        "campo",
        [
            "rounds_count",
            "points_win",
            "points_draw",
            "points_loss",
            "max_groups",
            "qualifiers_per_group",
        ],
    )
    def test_numero_sempre_presente(self, campo):
        assert _valore_da_scrivere(campo, "4") == {campo: 4}
        with pytest.raises((TypeError, ValueError)):
            _valore_da_scrivere(campo, None)

    @pytest.mark.parametrize(
        "campo",
        [
            "final_phase_time_limit_minutes",
            "final_phase_distance",
            "final_time_limit_minutes",
            "final_distance",
        ],
    )
    @pytest.mark.parametrize(
        "testo, valore", [("20", 20), ("0", 0), ("", None), (None, None)]
    )
    def test_numero_che_puo_mancare(self, campo, testo, valore):
        assert _valore_da_scrivere(campo, testo) == {campo: valore}

    @pytest.mark.parametrize(
        "testo, valore", [("30", 30), ("0", 0), ("", 0), (None, 0)]
    )
    def test_il_limite_di_tempo_vuoto_e_senza_limite(self, testo, valore):
        assert _valore_da_scrivere("time_limit_minutes", testo) == {
            "time_limit_minutes": valore
        }

    @pytest.mark.parametrize(
        "testo, valore", [("12.5", 12.5), ("0", 0.0), ("", None), (None, None)]
    )
    def test_la_quota(self, testo, valore):
        assert _valore_da_scrivere("entry_fee", testo) == {"entry_fee": valore}

    @pytest.mark.parametrize(
        "campo",
        [
            "odd_number_policy",
            "first_round_policy",
            "start_rule",
            "break_rule",
            "catena_turno",
            "catena_gara",
            "group_seeding",
            "final_phase_mode",
            "classification_system",
        ],
    )
    @pytest.mark.parametrize(
        "testo, valore", [("lag", "lag"), ("[]", "[]"), ("", None), (None, None)]
    )
    def test_testo(self, campo, testo, valore):
        assert _valore_da_scrivere(campo, testo) == {campo: valore}

    def test_la_sala_porta_con_se_il_suo_nome(self, db_session):
        sala = BilliardHall(name="Sala Prova", city="Udine")
        db.session.add(sala)
        db.session.commit()
        assert _valore_da_scrivere("billiard_hall_id", str(sala.id)) == {
            "billiard_hall_id": sala.id,
            "location": "Sala Prova",
        }

    @pytest.mark.parametrize("testo", [None, "", "987654"])
    def test_senza_sala(self, db_session, testo):
        assert _valore_da_scrivere("billiard_hall_id", testo) == {
            "billiard_hall_id": None,
            "location": None,
        }


@pytest.mark.unit
def test_il_preset_scrive_i_valori_che_la_gara_prendeva_dal_campionato():
    """Gli altri campi vuoti restano vuoti: non dicono «come il campionato»."""
    campionato = Campionato(**VALORI_NUOVI)
    vuoti = dict.fromkeys(DAL_CAMPIONATO_ALLA_GARA.values())
    riempiti = {c: v for c, v in esplicita(vuoti, campionato).items() if v is not None}
    assert riempiti == {
        "has_handicap": True,
        "start_rule": "first_player",
        "break_rule": "winner_breaks",
        "time_limit_minutes": 45,
        "max_groups": 4,
        "group_seeding": "elo",
        "final_phase_mode": "tabellone",
        "qualifiers_per_group": 3,
    }
