"""Il disegno da vicino: nessuna bilia resta fuori, e le foto non si toccano."""

import json

import pytest

from models.challenge.inquadratura import BORDO, PANNO, da_vicino, intero


def _scena(*voci, **altro):
    return json.dumps({"v": 4, "orient": "h", "items": list(voci), **altro})


def _bilia(x, y):
    return {"type": "ball", "ball": "1", "x": x, "y": y}


def _vista(q, larga=800 + 2 * BORDO, sinistra=-BORDO, cima=-BORDO):
    """La finestra in unità di tavolo, ricavata dalle percentuali del CSS."""
    w = larga / q.larghezza * 100
    h = w / q.rapporto
    x = sinistra - q.sinistra / 100 * w
    y = cima - q.alto / 100 * h
    return x, y, x + w, y + h


def _contiene(vista, x, y):
    return vista[0] <= x <= vista[2] and vista[1] <= y <= vista[3]


@pytest.mark.parametrize(
    "bilie",
    [
        [(51, 199), (101, 199), (151, 199), (200, 199), (101, 273)],
        [(763, 299), (600, 200)],
        [(400, 200)],
        [(20, 380), (300, 350)],
    ],
)
def test_ogni_bilia_e_dentro_e_piu_vicina(bilie):
    q = da_vicino(_scena(*[_bilia(*b) for b in bilie]))
    assert q is not None
    assert q.larghezza > 130
    vista = _vista(q)
    assert all(_contiene(vista, *b) for b in bilie)


def test_la_sponda_vicina_si_vede():
    q = da_vicino(_scena(_bilia(100, 100), _bilia(200, 150)))
    vista = _vista(q)
    assert vista[0] == pytest.approx(-BORDO, abs=0.5)
    assert vista[1] == pytest.approx(-BORDO, abs=0.5)


def test_da_sponda_a_sponda_si_vede_il_tavolo_intero():
    lontane = [_bilia(20, 20), _bilia(780, 380)]
    assert da_vicino(_scena(*lontane)).larghezza == pytest.approx(100, abs=1)
    # Nel riquadro più alto tutto il tavolo non ci sta: si mostra intero.
    assert da_vicino(_scena(*lontane), PANNO) is None


def test_bersagli_tracciati_e_mire_contano_come_le_bilie():
    q = da_vicino(
        _scena(
            {"type": "target", "x": 300, "y": 200, "step": 50, "values": [3, 2, 1]},
            {"type": "path", "points": [{"x": 200, "y": 200}, {"x": 480, "y": 60}]},
            {"type": "shot", "cueId": "a", "aim": {"x": 520, "y": 210}},
        )
    )
    vista = _vista(q)
    for punto in [(150, 200), (450, 200), (300, 50), (300, 350), (480, 60), (520, 210)]:
        assert _contiene(vista, *punto)


def test_in_verticale_il_tavolo_e_girato():
    q = da_vicino(_scena(_bilia(400, 100), orient="v"))
    vista = _vista(q, larga=400 + 2 * BORDO, sinistra=-400 - BORDO)
    assert _contiene(vista, -100, 400)


def test_il_ritaglio_dell_autore_e_il_limite():
    cornice = {"x": 100, "y": 50, "w": 600, "h": 340}
    q = da_vicino(_scena(_bilia(150, 100), frame=cornice))
    vista = _vista(q, larga=600, sinistra=100, cima=50)
    assert vista[0] >= 99.5 and vista[1] >= 49.5
    assert _contiene(vista, 150, 100)
    assert intero(_scena(_bilia(150, 100), frame=cornice)).rapporto == pytest.approx(
        600 / 340
    )


@pytest.mark.parametrize("scena", [None, "", "non json", "[]", '{"v":4}', _scena()])
def test_senza_un_disegno_si_mostra_l_immagine_intera(scena):
    assert da_vicino(scena) is None


def test_le_voci_storte_si_saltano():
    storte = [None, 3, {"x": "a", "y": 2}, {"points": 5}, {"points": [None]}]
    assert da_vicino(_scena(*storte)) is None
    assert da_vicino(_scena(*storte, _bilia(400, 200))) is not None
