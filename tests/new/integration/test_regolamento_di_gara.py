"""La pagina pubblica «Regolamento di gara» (ADR-075).

Chiunque — anche senza account — vede con che regole si gioca, da quale turno
vale un cambio, la storia delle modifiche e il documento del regolamento.
"""

from __future__ import annotations

import uuid
from datetime import date, time, timedelta

import pytest

from models.base import db
from models.campionato.models import Campionato
from models.competition.round_configuration import RoundConfiguration
from models.competition.round_creation import (
    create_matches_from_pairings,
    resolve_round_overrides,
)
from models.competition.services import GaraService
from models.matchmaking.strategies.base import Pairing
from models.storia.regolamento import regolamento

pytestmark = pytest.mark.integration


@pytest.fixture
def gara(db_session):
    camp = Campionato(
        name=f"C {uuid.uuid4().hex[:6]}",
        campionato_type="amalfi",
        rules_url="https://esempio.it/regolamento.pdf",
    )
    db_session.add(camp)
    db_session.commit()
    g = GaraService.create_gara(
        number=1,
        name="Gara 1",
        date=date.today() + timedelta(days=10),
        time=time(20, 0),
        discipline="9_ball",
        distance=5,
        rounds_count=4,
        campionato_id=camp.id,
        location="Sala A",
    )
    db_session.commit()
    return g


class TestLaPagina:
    def test_pubblica_con_impostazioni_storia_e_documento(self, client, gara):
        GaraService.update_gara(gara.id, location="Sala B", motivo="Sala chiusa")
        pagina = client.get(f"/gara/{gara.id}/regolamento")
        assert pagina.status_code == 200
        testo = pagina.get_data(as_text=True)
        assert "In vigore" in testo
        assert "Sala B" in testo
        assert "Sala chiusa" in testo
        assert "Regolamento completo" in testo
        assert "https://esempio.it/regolamento.pdf" in testo

    def test_il_documento_della_gara_vince_su_quello_del_campionato(self, gara):
        assert gara.effective_rules_url == "https://esempio.it/regolamento.pdf"
        gara.rules_url = "https://esempio.it/gara1.pdf"
        db.session.commit()
        assert gara.effective_rules_url == "https://esempio.it/gara1.pdf"

    def test_la_pagina_della_gara_ci_porta(self, client, gara):
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert f"/gara/{gara.id}/regolamento" in pagina


class TestTurnoPerTurno:
    def test_uguali_niente_sezione(self, gara):
        assert regolamento(gara).per_turno == []

    def test_un_turno_diverso_si_vede(self, db_session, gara):
        db_session.add(RoundConfiguration(gara_id=gara.id, round_number=4, distance=7))
        db_session.commit()
        gruppi = regolamento(gara).per_turno
        assert [(g.dal, g.al) for g in gruppi] == [(1, 3), (4, 4)]
        assert gruppi[0].regole[1] == "5" and gruppi[1].regole[1] == "7"


class TestGaraASet:
    """Una gara a set dice quanti set servono, non solo i triangoli.

    Fino al 24/12/2026 la pagina mostrava «Distanza 5» e basta: chi leggeva
    non sapeva che si giocava a set. ADR-075 vuole ogni impostazione.
    """

    AL_3_SET = "Al 3 set, ogni set al 5 triangoli"

    @pytest.fixture
    def gara_a_set(self, gara):
        GaraService.update_gara(
            gara.id,
            is_race_to=True,
            is_multi_set=True,
            match_distance=3,
            is_race_to_sets=True,
        )
        return gara

    @staticmethod
    def _voci(gara):
        return {voce.campo: voce for voce in regolamento(gara).in_vigore}

    def test_la_distanza_dice_set_e_triangoli(self, client, gara_a_set):
        voci = self._voci(gara_a_set)
        assert voci["distance"].frase == self.AL_3_SET
        # «Al N» o «esattamente N» è già nella frase.
        assert "is_race_to" not in voci
        pagina = client.get(f"/gara/{gara_a_set.id}/regolamento")
        assert self.AL_3_SET in pagina.get_data(as_text=True)

    def test_set_e_triangoli_esatti(self, gara_a_set):
        GaraService.update_gara(gara_a_set.id, is_race_to=False, is_race_to_sets=False)
        assert (
            self._voci(gara_a_set)["distance"].frase
            == "Esattamente 3 set, ogni set esattamente 5 triangoli"
        )

    def test_il_cambio_dei_set_si_vede_accanto_alla_distanza(self, gara_a_set):
        GaraService.update_gara(gara_a_set.id, match_distance=2)
        voce = self._voci(gara_a_set)["distance"]
        assert voce.cambiata is not None
        assert "match_distance" in {riga.field for riga in voce.cambiata.fields}

    def test_a_set_unico_resta_come_prima(self, gara):
        voci = self._voci(gara)
        assert voci["distance"].frase is None
        assert voci["distance"].valore == "5"
        assert "is_race_to" in voci

    def test_un_turno_con_altri_set_si_vede(self, client, db_session, gara_a_set):
        db_session.add(
            RoundConfiguration(
                gara_id=gara_a_set.id,
                round_number=4,
                is_multi_set=True,
                match_distance=2,
            )
        )
        db_session.commit()
        gruppi = regolamento(gara_a_set).per_turno
        assert [(g.dal, g.al) for g in gruppi] == [(1, 3), (4, 4)]
        testo = client.get(f"/gara/{gara_a_set.id}/regolamento").get_data(as_text=True)
        assert "Al 2 set, ogni set al 5 triangoli" in testo

    def test_un_solo_turno_a_set(self, client, db_session, gara):
        GaraService.update_gara(gara.id, is_race_to=True)
        db_session.add(
            RoundConfiguration(
                gara_id=gara.id, round_number=4, is_multi_set=True, match_distance=3
            )
        )
        db_session.commit()
        assert len(regolamento(gara).per_turno) == 2
        testo = client.get(f"/gara/{gara.id}/regolamento").get_data(as_text=True)
        assert self.AL_3_SET in testo

    def test_il_turno_nato_e_quelli_da_giocare_sono_uguali(
        self, db_session, isolated_players, gara_a_set
    ):
        """Sulla partita a set `match_distance` conta i set, non i triangoli:
        letta come distanza spezzava turni con le stesse regole."""
        coppia = (isolated_players[0].id, isolated_players[1].id)
        create_matches_from_pairings(
            gara_a_set,
            [Pairing(players=coppia)],
            1,
            **resolve_round_overrides(gara_a_set, 1),
        )
        db_session.commit()
        assert regolamento(gara_a_set).per_turno == []


class TestPrimoTurnoEFinalina:
    """Il criterio del primo turno e la finalina, dove sono una scelta."""

    @staticmethod
    def _voci(gara):
        return {voce.campo: voce for voce in regolamento(gara).in_vigore}

    @staticmethod
    def _singola(strategia, **valori):
        a_tabellone = strategia == "direct_elimination"
        return GaraService.create_gara(
            number=1,
            name="Gara singola",
            date=date.today() + timedelta(days=10),
            discipline="9_ball",
            distance=5,
            is_race_to=True,
            rounds_count=3,
            director_id=1,
            matchmaking_strategy=strategia,
            classification_system="POSITION" if a_tabellone else "WINS",
            odd_number_policy="bye",
            max_participants=8,
            **valori,
        )

    def test_il_primo_turno_si_legge(self, client, gara):
        GaraService.update_gara(gara.id, first_round_policy="rating")
        voce = self._voci(gara)["first_round_policy"]
        assert voce.valore == "rating"
        assert voce.cambiata is not None
        testo = client.get(f"/gara/{gara.id}/regolamento").get_data(as_text=True)
        assert "Basato su rating" in testo

    @pytest.mark.parametrize("strategia", ["round_robin", "random"])
    def test_chi_sorteggia_sempre_non_lo_dice(self, isolated_players, strategia):
        voci = self._voci(self._singola(strategia))
        assert "first_round_policy" not in voci
        assert "third_place_match" not in voci

    @pytest.mark.parametrize("finalina, valore", [(True, "true"), (False, "false")])
    def test_la_finalina_dell_eliminazione_diretta(
        self, client, isolated_players, finalina, valore
    ):
        gara = self._singola("direct_elimination", third_place_match=finalina)
        assert self._voci(gara)["third_place_match"].valore == valore
        testo = client.get(f"/gara/{gara.id}/regolamento").get_data(as_text=True)
        assert "Finalina" in testo

    def test_un_cambio_della_fase_finale_si_vede_accanto_ai_gironi(
        self, isolated_players
    ):
        gara = self._singola("round_robin", max_groups=2, final_phase_mode="tabellone")
        GaraService.update_gara(gara.id, final_distance=7)
        voce = self._voci(gara)["max_groups"]
        assert voce.cambiata is not None
        assert "final_distance" in {riga.field for riga in voce.cambiata.fields}
