"""L'amicizia fra due giocatori (ADR-122).

Una tabella nuova, nessuna colonna toccata. L'indice unico è **senza verso**:
due persone che si chiedono l'amicizia a vicenda stanno su una riga sola.

Idempotente: CREATE TABLE/INDEX IF NOT EXISTS.
"""

import sqlite3

migration_name = "20261230_amicizia"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS amicizia (
                id INTEGER NOT NULL PRIMARY KEY,
                richiedente_id INTEGER NOT NULL REFERENCES user(id),
                destinatario_id INTEGER NOT NULL REFERENCES user(id),
                stato VARCHAR(12) NOT NULL,
                risposta_il DATETIME,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                CONSTRAINT ck_amicizia_due_persone
                    CHECK (richiedente_id != destinatario_id)
            )
            """)
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_amicizia_coppia ON amicizia "
            "(min(richiedente_id, destinatario_id), "
            "max(richiedente_id, destinatario_id))"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_amicizia_destinatario_id "
            "ON amicizia (destinatario_id)"
        )
        conn.commit()
        print("  ✓ amicizia")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
