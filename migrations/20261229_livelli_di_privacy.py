"""Da acceso/spento a un livello per ogni campo della privacy (ADR-121).

Le sette colonne ``show_*`` diventano ``*_visibility``, con dentro un cerchio di
`models/user/visibilita.py`:

- spento → ``solo_io``: nessun altro, come prima;
- acceso → ``registrati``. Non ``tutti``: quando la persona ha acceso il campo
  il profilo lo apriva solo chi aveva un account.

Chi non ha una riga non ha scelto niente, e per lui valgono i predefiniti del
codice. Tutto in una transazione sola: se si interrompe, la tabella resta
com'era. Idempotente: ogni colonna vecchia che manca è già stata convertita.
"""

import sqlite3

migration_name = "20261229_livelli_di_privacy"

TABELLA = "user_privacy_setting"

#: Ogni campo col suo livello predefinito.
CAMPI = {
    "email": "solo_io",
    "phone": "solo_io",
    "statistics": "solo_io",
    "recent_matches": "solo_io",
    "classifications": "solo_io",
    "elo": "registrati",
    "challenge_stats": "solo_io",
}


def _colonne(conn: sqlite3.Connection) -> set[str]:
    return {riga[1] for riga in conn.execute(f"PRAGMA table_info({TABELLA})")}


def _converti(conn: sqlite3.Connection, campo: str, predefinito: str) -> None:
    vecchia, nuova = f"show_{campo}", f"{campo}_visibility"
    colonne = _colonne(conn)
    if nuova not in colonne:
        conn.execute(
            f"ALTER TABLE {TABELLA} ADD COLUMN {nuova} "
            f"VARCHAR(20) NOT NULL DEFAULT '{predefinito}'"
        )
    if vecchia in colonne:
        conn.execute(
            f"UPDATE {TABELLA} SET {nuova} = "
            f"CASE WHEN {vecchia} THEN 'registrati' ELSE 'solo_io' END"
        )
        conn.execute(f"ALTER TABLE {TABELLA} DROP COLUMN {vecchia}")


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    # In autocommit le transazioni le apre solo il BEGIN qui sotto.
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        if not _colonne(conn):
            print(f"  ⏭️  {TABELLA} non esiste: niente da fare")
            return
        conn.execute("BEGIN IMMEDIATE")
        try:
            for campo, predefinito in CAMPI.items():
                _converti(conn, campo, predefinito)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        righe = conn.execute(f"SELECT COUNT(*) FROM {TABELLA}").fetchone()[0]
        print(f"  ✓ {TABELLA}: livelli al posto degli interruttori ({righe} righe)")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
