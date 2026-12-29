"""Le voci del changelog stanno in un file per una, e si raccolgono intere."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.raccogli_changelog import SEZIONI, raccogli

pytestmark = pytest.mark.unit

RADICE = Path(__file__).resolve().parents[3]

CHANGELOG = """# Changelog

## [Non rilasciato]

### Aggiunto

- **Vecchia.** Era già qui.

## [1.0.0]

### Corretto

- **Di una versione uscita.**
"""


def _voce(radice: Path, dove: str, testo: str) -> None:
    file = radice / "changelog" / dove
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(testo, "utf-8")


def test_le_voci_vanno_in_cima_alla_loro_sezione(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, "utf-8")
    _voce(tmp_path, "aggiunto/b.md", "- **Seconda.** Su\n  due righe.\n")
    _voce(tmp_path, "aggiunto/a.md", "- **Prima.**\n")
    _voce(tmp_path, "corretto/c.md", "- **Riparata.**\n")

    assert raccogli(tmp_path) == 3

    atteso = CHANGELOG.replace(
        "## [Non rilasciato]\n\n### Aggiunto\n\n",
        "## [Non rilasciato]\n\n### Corretto\n\n- **Riparata.**\n\n"
        "### Aggiunto\n\n- **Prima.**\n- **Seconda.** Su\n  due righe.\n",
    )
    assert (tmp_path / "CHANGELOG.md").read_text("utf-8") == atteso
    assert not list((tmp_path / "changelog").rglob("*.md"))


def test_senza_voci_il_changelog_resta_com_e(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(CHANGELOG, "utf-8")

    assert raccogli(tmp_path) == 0
    assert (tmp_path / "CHANGELOG.md").read_text("utf-8") == CHANGELOG


def test_ogni_voce_del_repository_sta_in_una_sezione_ed_e_un_punto_elenco():
    """Fuori posto non la raccoglierebbe nessuno, e non se ne accorgerebbe
    nessuno."""
    cartella = RADICE / "changelog"
    for voce in cartella.rglob("*.md"):
        if voce == cartella / "README.md":
            continue
        assert voce.parent.parent == cartella and voce.parent.name in SEZIONI, voce
        assert voce.read_text("utf-8").startswith("- **"), voce
