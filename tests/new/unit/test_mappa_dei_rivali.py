"""La geometria della mappa dei rivali: vicino chi hai sfidato da poco."""

from __future__ import annotations

import math

import pytest

from models.grafici.rivali import CENTRO, LATO, distanza, rivali

pytestmark = pytest.mark.unit


def _dal_centro(bilia) -> float:
    return math.hypot(bilia.x - CENTRO, bilia.y - CENTRO)


def test_chi_non_vedi_da_tempo_sta_piu_lontano():
    disegno = rivali([(90, 5), (2, 5), (20, 5)])

    lontano, vicino, medio = map(_dal_centro, disegno.bilie)
    assert vicino < medio < lontano


def test_oltre_sei_mesi_la_distanza_non_cresce_piu():
    assert distanza(180) == distanza(2000)


def test_chi_sfidi_di_piu_ha_la_bilia_piu_grande():
    tante, poche = rivali([(5, 40), (5, 3)]).bilie

    assert tante.raggio > poche.raggio


@pytest.mark.parametrize("quanti", range(1, 7))
@pytest.mark.parametrize("giorni", [0, 30, 400])
def test_le_bilie_non_si_coprono_e_stanno_nel_disegno(quanti, giorni):
    bilie = rivali([(giorni, 10)] * quanti).bilie

    for n, una in enumerate(bilie):
        assert una.raggio < una.x < LATO - una.raggio
        assert una.raggio < una.y < LATO - una.raggio
        for altra in bilie[n + 1 :]:
            distanza_fra = math.hypot(una.x - altra.x, una.y - altra.y)
            assert distanza_fra > una.raggio + altra.raggio


def test_senza_avversari_restano_i_cerchi():
    disegno = rivali([])

    assert disegno.bilie == []
    assert [c.giorni for c in disegno.cerchi] == [7, 30, 90]
