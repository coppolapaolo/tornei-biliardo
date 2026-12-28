"""La chiave che il browser dà a ogni prova (ADR-110).

`challenge_attempt.client_key`, unica: una prova rispedita perché la risposta
si era persa non si registra due volte. Le prove già scritte restano senza.
Idempotente.
"""

import sqlite3

migration_name = "20270101_chiave_della_prova"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        colonne = {
            riga[1] for riga in conn.execute("PRAGMA table_info(challenge_attempt)")
        }
        if not colonne:
            print("  · challenge_attempt non c'è: niente da fare")
            return
        if "client_key" not in colonne:
            conn.execute(
                "ALTER TABLE challenge_attempt ADD COLUMN client_key VARCHAR(36)"
            )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_challenge_attempt_client_key "
            "ON challenge_attempt (client_key)"
        )
        conn.commit()
        print("  ✓ challenge_attempt.client_key")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
