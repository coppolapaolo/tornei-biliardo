"""La traccia di un risultato cambiato vale anche senza la sua partita (ADR-102).

`match_correction` teneva solo le correzioni, e apparteneva alla partita: con
`match_id` obbligatorio, annullare l'avvio di un turno con una partita
corretta falliva, e cancellando la partita la traccia se ne sarebbe andata.
Ora tiene anche gli azzeramenti, che non hanno un punteggio nuovo, e porta con
sé gara, turno e giocatori: se la partita sparisce la riga resta.

SQLite non toglie un NOT NULL con ALTER: la tabella si ricostruisce, e le
righe esistenti prendono gara, turno e giocatori dalla loro partita. Nessuna
tabella la riferisce, quindi il `DROP` non lascia chiavi esterne appese.

Idempotente: se la colonna `kind` c'è già, è un no-op.
"""

import sqlite3

migration_name = "20261227_registro_dei_risultati"

TABELLA = "match_correction"

#: Le colonne che passano così come sono.
INVARIATE = (
    "id, match_id, corrected_by_id, previous_player1_score, "
    "previous_player2_score, previous_player3_score, previous_status, "
    "previous_detail, new_player1_score, new_player2_score, new_player3_score, "
    "new_detail, note, created_at, updated_at"
)


def _colonne(cursor: sqlite3.Cursor, tabella: str) -> set:
    return {riga[1] for riga in cursor.execute(f"PRAGMA table_info({tabella})")}


def _indici(cursor: sqlite3.Cursor) -> None:
    for colonna in ("match_id", "gara_id"):
        cursor.execute(
            f"CREATE INDEX IF NOT EXISTS ix_{TABELLA}_{colonna} "
            f"ON {TABELLA} ({colonna})"
        )


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    try:
        if "kind" in _colonne(cursor, TABELLA):
            print(f"  = {TABELLA}.kind già presente")
            _indici(cursor)
            conn.commit()
            return

        cursor.execute(f"DROP TABLE IF EXISTS {TABELLA}_nuova")
        cursor.execute(f"""
            CREATE TABLE {TABELLA}_nuova (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind VARCHAR(20) NOT NULL DEFAULT 'correzione',
                match_id INTEGER REFERENCES `match`(id) ON DELETE SET NULL,
                gara_id INTEGER REFERENCES gara(id) ON DELETE CASCADE,
                round_number INTEGER,
                player1_id INTEGER REFERENCES user(id),
                player2_id INTEGER REFERENCES user(id),
                player3_id INTEGER REFERENCES user(id),
                corrected_by_id INTEGER NOT NULL REFERENCES user(id),
                previous_player1_score INTEGER,
                previous_player2_score INTEGER,
                previous_player3_score INTEGER,
                previous_status VARCHAR(30),
                previous_detail VARCHAR(120),
                new_player1_score INTEGER,
                new_player2_score INTEGER,
                new_player3_score INTEGER,
                new_detail VARCHAR(120),
                note VARCHAR(200),
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """)
        cursor.execute(
            f"INSERT INTO {TABELLA}_nuova ({INVARIATE}) "
            f"SELECT {INVARIATE} FROM {TABELLA}"
        )
        cursor.execute(f"""
            UPDATE {TABELLA}_nuova SET
                (gara_id, round_number, player1_id, player2_id) = (
                    SELECT m.gara_id, m.round_number, m.player1_id, m.player2_id
                    FROM `match` m WHERE m.id = {TABELLA}_nuova.match_id
                ),
                player3_id = (
                    SELECT t.player3_id FROM trio_match t
                    WHERE t.match_id = {TABELLA}_nuova.match_id
                )
            """)
        cursor.execute(f"DROP TABLE {TABELLA}")
        cursor.execute(f"ALTER TABLE {TABELLA}_nuova RENAME TO {TABELLA}")
        _indici(cursor)
        conn.commit()
        print(f"  ✓ {TABELLA}: tipo, gara, turno e giocatori")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
