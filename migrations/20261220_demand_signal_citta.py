"""«Vorrei una gara qui» per una città dell'elenco (ADR-092, ADR-036).

Aggiunge a ``demand_signal`` la città per cui si chiede la gara
(``citta_id``, nullable) e l'indice unico ``(user_id, citta_id)``: una persona
chiede una gara per una città una volta sola. Le righe che ci sono già non
hanno la città e restano come sono: per SQLite due NULL sono diversi, quindi
l'indice non le tocca e non può fallire su dati vecchi.

Nessuna tabella nuova e nessun INSERT: ``demand_signal`` è un'entità di
``BaseModel`` e ha già ``created_at``/``updated_at``.

Idempotente: colonna e indice si aggiungono solo se mancano. Una tabella
assente (l'app non è mai partita su questo DB) è un no-op dichiarato: una
migration che solleva non viene marcata applicata e ``auto_deploy`` la ritenta
ogni notte per niente.
"""

import sqlite3

migration_name = "20261220_demand_signal_citta"


def _table_exists(cursor: sqlite3.Cursor, table: str) -> bool:
    cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
    )
    return cursor.fetchone() is not None


def _column_exists(cursor: sqlite3.Cursor, table: str, column: str) -> bool:
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        if not _table_exists(cursor, "demand_signal"):
            print("  ⏭️  tabella demand_signal assente")
            return
        if _column_exists(cursor, "demand_signal", "citta_id"):
            print("  ⏭️  demand_signal.citta_id già presente")
        else:
            cursor.execute(
                "ALTER TABLE demand_signal ADD COLUMN citta_id INTEGER "
                "REFERENCES citta(id) ON DELETE SET NULL"
            )
            print("  ✓ aggiunta colonna demand_signal.citta_id")
        cursor.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_demand_signal_user_citta "
            "ON demand_signal (user_id, citta_id)"
        )
        print("  ✓ indice unico demand_signal (user_id, citta_id)")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
