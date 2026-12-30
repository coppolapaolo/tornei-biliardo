"""Tempi, errori ed esiti dei lavori periodici (ADR-127)."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

import scripts.auto_deploy as auto_deploy
import scripts.daily_jobs as daily_jobs
from models.base import utc_now
from models.grafici.tempi import tempi
from models.salute.lavori import Lavoro, Stato, leggi_esiti
from models.salute.misura import misura, riassumi
from models.salute.models import TUTTE
from models.visite.pagine import lettore_di_pagine
from tests.new.unit.test_visite import _r

NOSTRO = "www.torneibiliardo.it"
GIORNO = date(2026, 12, 29)


@pytest.fixture
def misure(app):
    def _misure(*richieste):
        with app.app_context():
            return misura(richieste, lettore_di_pagine(app), NOSTRO)

    return _misure


def test_il_riassunto_di_una_giornata():
    attesa = riassumi([0.1] * 18 + [2.0, 9.0])
    assert (attesa.richieste, attesa.lente) == (20, 1)
    assert (attesa.mediana, attesa.p95) == (0.1, 2.0)
    assert riassumi([0.3]).p95 == 0.3


def test_si_misura_cio_che_qualcuno_aspetta(misure):
    tempi_ = misure(
        _r(percorso="/", secondi=0.4),
        _r(percorso="/auth/login", metodo="POST", stato=302, secondi=0.6),
        _r(percorso="/static/css/x.css"),
        _r(percorso="/sse/poll/user/3"),
        _r(percorso="/", agente="Googlebot"),
        _r(percorso="/", secondi=None),
        _r(percorso="/", stato=500),
    ).tempi
    assert tempi_[GIORNO, TUTTE] == [0.4, 0.6]
    assert tempi_[GIORNO, "auth.login"] == [0.6]


def test_un_errore_del_server_conta_da_ovunque(misure):
    errori = misure(_r(percorso="/garas", stato=500, agente="Googlebot")).errori
    assert dict(errori) == {(GIORNO, 500, "main.public_garas_list", ""): 1}


def test_una_pagina_che_manca_conta_solo_se_ci_si_arriva_da_noi(misure):
    da_noi = f"https://{NOSTRO}/garas"
    errori = misure(
        _r(percorso="/wp-login.php", stato=404),
        _r(percorso="/x", stato=404, referer="https://www.google.com/"),
        _r(percorso="/x", stato=404, referer="http://[storto"),
        _r(percorso="/x", stato=404, referer=da_noi),
        _r(percorso="/dashboard", stato=403, referer=da_noi),
    ).errori
    assert dict(errori) == {(GIORNO, 404, "", "main.public_garas_list"): 1}


def test_il_limite_si_vede_anche_quando_i_tempi_sono_bassi():
    t = tempi([(GIORNO, 0.2, 0.5), (GIORNO + timedelta(days=1), 0.2, 3.0)], 2.0)
    assert [g.oltre for g in t.giornate] == [False, True]
    assert 0 < t.giornate[1].y_lenta < t.y_limite < t.giornate[0].y_lenta
    assert tempi([(GIORNO, 0.1, 0.2)], 2.0).y_limite > 0


# --- gli esiti dei lavori ----------------------------------------------------


@pytest.fixture
def cartella(tmp_path, monkeypatch):
    # Il modulo che gli script importano davvero, non `scripts.esito`.
    monkeypatch.setitem(auto_deploy.annota.__globals__, "CARTELLA", tmp_path / "x")
    return tmp_path / "x"


def _stato(cartella, lavoro, adesso=None) -> Stato:
    esiti = {e.lavoro: e for e in leggi_esiti(cartella, adesso or utc_now())}
    return esiti[lavoro].stato


def test_quello_che_uno_script_scrive_la_pagina_lo_legge(cartella):
    assert _stato(cartella, Lavoro.COPIA) is Stato.MAI_VISTO
    auto_deploy.annota("copia", True, "41 MB")
    esito = next(
        e for e in leggi_esiti(cartella, utc_now()) if e.lavoro is Lavoro.COPIA
    )
    assert (esito.stato, esito.dettaglio) == (Stato.FATTO, "41 MB")
    auto_deploy.annota("copia", False)
    assert _stato(cartella, Lavoro.COPIA) is Stato.FALLITO


def test_un_lavoro_che_non_gira_piu_e_fermo(cartella):
    auto_deploy.annota("copia", True)
    auto_deploy.annota("promemoria", True)
    fra_tre_ore = utc_now() + timedelta(hours=3)
    assert _stato(cartella, Lavoro.COPIA, fra_tre_ore) is Stato.FATTO
    assert _stato(cartella, Lavoro.PROMEMORIA, fra_tre_ore) is Stato.FERMO
    assert _stato(cartella, Lavoro.COPIA, utc_now() + timedelta(days=2)) is Stato.FERMO


def test_i_lavori_da_guardare_vengono_prima(cartella):
    auto_deploy.annota("salute", False)
    assert leggi_esiti(cartella, utc_now())[0].lavoro is Lavoro.SALUTE


@pytest.mark.parametrize("testo", ["", "{", "{}", json.dumps({"quando": "boh"})])
def test_un_file_storto_non_rompe_la_pagina(cartella, testo):
    cartella.mkdir()
    (cartella / "copia.json").write_text(testo)
    assert _stato(cartella, Lavoro.COPIA) is Stato.MAI_VISTO


def test_un_disco_che_non_scrive_non_ferma_il_lavoro(cartella):
    cartella.write_text("un file al posto della cartella")
    auto_deploy.annota("copia", True)


def test_ogni_lavoro_giornaliero_ha_il_suo_nome_nella_pagina():
    assert set(daily_jobs.JOBS) <= {lavoro.value for lavoro in Lavoro}


def _uscita():
    raise SystemExit(1)


@pytest.mark.parametrize("main, stato", [(lambda: None, Stato.FATTO), (_uscita, None)])
def test_un_deploy_fermato_e_un_deploy_non_riuscito(cartella, monkeypatch, main, stato):
    monkeypatch.setattr(auto_deploy, "main", main)
    if stato:
        auto_deploy.main_con_esito()
    else:
        with pytest.raises(SystemExit):
            auto_deploy.main_con_esito()
    assert _stato(cartella, Lavoro.CODICE) is (stato or Stato.FALLITO)
