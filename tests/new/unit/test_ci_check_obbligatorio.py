"""Il check obbligatorio della CI aspetta tutte le prove.

La protezione di `main` conosce un nome solo, `test-and-typecheck`. Da quando le
prove girano in job separati quel job le riassume, e una prova dimenticata nei
suoi `needs` potrebbe fallire senza fermare nessun merge.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.unit

WORKFLOW = Path(__file__).resolve().parents[3] / ".github" / "workflows" / "ci.yml"
OBBLIGATORI = {"test-and-typecheck", "pr-title"}


def _jobs() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def test_il_check_obbligatorio_aspetta_ogni_prova():
    jobs = _jobs()
    assert set(jobs["test-and-typecheck"]["needs"]) == set(jobs) - OBBLIGATORI


def test_il_check_obbligatorio_gira_anche_se_una_prova_fallisce():
    """Un job saltato per GitHub e' riuscito: il merge si sbloccherebbe."""
    assert _jobs()["test-and-typecheck"]["if"] == "always()"
