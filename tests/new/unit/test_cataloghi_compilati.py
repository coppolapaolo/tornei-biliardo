"""I `.mo` li compila l'app, e i `.po` sono fatti per non andare in conflitto."""

from __future__ import annotations

import os
from gettext import GNUTranslations
from pathlib import Path

import pytest

from utils.cataloghi import compila_cataloghi

pytestmark = pytest.mark.unit

RADICE = Path(__file__).resolve().parents[3]
CATALOGHI = sorted((RADICE / "translations").glob("*/LC_MESSAGES/messages.po"))

INTESTAZIONE = 'msgid ""\nmsgstr "Content-Type: text/plain; charset=utf-8\\n"\n\n'


@pytest.fixture
def po(tmp_path):
    percorso = tmp_path / "en" / "LC_MESSAGES" / "messages.po"
    percorso.parent.mkdir(parents=True)
    _scrivi(percorso, "Hello", quando=1_000)
    return percorso


def _scrivi(po: Path, saluto: str, quando: int) -> None:
    po.write_text(f'{INTESTAZIONE}msgid "Ciao"\nmsgstr "{saluto}"\n', "utf-8")
    os.utime(po, (quando, quando))


def _tradotto(po: Path) -> str:
    with po.with_suffix(".mo").open("rb") as mo:
        return GNUTranslations(mo).gettext("Ciao")


def test_un_catalogo_mai_compilato_si_compila(po, tmp_path):
    compila_cataloghi(tmp_path)

    assert _tradotto(po) == "Hello"
    assert sorted(f.name for f in po.parent.iterdir()) == [
        "messages.mo",
        "messages.po",
    ]


def test_un_po_piu_recente_si_ricompila(po, tmp_path):
    compila_cataloghi(tmp_path)
    compilato = po.with_suffix(".mo").stat().st_mtime

    _scrivi(po, "Hi", quando=int(compilato) + 10)
    compila_cataloghi(tmp_path)

    assert _tradotto(po) == "Hi"


def test_un_catalogo_in_pari_non_si_tocca(po, tmp_path):
    compila_cataloghi(tmp_path)
    mo = po.with_suffix(".mo")
    prima = mo.stat()

    compila_cataloghi(tmp_path)

    assert (mo.stat().st_ino, mo.stat().st_mtime_ns) == (
        prima.st_ino,
        prima.st_mtime_ns,
    )


def test_se_il_disco_non_si_scrive_l_app_parte_lo_stesso(po, tmp_path, monkeypatch):
    def disco_pieno(*_args, **_kwargs):
        raise OSError("No space left on device")

    monkeypatch.setattr("utils.cataloghi.tempfile.mkstemp", disco_pieno)

    compila_cataloghi(tmp_path)

    assert not po.with_suffix(".mo").exists()


@pytest.mark.parametrize("catalogo", CATALOGHI, ids=lambda c: c.parts[-3])
def test_i_cataloghi_non_portano_le_righe_del_codice(catalogo):
    """Chi li aggiorna senza `scripts/aggiorna_traduzioni.py` le rimette, e
    ogni PR torna in conflitto con le altre."""
    righe = catalogo.read_text("utf-8").splitlines()
    assert not [riga for riga in righe if riga.startswith("#:")]
