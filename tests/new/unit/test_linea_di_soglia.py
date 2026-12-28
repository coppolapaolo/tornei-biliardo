"""La linea delle schede: le ultime sedute contro la soglia."""

from __future__ import annotations

import pytest

from models.grafici.soglia import ALTEZZA, linea_di_soglia


def test_con_due_volte_non_c_e_una_linea():
    assert linea_di_soglia([0.4, 0.8], 0.7) is None


def test_chi_supera_la_soglia_ci_sta_sopra_anche_nel_disegno():
    linea = linea_di_soglia([0.4, 0.6, 0.8], 0.7)
    assert linea is not None and linea.sopra
    assert linea.ultimo[1] < linea.soglia_y
    sotto = linea_di_soglia([0.8, 0.6, 0.4], 0.7)
    assert sotto is not None and not sotto.sopra
    assert sotto.ultimo[1] > sotto.soglia_y


@pytest.mark.parametrize("quote", [[0.5] * 3, [0.0, 1.0, 0.0], [1.0] * 8])
def test_la_soglia_e_la_linea_stanno_nel_riquadro(quote):
    linea = linea_di_soglia(quote, 0.5)
    assert linea is not None
    altezze = [float(p.split(",")[1]) for p in linea.tratto.split()]
    assert all(0 <= y <= ALTEZZA for y in [*altezze, linea.soglia_y])
