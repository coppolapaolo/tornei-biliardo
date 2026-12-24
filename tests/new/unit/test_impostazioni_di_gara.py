"""Il registro delle impostazioni e le colonne dicono la stessa cosa (ADR-094).

Il registro è un posto in più da tenere allineato allo schema: questi test
sono il prezzo pagato perché non se ne stacchi in silenzio.
"""

from __future__ import annotations

import pytest
from sqlalchemy import Boolean, Float, Integer, String

from models.campionato.models import Campionato
from models.competition.impostazioni import IMPOSTAZIONI, Vuoto
from models.competition.models import Gara
from models.matchmaking.configuration import MatchmakingStrategy

#: Le colonne `default_*` del campionato che non si propongono: il sistema di
#: classifica vale per tutto il campionato e lo propaga `TournamentService`.
NON_SI_PROPONGONO = {"default_classification_system"}

#: Un testo che ogni lettore sa leggere, e il tipo che la colonna si aspetta.
TIPO_LETTO = {Boolean: bool, Integer: int, Float: float, String: str}


def _per_vuoto(vuoto: Vuoto):
    return [i for i in IMPOSTAZIONI if i.vuoto is vuoto]


@pytest.mark.unit
def test_ogni_valore_proposto_dal_campionato_e_descritto():
    colonne = {c for c in Campionato.__table__.c.keys() if c.startswith("default_")}
    descritte = {i.dal_campionato for i in IMPOSTAZIONI}
    assert colonne - descritte == NON_SI_PROPONGONO
    assert descritte - colonne == {"has_handicap"}


@pytest.mark.unit
def test_ogni_impostazione_e_descritta_una_volta():
    campi = [i.campo for i in IMPOSTAZIONI]
    colonne = [i.dal_campionato for i in IMPOSTAZIONI]
    assert len(set(campi)) == len(campi)
    assert len(set(colonne)) == len(colonne)


@pytest.mark.unit
@pytest.mark.parametrize("impostazione", IMPOSTAZIONI, ids=lambda i: i.campo)
class TestOgniImpostazione:
    def test_le_due_colonne_esistono_e_hanno_lo_stesso_tipo(self, impostazione):
        della_gara = Gara.__table__.c[impostazione.campo].type
        del_campionato = Campionato.__table__.c[impostazione.dal_campionato].type
        assert della_gara._type_affinity is del_campionato._type_affinity

    def test_si_rilegge_nel_tipo_della_colonna(self, impostazione):
        colonna = Gara.__table__.c[impostazione.campo].type._type_affinity
        atteso = next(t for base, t in TIPO_LETTO.items() if issubclass(colonna, base))
        assert type(impostazione.dal_testo("1")) is atteso

    def test_un_vuoto_che_vuol_dire_qualcosa_si_puo_scrivere(self, impostazione):
        if impostazione.vuoto is not Vuoto.NON_PREVISTO:
            assert Gara.__table__.c[impostazione.campo].nullable


@pytest.mark.unit
class TestIlVuotoValeCioCheDice:
    """Il significato dichiarato è quello che applicano le `effective_*`."""

    def _gara(self, **valori) -> Gara:
        return Gara(
            matchmaking_strategy=MatchmakingStrategy.ROUND_ROBIN.value,
            distance=5,
            time_limit_minutes=40,
            **valori,
        )

    @pytest.mark.parametrize(
        "impostazione", _per_vuoto(Vuoto.COME_IL_CAMPIONATO), ids=lambda i: i.campo
    )
    def test_come_il_campionato(self, impostazione):
        valore = {
            "has_handicap": True,
            "start_rule": "lag",
            "break_rule": "winner_breaks",
            "time_limit_minutes": 25,
            "max_groups": 3,
            "group_seeding": "elo",
            "final_phase_mode": "tabellone",
            "qualifiers_per_group": 4,
        }[impostazione.campo]
        gara = Gara(
            matchmaking_strategy=MatchmakingStrategy.ROUND_ROBIN.value,
            campionato=Campionato(**{impostazione.dal_campionato: valore}),
        )
        effettivo = getattr(gara, f"effective_{impostazione.campo}")
        assert getattr(effettivo, "value", effettivo) == valore

    def test_come_i_gironi(self):
        gara = self._gara()
        assert {i.campo for i in _per_vuoto(Vuoto.COME_I_GIRONI)} == {
            "final_phase_distance",
            "final_phase_time_limit_minutes",
        }
        assert gara.effective_final_phase_distance == 5
        assert gara.effective_final_phase_time_limit_minutes == 40

    def test_come_la_fase_finale(self):
        gara = self._gara(final_phase_distance=7, final_phase_time_limit_minutes=60)
        assert {i.campo for i in _per_vuoto(Vuoto.COME_LA_FASE_FINALE)} == {
            "final_distance",
            "final_time_limit_minutes",
        }
        assert gara.effective_final_distance == 7
        assert gara.effective_final_time_limit_minutes == 60
