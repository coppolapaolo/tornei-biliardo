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

CARTELLA = Path(__file__).resolve().parents[3] / "migrations"


def _carica(nome):
    spec = importlib.util.spec_from_file_location(nome, CARTELLA / f"{nome}.py")
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture
def migration():
    return _carica("20261229_livelli_di_privacy")


@pytest.fixture
def db_path(tmp_path):
    """La tabella com'è in produzione, fatta dalle sue migration, e due persone."""
    path = str(tmp_path / "prova.db")
    with sqlite3.connect(path) as conn:
        for tabella in ("user", "match", "inscription", "campionato"):
            conn.execute(f"CREATE TABLE {tabella} (id INTEGER PRIMARY KEY)")
        conn.execute("INSERT INTO user (id) VALUES (1), (2), (3)")
    for nome in (
        "add_user_privacy_settings",
        "update_privacy_defaults_gdpr",
        "20260825_privacy_show_elo",
    ):
        _carica(nome).upgrade_sqlite(path)
    with sqlite3.connect(path) as conn:
        conn.execute(
            "INSERT INTO user_privacy_setting (user_id, show_phone, show_elo, "
            "created_at) VALUES (1, 1, 0, '2026-01-02 03:04:05')"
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


def test_una_riga_nuova_si_salva_e_i_vincoli_restano(migration, db_path):
    migration.upgrade_sqlite(db_path)
    assert _righe(db_path)[1]["created_at"] == "2026-01-02 03:04:05"
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("INSERT INTO user_privacy_setting (user_id) VALUES (3)")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO user_privacy_setting (user_id) VALUES (3)")
        conn.execute("DELETE FROM user WHERE id = 1")
    assert set(_righe(db_path)) == {2, 3}


def test_non_chiede_a_sqlite_di_togliere_colonne(migration):
    """``DROP COLUMN`` manca prima della 3.35, e in produzione c'era la 3.31."""
    testo = Path(migration.__file__).read_text(encoding="utf-8")
    assert "DROP COLUMN" not in testo.split('"""', 2)[2]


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
