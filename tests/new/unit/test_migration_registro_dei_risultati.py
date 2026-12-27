"""La migration che ricostruisce `match_correction` tiene tutte le righe (ADR-103)."""

import sqlite3


def _migra(percorso: str) -> None:
    import importlib

    importlib.import_module(
        "migrations.20261227_registro_dei_risultati"
    ).upgrade_sqlite(percorso)


def _database_di_prima(percorso: str) -> None:
    import importlib

    with sqlite3.connect(percorso) as conn:
        conn.executescript("""
            CREATE TABLE user (id INTEGER PRIMARY KEY);
            CREATE TABLE gara (id INTEGER PRIMARY KEY);
            CREATE TABLE `match` (
                id INTEGER PRIMARY KEY, gara_id INTEGER, round_number INTEGER,
                player1_id INTEGER, player2_id INTEGER
            );
            CREATE TABLE trio_match (
                id INTEGER PRIMARY KEY, match_id INTEGER, player3_id INTEGER
            );
            INSERT INTO user VALUES (1), (2), (3), (9);
            INSERT INTO gara VALUES (7);
            INSERT INTO `match` VALUES (10, 7, 2, 1, 2), (11, 7, 3, 1, 2);
            INSERT INTO trio_match VALUES (1, 11, 3);
            """)
    for nome in ("20260830_correzione_risultato", "20260913_correzione_trio"):
        importlib.import_module(f"migrations.{nome}").upgrade_sqlite(percorso)
    with sqlite3.connect(percorso) as conn:
        conn.executescript("""
            INSERT INTO match_correction (
                match_id, corrected_by_id, previous_player1_score,
                previous_player2_score, new_player1_score, new_player2_score,
                note, created_at, updated_at
            ) VALUES
                (10, 9, 5, 3, 3, 5, 'invertito', '2026-12-01', '2026-12-01'),
                (11, 9, 2, 1, 1, 2, NULL, '2026-12-02', '2026-12-02');
            """)


def test_le_righe_prendono_gara_turno_e_giocatori(tmp_path):
    percorso = str(tmp_path / "prova.db")
    _database_di_prima(percorso)

    _migra(percorso)
    _migra(percorso)  # idempotente

    with sqlite3.connect(percorso) as conn:
        conn.execute("PRAGMA foreign_keys=ON")
        righe = conn.execute(
            "SELECT kind, match_id, gara_id, round_number, player1_id, player2_id, "
            "player3_id, new_player1_score, note, created_at "
            "FROM match_correction ORDER BY id"
        ).fetchall()
        assert righe == [
            ("correzione", 10, 7, 2, 1, 2, None, 3, "invertito", "2026-12-01"),
            ("correzione", 11, 7, 3, 1, 2, 3, 1, None, "2026-12-02"),
        ]
        conn.execute("DELETE FROM `match` WHERE id = 10")
        assert conn.execute(
            "SELECT match_id, gara_id FROM match_correction WHERE id = 1"
        ).fetchone() == (None, 7)


def test_a_gara_conclusa_si_ricava_dalle_date(tmp_path):
    """Vale 1 solo per ciò che è stato corretto dopo la chiusura (ADR-104)."""
    import importlib

    percorso = str(tmp_path / "prova.db")
    _database_di_prima(percorso)
    _migra(percorso)
    with sqlite3.connect(percorso) as conn:
        conn.executescript("""
            ALTER TABLE gara ADD COLUMN completed_at DATETIME;
            UPDATE gara SET completed_at = '2026-12-01 20:00:00';
            """)

    migration = importlib.import_module(
        "migrations.20261227_z_correzione_a_gara_conclusa"
    )
    migration.upgrade_sqlite(percorso)
    migration.upgrade_sqlite(percorso)  # idempotente

    with sqlite3.connect(percorso) as conn:
        assert conn.execute(
            "SELECT id, a_gara_conclusa FROM match_correction ORDER BY id"
        ).fetchall() == [(1, 0), (2, 1)]
