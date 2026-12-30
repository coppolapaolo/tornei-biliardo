"""Il quadrante delle ventiquattro ore (ADR-125)."""

from models.grafici.orologio import orologio


def test_una_giornata_vuota_si_disegna_lo_stesso():
    quadrante = orologio({}, {})
    assert [h.ora for h in quadrante.ore] == list(range(24))
    assert not any(h.tratto_oggi or h.tratto_solito for h in quadrante.ore)
    assert all(h.bersaglio for h in quadrante.ore)


def test_ogni_ora_porta_i_suoi_due_numeri():
    quadrante = orologio({21: 4}, {21: 2.5, 9: 1.0})
    nove, ventuno = quadrante.ore[9], quadrante.ore[21]
    assert (ventuno.oggi, ventuno.solito) == (4, 2.5)
    assert ventuno.tratto_oggi and ventuno.tratto_solito
    assert (nove.oggi, nove.tratto_oggi) == (0, "")
    assert nove.tratto_solito


def test_la_mezzanotte_sta_in_alto_e_le_sei_a_destra():
    quadrante = orologio({}, {})
    dove = {ora: (x, y) for x, y, ora in quadrante.etichette}
    assert dove[0][1] < quadrante.centro < dove[12][1]
    assert dove[18][0] < quadrante.centro < dove[6][0]


def test_i_due_numeri_stanno_sulla_stessa_scala():
    """A numeri uguali, spicchi alti uguale: cambia solo la larghezza."""
    solo_oggi = orologio({3: 2}, {5: 4.0}).ore[3].tratto_oggi
    da_solo = orologio({3: 2}, {}).ore[3].tratto_oggi
    assert solo_oggi != da_solo
