"""Su quale asse si gira il panno quando il disegno va allo specchio (#539)."""

import json

import pytest

from models.challenge.diagram import mirror_axis

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "scena, asse",
    [
        (json.dumps({"v": 4, "orient": "h", "items": []}), "x"),
        (json.dumps({"v": 4, "items": []}), "x"),
        # In verticale la figura è il tavolo ruotato di un quarto: la sua destra
        # è un capo della larghezza.
        (json.dumps({"v": 4, "orient": "v", "items": []}), "y"),
        (None, "x"),
        ("non è una scena", "x"),
    ],
)
def test_l_asse_segue_l_orientamento_del_disegno(scena, asse):
    assert mirror_axis(scena) == asse
