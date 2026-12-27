"""Quale passo propone la home (ADR-107): le regole, senza database."""

from datetime import date, timedelta

import pytest

from models.percorsi.registro import CITTA, PERCORSI
from models.percorsi.scelta import Avanzamento, appena_fatta, prossimo_passo

OGGI = date(2026, 12, 27)


def _percorsi(**raggiunte):
    """Ogni percorso con le sue prime tappe fatte nei giorni indicati."""
    return [
        Avanzamento(
            p, {t.codice: g for t, g in zip(p.tappe, raggiunte.get(p.codice, ()))}
        )
        for p in PERCORSI
    ]


def _passo(percorsi, interessi=(), nascosti=(), gara=True):
    passo = prossimo_passo(percorsi, interessi, nascosti, lambda: gara)
    return passo and passo.tappa.codice


def test_a_chi_non_ha_detto_la_citta_si_chiede_quella():
    assert _passo(_percorsi()) == CITTA


def test_la_citta_da_sola_non_e_aver_cominciato():
    """La chiede l'iscrizione: gli interessi vincono lo stesso."""
    assert _passo(_percorsi(gioca=[OGGI]), interessi=["match"]) == "sfida"


def test_un_percorso_cominciato_viene_prima_degli_interessi():
    percorsi = _percorsi(gioca=[OGGI], allenati=[OGGI])
    assert _passo(percorsi, interessi=["match"]) == "esercizio_rifatto"


def test_fra_due_cominciati_vale_l_ultimo_toccato():
    percorsi = _percorsi(allenati=[OGGI - timedelta(days=9)], sfida=[OGGI])
    assert _passo(percorsi) == "sfida_confermata"


def test_senza_gare_in_zona_si_passa_ad_altro():
    percorsi = _percorsi(gioca=[OGGI])
    assert _passo(percorsi, interessi=["tornei"]) == "iscrizione"
    assert _passo(percorsi, interessi=["tornei"], gara=False) == "sfida"


def test_quello_che_non_interessa_non_si_propone():
    assert _passo(_percorsi(sfida=[OGGI]), nascosti=["sfida", "gioca"]) == "esercizio"


def test_insegna_arriva_a_chi_ha_finito_un_altro_percorso():
    altri = ["gioca", "sfida", "organizza"]
    assert _passo(_percorsi(), nascosti=[*altri, "allenati"]) is None
    finito = _percorsi(allenati=[OGGI] * 3)
    assert _passo(finito, nascosti=altri) == "esercizio_creato"


def test_a_chi_ha_fatto_tutto_non_resta_niente():
    assert _passo(_percorsi(**{p.codice: [OGGI] * 3 for p in PERCORSI})) is None


@pytest.mark.parametrize("giorni,si_vede", [(0, True), (6, True), (7, False)])
def test_la_tappa_raggiunta_si_vede_per_una_settimana(giorni, si_vede):
    percorsi = _percorsi(sfida=[OGGI - timedelta(days=giorni)])
    fatta = appena_fatta(percorsi, (), OGGI)
    assert (fatta is not None and fatta.codice == "sfida") == si_vede


def test_di_due_tappe_dello_stesso_giorno_si_dice_la_piu_avanti():
    fatta = appena_fatta(_percorsi(sfida=[OGGI, OGGI]), (), OGGI)
    assert fatta is not None and fatta.codice == "sfida_confermata"


def test_la_citta_non_si_festeggia():
    assert appena_fatta(_percorsi(gioca=[OGGI]), (), OGGI) is None


def test_i_codici_sono_unici_e_i_nascosti_stanno_nella_colonna():
    codici = [t.codice for p in PERCORSI for t in p.tappe]
    assert len(codici) == len(set(codici)) == 15
    assert len(",".join(p.codice for p in PERCORSI)) <= 100
