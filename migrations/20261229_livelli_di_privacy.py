"""Da acceso/spento a un livello per ogni campo della privacy (ADR-121).

Le sette colonne ``show_*`` diventano ``*_visibility``, con dentro un cerchio di
`models/user/visibilita.py`:

- spento → ``solo_io``: nessun altro, come prima;
- acceso → ``registrati``. Non ``tutti``: quando la persona ha acceso il campo
  il profilo lo apriva solo chi aveva un account.

Chi non ha una riga non ha scelto niente, e per lui valgono i predefiniti del
codice.

La tabella si **ricostruisce** invece di togliere le colonne con ``DROP
COLUMN``, che esiste solo da SQLite 3.35: in produzione è stata vista la 3.31.1
(ADR-049). E lasciarle lì non si può: sono ``NOT NULL``, e dove la tabella l'ha
creata il modello non hanno un default, quindi ogni riga nuova fallirebbe.

Tutto in una transazione sola: se si interrompe, la tabella resta com'era.
Idempotente: senza colonne ``show_*`` e con tutte quelle nuove non fa niente.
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


def _livello(campo: str, predefinito: str, colonne: set[str]) -> str:
    """L'espressione SQL che dà il livello di un campo dalla tabella vecchia."""
    if f"show_{campo}" in colonne:
        return f"CASE WHEN show_{campo} THEN 'registrati' ELSE 'solo_io' END"
    if f"{campo}_visibility" in colonne:
        return f"{campo}_visibility"
    return f"'{predefinito}'"


def _momento(colonna: str, colonne: set[str]) -> str:
    if colonna in colonne:
        return f"COALESCE({colonna}, CURRENT_TIMESTAMP)"
    return "CURRENT_TIMESTAMP"


def _ricostruisci(conn: sqlite3.Connection, colonne: set[str]) -> None:
    nuova = f"{TABELLA}_new"
    livelli = ", ".join(
        f"{campo}_visibility VARCHAR(20) NOT NULL DEFAULT '{predefinito}'"
        for campo, predefinito in CAMPI.items()
    )
    valori = ", ".join(
        _livello(campo, predefinito, colonne) for campo, predefinito in CAMPI.items()
    )
    conn.execute(f"DROP TABLE IF EXISTS {nuova}")
    conn.execute(f"""
        CREATE TABLE {nuova} (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            {livelli},
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user(id) ON DELETE CASCADE
        )
        """)
    conn.execute(f"""
        INSERT INTO {nuova}
            (id, user_id, {", ".join(f"{campo}_visibility" for campo in CAMPI)},
             created_at, updated_at)
        SELECT id, user_id, {valori},
               {_momento("created_at", colonne)}, {_momento("updated_at", colonne)}
        FROM {TABELLA}
        """)
    conn.execute(f"DROP TABLE {TABELLA}")
    conn.execute(f"ALTER TABLE {nuova} RENAME TO {TABELLA}")


def _da_convertire(colonne: set[str]) -> bool:
    return any(
        f"show_{campo}" in colonne or f"{campo}_visibility" not in colonne
        for campo in CAMPI
    )


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    # In autocommit le transazioni le apre solo il BEGIN qui sotto.
    conn = sqlite3.connect(db_path, isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            colonne = _colonne(conn)
            if not colonne:
                print(f"  ⏭️  {TABELLA} non esiste: niente da fare")
            elif not _da_convertire(colonne):
                print(f"  ⏭️  {TABELLA} ha già i livelli")
            else:
                _ricostruisci(conn, colonne)
                print(f"  ✓ {TABELLA}: livelli al posto degli interruttori")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
