"""Le pagine della gara riducono la testata scorrendo sul telefono.

La pagina lo chiede caricando `testata_compatta.js`: se il caricamento sparisce
non si rompe niente, la testata torna solo a coprire un quinto dello schermo.
Il comportamento lo prova `tests/frontend/test_testata_compatta.cjs`.
"""

from pathlib import Path

import pytest

TEMPLATES = Path(__file__).resolve().parents[3] / "templates"


@pytest.mark.parametrize(
    "pagina",
    [
        "direttore/gara.html",
        "gara_detail.html",
        "gara_bracket.html",
        "match_detail.html",
    ],
)
def test_la_pagina_riduce_la_testata(pagina):
    assert "asset('js/testata_compatta.js')" in (TEMPLATES / pagina).read_text(
        encoding="utf-8"
    )
