"""Gli interventi dell'amministratore (ADR-100): tabella `intervento_admin`.

Che cosa è stato fatto, quando e da quale amministratore; mai a chi. Nessun
backfill: del passato non c'è traccia, e la pagina dice da quando si contano.

Idempotente: CREATE TABLE/INDEX IF NOT EXISTS.
"""

import sqlite3

migration_name = "20261227_intervento_admin"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS intervento_admin (
                id INTEGER NOT NULL PRIMARY KEY,
                endpoint VARCHAR(100) NOT NULL,
                admin_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """)
        for colonna in ("created_at", "admin_id"):
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS ix_intervento_admin_{colonna} "
                f"ON intervento_admin ({colonna})"
            )
        conn.commit()
        print("  ✓ Tabella intervento_admin")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
