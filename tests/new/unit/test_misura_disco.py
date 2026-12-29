"""Lo script che misura il disco gira sul database vero: non deve scriverci."""

from __future__ import annotations

import hashlib
import sqlite3

import pytest

from scripts import misura_disco

pytestmark = pytest.mark.unit


@pytest.fixture
def database(tmp_path, monkeypatch):
    percorso = tmp_path / "app.db"
    connessione = sqlite3.connect(percorso)
    connessione.execute("CREATE TABLE gara (id INTEGER PRIMARY KEY)")
    connessione.commit()
    connessione.close()
    monkeypatch.setattr("sys.argv", ["misura_disco.py", "--database", str(percorso)])
    return percorso


def test_misura_e_non_tocca_il_database(database, capsys):
    prima = hashlib.sha256(database.read_bytes()).hexdigest()

    assert misura_disco.main() == 0

    assert hashlib.sha256(database.read_bytes()).hexdigest() == prima
    assert [f.name for f in database.parent.iterdir()] == ["app.db"]
    assert "Una pagina da 130 query" in capsys.readouterr().out


def test_la_connessione_e_in_sola_lettura(database):
    connessione = misura_disco._apri(database)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        connessione.execute("INSERT INTO gara DEFAULT VALUES")
    connessione.close()


def test_senza_database_lo_dice(database, capsys):
    database.unlink()

    assert misura_disco.main() == 1
    assert "Nessun database" in capsys.readouterr().err
    assert not database.exists()
