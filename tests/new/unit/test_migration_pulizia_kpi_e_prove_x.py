"""Le due migration del 2026-12-28 che chiudono ADR-100 e ADR-004.

Una toglie le tabelle dei vecchi KPI, dopo averne copiato il contenuto; l'altra
dà il ponte alle prove della X che ne fossero rimaste senza.
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path
from types import ModuleType

import pytest

MIGRAZIONI = Path(__file__).resolve().parents[3] / "migrations"


def _carica(nome: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(nome, MIGRAZIONI / f"{nome}.py")
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _leggi(percorso: Path, sql: str) -> list:
    conn = sqlite3.connect(percorso)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _esegui(percorso: Path, script: str) -> None:
    conn = sqlite3.connect(percorso)
    conn.executescript(script)
    conn.close()


class TestTogliTabelleKpi:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        percorso = tmp_path / "app.db"
        _esegui(
            percorso,
            """
            CREATE TABLE user (id INTEGER PRIMARY KEY);
            CREATE TABLE kpi_feature_usage (id INTEGER PRIMARY KEY, usage_count INT);
            CREATE TABLE kpi_daily_snapshot (id INTEGER PRIMARY KEY);
            CREATE TABLE kpi_milestone (id INTEGER PRIMARY KEY, milestone_value INT);
            INSERT INTO user VALUES (1);
            INSERT INTO kpi_feature_usage VALUES (1, 42);
            INSERT INTO kpi_milestone VALUES (1, 100);
            """,
        )
        return percorso

    def test_le_tabelle_spariscono_e_il_contenuto_resta_nella_copia(self, db_path):
        _carica("20261228_togli_tabelle_kpi").upgrade_sqlite(str(db_path))

        tabelle = _leggi(db_path, "SELECT name FROM sqlite_master WHERE type='table'")
        assert tabelle == [("user",)]
        copia = db_path.with_name("kpi_rimossi.db")
        assert _leggi(copia, "SELECT * FROM kpi_feature_usage") == [(1, 42)]
        assert _leggi(copia, "SELECT * FROM kpi_milestone") == [(1, 100)]

    def test_rieseguita_non_tocca_la_copia(self, db_path):
        migration = _carica("20261228_togli_tabelle_kpi")
        migration.upgrade_sqlite(str(db_path))
        # Una tabella ricreata vuota si toglie, senza svuotare la copia.
        _esegui(db_path, "CREATE TABLE kpi_feature_usage (id INTEGER, usage_count INT)")
        migration.upgrade_sqlite(str(db_path))
        migration.upgrade_sqlite(str(db_path))

        assert _leggi(
            db_path.with_name("kpi_rimossi.db"), "SELECT * FROM kpi_feature_usage"
        ) == [(1, 42)]


class TestPontePerLeProveDellaX:
    @pytest.fixture
    def db_path(self, tmp_path: Path) -> Path:
        percorso = tmp_path / "app.db"
        _esegui(
            percorso,
            """
            CREATE TABLE match (
                id INTEGER PRIMARY KEY, gara_id INT, round_number INT,
                player1_id INT, is_bye BOOLEAN
            );
            CREATE TABLE challenge_attempt (
                id INTEGER PRIMARY KEY, user_id INT, completed BOOLEAN,
                attempted_at DATETIME, gara_id INT, round_number INT
            );
            CREATE TABLE gara_bye_challenge (
                id INTEGER PRIMARY KEY, gara_id INT NOT NULL,
                challenge_attempt_id INT, round_number INT NOT NULL,
                user_id INT NOT NULL, match_id INT, is_completed BOOLEAN NOT NULL,
                completed_at DATETIME, created_at DATETIME, updated_at DATETIME,
                validated_at DATETIME, UNIQUE (gara_id, user_id, round_number)
            );
            INSERT INTO match VALUES (70, 5, 2, 9, 1);
            INSERT INTO challenge_attempt VALUES
                (1, 8, 1, '2026-01-01', 5, 1),     -- ha già il ponte
                (2, 9, 1, '2026-01-02', 5, 2),     -- senza ponte
                (3, 8, 1, '2026-01-03', NULL, NULL), -- allenamento
                (4, 8, 1, '2026-01-04', 5, 1);     -- turno già occupato
            INSERT INTO gara_bye_challenge
                (id, gara_id, challenge_attempt_id, round_number, user_id, is_completed)
                VALUES (1, 5, 1, 1, 8, 1);
            """,
        )
        return percorso

    def test_solo_la_prova_senza_ponte_lo_riceve(self, db_path):
        migration = _carica("20261228_ponte_per_le_prove_della_x")
        migration.upgrade_sqlite(str(db_path))
        migration.upgrade_sqlite(str(db_path))

        assert _leggi(
            db_path,
            "SELECT challenge_attempt_id, gara_id, round_number, user_id, match_id, "
            "is_completed, validated_at FROM gara_bye_challenge ORDER BY id",
        ) == [(1, 5, 1, 8, None, 1, None), (2, 5, 2, 9, 70, 1, None)]

    def test_senza_le_colonne_vecchie_non_fa_niente(self, tmp_path):
        percorso = tmp_path / "nuovo.db"
        _esegui(percorso, "CREATE TABLE challenge_attempt (id INTEGER PRIMARY KEY)")
        _carica("20261228_ponte_per_le_prove_della_x").upgrade_sqlite(str(percorso))
