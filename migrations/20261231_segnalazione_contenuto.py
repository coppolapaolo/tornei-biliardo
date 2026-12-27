"""«Segnala» su sale, gare, esercizi e nomi (ADR-109).

`segnalazione_contenuto` è la tabella delle segnalazioni; `user.nome_nascosto`
tiene il nome vero finché quello mostrato è «Giocatore» con un numero.
Idempotente.
"""

import sqlite3

migration_name = "20261231_segnalazione_contenuto"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS segnalazione_contenuto (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tipo VARCHAR(20) NOT NULL,
                contenuto_id INTEGER NOT NULL,
                user_id INTEGER REFERENCES user(id) ON DELETE CASCADE,
                motivo VARCHAR(20) NOT NULL,
                testo TEXT,
                chiusa_at DATETIME,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_segnalazione_persona_contenuto
                    UNIQUE (tipo, contenuto_id, user_id)
            )
            """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_segnalazione_contenuto_user_id "
            "ON segnalazione_contenuto (user_id)"
        )
        colonne = {riga[1] for riga in conn.execute("PRAGMA table_info(user)")}
        if colonne and "nome_nascosto" not in colonne:
            conn.execute("ALTER TABLE user ADD COLUMN nome_nascosto VARCHAR(80)")
        conn.commit()
        print("  ✓ segnalazione_contenuto e user.nome_nascosto")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
