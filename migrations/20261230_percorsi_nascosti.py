"""`user.percorsi_nascosti`: i percorsi di scoperta che non interessano (ADR-107).

È l'unica cosa che i percorsi salvano: le tappe si leggono dai fatti.
Idempotente.
"""

import sqlite3

migration_name = "20261230_percorsi_nascosti"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        colonne = {riga[1] for riga in conn.execute("PRAGMA table_info(user)")}
        if not colonne or "percorsi_nascosti" in colonne:
            print("  ⏭️  niente da aggiungere a user")
            return
        conn.execute("ALTER TABLE user ADD COLUMN percorsi_nascosti VARCHAR(100)")
        conn.commit()
        print("  ✓ aggiunta colonna user.percorsi_nascosti")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
