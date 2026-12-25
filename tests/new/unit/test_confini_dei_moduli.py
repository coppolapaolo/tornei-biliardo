"""Il dominio non conosce le route (ADR-057, emendamento del 2026-12-25).

Un import dentro una funzione non dà errore all'avvio, e per questo i servizi
che chiamavano le route sono passati inosservati a lungo.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parents[3]

#: Chi importa ancora dalle route. Si può solo accorciare.
DA_SCIOGLIERE = {"models/preset/payload.py"}


def _importa_dalle_route(file: Path) -> bool:
    for nodo in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            moduli = [alias.name for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0:
            moduli = [nodo.module or ""]
        else:
            continue
        if any(modulo.split(".")[0] == "routes" for modulo in moduli):
            return True
    return False


@pytest.mark.unit
def test_models_e_utils_non_importano_le_route():
    colpevoli = {
        file.relative_to(RADICE).as_posix()
        for cartella in ("models", "utils")
        for file in (RADICE / cartella).rglob("*.py")
        if _importa_dalle_route(file)
    }
    assert colpevoli == DA_SCIOGLIERE
