"""Il filo delle ultime volte (`models/grafici/forma.py`)."""

import pytest

from models.grafici.forma import ALTEZZA, forma

pytestmark = pytest.mark.unit


def test_senza_prove_non_c_e_un_filo():
    assert forma([]) is None


def test_chi_fa_meglio_sta_piu_in_alto():
    filo = forma([0.0, 0.5, 1.0])
    assert filo is not None
    altezze = [y for _x, y in filo.punti]
    assert altezze == sorted(altezze, reverse=True)
    assert all(0 < y < ALTEZZA for y in altezze)


def test_una_prova_sola_e_un_punto():
    filo = forma([0.4], record=True)
    assert filo is not None
    assert len(filo.punti) == 1 and filo.record
