"""La migration dai sette interruttori ai livelli (ADR-121).

Sono scelte di privacy già fatte da persone vere: chi aveva spento un campo non
deve ritrovarselo aperto, e nessuno deve ritrovarselo aperto a chi non ha un
account.
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

from models.user.privacy_models import UserPrivacySetting
from models.user.visibilita import CAMPI

FILE = (
    Path(__file__).resolve().parents[3]
    / "migrations"
    / "20261229_livelli_di_privacy.py"
)


@pytest.fixture
def migration():
    spec = importlib.util.spec_from_file_location("livelli_di_privacy", FILE)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def db_path(tmp_path):
    """La tabella com'è in produzione, con due persone."""
    path = str(tmp_path / "prova.db")
    interruttori = ", ".join(
        f"show_{campo} BOOLEAN NOT NULL DEFAULT {int(campo == 'elo')}"
        for campo in CAMPI
    )
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE user_privacy_setting (id INTEGER PRIMARY KEY, "
            f"user_id INTEGER NOT NULL UNIQUE, {interruttori})"
        )
        conn.execute(
            "INSERT INTO user_privacy_setting (user_id, show_phone, show_elo) "
            "VALUES (1, 1, 0)"
        )
        conn.execute("INSERT INTO user_privacy_setting (user_id) VALUES (2)")
    return path


def _righe(path):
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        return {
            riga["user_id"]: dict(riga)
            for riga in conn.execute("SELECT * FROM user_privacy_setting")
        }


def _aperti(riga):
    return {
        campo: riga[f"{campo}_visibility"]
        for campo in CAMPI
        if riga[f"{campo}_visibility"] != "solo_io"
    }


def test_acceso_diventa_registrati_e_spento_solo_io(migration, db_path):
    migration.upgrade_sqlite(db_path)
    righe = _righe(db_path)
    assert _aperti(righe[1]) == {"phone": "registrati"}
    assert _aperti(righe[2]) == {"elo": "registrati"}
    assert not [colonna for colonna in righe[1] if colonna.startswith("show_")]


def test_ripetuta_non_tocca_le_scelte_nuove(migration, db_path):
    migration.upgrade_sqlite(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE user_privacy_setting SET elo_visibility = 'tutti'")
    migration.upgrade_sqlite(db_path)
    assert _aperti(_righe(db_path)[2]) == {"elo": "tutti"}


def test_se_si_interrompe_la_tabella_resta_com_era(migration, db_path, monkeypatch):
    prima = _righe(db_path)
    monkeypatch.setitem(migration.CAMPI, "inventato", "solo_io'")
    with pytest.raises(sqlite3.Error):
        migration.upgrade_sqlite(db_path)
    assert _righe(db_path) == prima


def test_senza_tabella_riesce(migration, tmp_path):
    migration.upgrade_sqlite(str(tmp_path / "vuoto.db"))


def test_migration_e_modello_dicono_gli_stessi_predefiniti(migration):
    assert migration.CAMPI == {c: r.predefinito.value for c, r in CAMPI.items()}
    colonne = set(UserPrivacySetting.__table__.columns.keys())
    assert {f"{campo}_visibility" for campo in CAMPI} <= colonne
