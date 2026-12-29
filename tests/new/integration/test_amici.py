"""La pagina degli amici e i comandi sul profilo di un altro (ADR-122)."""

import pytest

from models import db
from models.match.models import TrioMatch
from models.partite.lettura import partite_per_avversario
from models.player.amici import pagina_amici
from models.user.amicizia_service import AmiciziaService, Rapporto
from models.user.role_enum import UserRole
from models.user.visibilita import Visibilita
from tests.new.integration.test_profilo_pubblico import (
    _client_for,
    _confermata,
    _get,
    _mostra,
    _partita_di_torneo,
    _player,
)


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    with app.app_context():
        yield


@pytest.fixture
def ada():
    return _player()


@pytest.fixture
def bea():
    return _player()


def _invia(app, chi, azione, a_chi, **campi):
    risposta = _client_for(app, chi).post(
        f"/player/amici/{azione}", data={"user_id": a_chi.id, **campi}
    )
    assert risposta.status_code == 302
    return risposta.headers["Location"]


@pytest.mark.integration
def test_dal_profilo_alla_richiesta_all_amicizia(app, ada, bea):
    profilo_di_bea = f"/player/profile/{bea.id}"
    _mostra(bea, phone=Visibilita.AMICI)
    bea.phone = "3331234567"
    db.session.commit()

    assert "/player/amici/chiedi" in _get(_client_for(app, ada), profilo_di_bea)
    assert _invia(app, ada, "chiedi", bea, next=profilo_di_bea) == profilo_di_bea
    prima = _get(_client_for(app, ada), profilo_di_bea)
    assert "Richiesta inviata" in prima
    assert "3331234567" not in prima

    pagina_di_bea = _get(_client_for(app, bea), "/player/amici")
    assert ada.username in pagina_di_bea
    assert "/player/amici/accetta" in pagina_di_bea
    _invia(app, bea, "accetta", ada)
    assert "3331234567" in _get(_client_for(app, ada), profilo_di_bea)

    _invia(app, ada, "togli", bea)
    assert "3331234567" not in _get(_client_for(app, ada), profilo_di_bea)


@pytest.mark.integration
def test_chi_e_stato_rifiutato_vede_la_stessa_pagina(app, ada, bea):
    AmiciziaService.chiedi(ada.id, bea.id)
    client = _client_for(app, ada)
    prima = pagina_amici(ada.id)
    _invia(app, bea, "rifiuta", ada)
    assert pagina_amici(ada.id) == prima
    assert "Richiesta inviata" in _get(client, "/player/amici")


@pytest.mark.integration
def test_il_ritorno_resta_nel_sito(app, ada, bea):
    dove = _invia(app, ada, "chiedi", bea, next="https://altrove.example")
    assert dove == "/player/amici"


@pytest.mark.integration
def test_all_amministratore_e_all_ospite_non_si_propone_niente(app, ada, bea):
    admin = _player()
    admin.role = UserRole.ADMIN.value
    db.session.commit()
    for client in (_client_for(app, admin), app.test_client()):
        assert "/player/amici/" not in _get(client, f"/player/profile/{ada.id}")
    # E a un amministratore non si chiede.
    pagina = _get(_client_for(app, ada), f"/player/profile/{admin.id}")
    assert "/player/amici/" not in pagina


@pytest.mark.integration
class TestSuggerimenti:
    def test_servono_tre_partite_fra_gare_e_sfide(self, app, ada, bea):
        carla = _player()
        for _volta in range(2):
            _confermata(ada, bea)
            _confermata(carla, ada)
        _partita_di_torneo(bea, ada)

        assert [(s.persona, s.partite) for s in pagina_amici(ada.id).suggerimenti] == [
            (bea, 3)
        ]
        assert "3 partite insieme" in _get(_client_for(app, ada), "/player/amici")

    def test_dopo_una_richiesta_o_un_no_non_si_insiste(self, ada, bea):
        for _volta in range(3):
            _confermata(ada, bea)
        AmiciziaService.chiedi(ada.id, bea.id)
        AmiciziaService.rifiuta(bea.id, ada.id)

        assert pagina_amici(ada.id).suggerimenti == []
        assert pagina_amici(bea.id).suggerimenti == []
        assert AmiciziaService.rapporto(bea.id, ada.id) is Rapporto.NESSUNO

    def test_chi_non_ha_un_account_non_si_suggerisce(self, ada):
        ospite = _player(is_placeholder=True)
        for _volta in range(3):
            _confermata(ada, ospite)
        assert pagina_amici(ada.id).suggerimenti == []

    def test_la_partita_a_tre_vale_uno_per_ciascun_avversario(self, ada, bea):
        carla = _player()
        partita = _partita_di_torneo(ada, bea)
        partita.is_trio = True
        db.session.add(
            TrioMatch(
                match_id=partita.id,
                player1_id=ada.id,
                player2_id=bea.id,
                player3_id=carla.id,
            )
        )
        db.session.commit()
        assert partite_per_avversario(ada.id) == {bea.id: 1, carla.id: 1}


@pytest.mark.integration
def test_l_export_non_dice_il_no(ada, bea):
    from routes.player.exports import _collect_user_data

    carla = _player()
    AmiciziaService.chiedi(ada.id, bea.id)
    AmiciziaService.rifiuta(bea.id, ada.id)
    AmiciziaService.chiedi(carla.id, ada.id)
    AmiciziaService.accetta(ada.id, carla.id)

    assert _collect_user_data(ada.id)["friends"] == {
        "friends": [carla.username],
        "requests_sent": [bea.username],
    }
