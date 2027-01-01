"""La forza per l'handicap: le stesse partite, partendo dalla categoria."""

from __future__ import annotations

import pytest

from models.rating import rack_engine
from models.rating.forza import Forze, vantaggio

pytestmark = pytest.mark.unit


def test_partendo_tutti_uguali_e_l_elo():
    forze = Forze({})
    forze.impara(1, 2, 4, 1)
    forze.impara(2, 1, 3, 2)

    prima = rack_engine.variazione(1200, 1200, 4, 1)
    poi = rack_engine.variazione(1200 - prima, 1200 + prima, 3, 2, 5, 5)
    assert forze.di(1) == pytest.approx(1200 + prima - poi)
    assert forze.di(2) == pytest.approx(1200 - prima + poi)


def test_i_tre_scontri_di_un_trio_si_contano_insieme():
    """Come per l'ELO: l'ordine delle coppie non cambia il risultato."""
    scontri = {(1, 2): (3, 1), (1, 3): (2, 2), (2, 3): (0, 4)}
    dritto, rovescio = Forze({1: 1300}), Forze({1: 1300})
    dritto.impara_insieme(scontri)
    rovescio.impara_insieme(dict(reversed(scontri.items())))

    atteso = 1300 + sum(
        rack_engine.variazione(1300, 1300, *v) for v in ((3, 1), (2, 2))
    )
    assert dritto.di(1) == pytest.approx(atteso)
    for giocatore in (1, 2, 3):
        assert dritto.di(giocatore) == pytest.approx(rovescio.di(giocatore))


def test_le_partite_fra_pari_categoria_non_toccano_il_divario():
    """Nessun risultato dice quanto valgono gli uni contro gli altri."""
    forze = Forze({1: 1400, 2: 1400, 3: 1200, 4: 1200})
    for _ in range(30):
        forze.impara(1, 2, 3, 2)
        forze.impara(3, 4, 3, 2)

    assert forze.differenza(1, 3) == pytest.approx(200)


def test_contro_altre_categorie_la_partenza_pesa_sempre_meno():
    """Due che valgono uguale si avvicinano, da qualunque distanza partano."""
    vicini, lontani = Forze({1: 1250, 2: 1200}), Forze({1: 1400, 2: 1200})
    scarti = []
    for _ in range(3):
        for _ in range(20):
            for forze in (vicini, lontani):
                forze.impara(1, 2, 3, 3)
        scarti.append(lontani.differenza(1, 2) - vicini.differenza(1, 2))

    assert 150 > scarti[0] > scarti[1] > scarti[2] > 0
    assert lontani.differenza(1, 2) < 100


def test_chi_non_ha_categoria_parte_in_mezzo():
    assert Forze({1: 1400, 2: 1200}).di(9) == 1300


@pytest.mark.parametrize(
    "differenza, triangoli, atteso",
    [
        (0, 5, 0),
        (20, 5, 0),
        (30, 5, 1),
        (100, 5, 2),
        (-100, 5, 2),
        (200, 5, 3),
        (100, 6, 2),
        (100, 3, 1),
    ],
)
def test_il_vantaggio_che_pareggia_la_partita(differenza, triangoli, atteso):
    assert vantaggio(differenza, triangoli) == atteso
