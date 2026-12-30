"""I conteggi delle visite, dal registro degli accessi (ADR-126). Idempotente."""

import sqlite3

migration_name = "20270101_visite_del_giorno"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS visite_del_giorno (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                giorno DATE NOT NULL,
                provenienza VARCHAR(20) NOT NULL,
                endpoint VARCHAR(80) NOT NULL,
                oggetto_id INTEGER NOT NULL DEFAULT 0,
                visite INTEGER NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_visite_del_giorno
                    UNIQUE (giorno, provenienza, endpoint, oggetto_id)
            )
            """)
        conn.commit()
        print("  ✓ visite_del_giorno")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
