"""Aggiunge user.modulo_gara — il modulo della gara singola scelto (ADR-090).

Il modulo della gara singola ha due forme, Semplice e Completa, e la scelta si
ricorda **per utente**: chi la lascia su «Completa» al computer la ritrova
così sul telefono. Per questo sta sul DB e non nel browser.

Nessun backfill, ed è deliberato: NULL vuol dire «mai scelto», e allora decide
l'esperienza — chi ha già creato una gara parte dal completo, gli altri dal
semplice (`models/competition/modulo_gara.py::modulo_di_partenza`). Scrivere
oggi «completa» per i direttori esistenti darebbe lo stesso risultato, ma
toglierebbe la distinzione fra una scelta e una deduzione.

Idempotente: ALTER preceduto da PRAGMA table_info.
"""

import sqlite3

migration_name = "20261220_user_modulo_gara"


def _column_exists(cursor: sqlite3.Cursor, table: str, column: str) -> bool:
    cursor.execute(f"PRAGMA table_info({table})")
    return any(row[1] == column for row in cursor.fetchall())


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        if not _column_exists(cursor, "user", "modulo_gara"):
            cursor.execute("ALTER TABLE user ADD COLUMN modulo_gara VARCHAR(10)")
            print("  ✓ Aggiunta colonna user.modulo_gara")
        else:
            print("  ⏭️  user.modulo_gara già esistente")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
