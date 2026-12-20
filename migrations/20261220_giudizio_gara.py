"""Il giudizio dopo la gara (ADR-091): tre tabelle e `gara.completed_at`.

Una riga per giocatore e per gara: un voto da 1 a 5 con le etichette scelte,
oppure «la gara non si è giocata». Unicità e forma stanno nello schema
(`uq_giudizio_gara_user`, `ck_giudizio_gara_forma`), non in un `if`.
`gara_contesa` ricorda, una riga per gara, che l'avviso di contesa agli
amministratori è già partito. `gara.completed_at` registra quando una gara
si conclude, e `giudizio_attivazione` quando il giudizio è arrivato su questo
database: si giudicano solo le gare concluse da quel momento (ADR-091).

Il voto di chi organizza e il conto delle gare non disputate **non** hanno
colonne: si calcolano (`models/giudizio/service.py`).

Idempotente: CREATE TABLE/INDEX IF NOT EXISTS. La tabella nasce con
`created_at` e `updated_at`, che `BaseModel` pretende (incidente `categoria`,
2026-08-19).
"""

import os
import sqlite3
import sys
from datetime import datetime, timezone

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

migration_name = "20261220_giudizio_gara"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS giudizio_gara (
            id INTEGER NOT NULL PRIMARY KEY,
            gara_id INTEGER NOT NULL REFERENCES gara(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
            voto INTEGER,
            non_giocata BOOLEAN NOT NULL DEFAULT 0,
            etichette_json TEXT NOT NULL DEFAULT '[]',
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            CONSTRAINT uq_giudizio_gara_user UNIQUE (gara_id, user_id),
            CONSTRAINT ck_giudizio_gara_forma CHECK (
                (non_giocata = 0 AND voto IS NOT NULL AND voto BETWEEN 1 AND 5)
                OR (non_giocata = 1 AND voto IS NULL)
            )
        )
        """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS ix_giudizio_gara_gara_id "
        "ON giudizio_gara (gara_id)"
    )
    print("  ✓ Tabella giudizio_gara")

    # L'avviso di contesa già mandato: una riga per gara (ADR-091).
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS gara_contesa (
            id INTEGER NOT NULL PRIMARY KEY,
            gara_id INTEGER NOT NULL UNIQUE
                REFERENCES gara(id) ON DELETE CASCADE,
            avvisata_at DATETIME NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """)
    print("  ✓ Tabella gara_contesa")

    # Quando la gara è stata conclusa: NULL per le gare già concluse, il cui
    # momento non si sa, e che quindi contano come concluse prima.
    tabelle = {r[0] for r in cursor.execute("SELECT name FROM sqlite_master")}
    if "gara" in tabelle:
        colonne = {r[1] for r in cursor.execute("PRAGMA table_info(gara)")}
        if "completed_at" not in colonne:
            cursor.execute("ALTER TABLE gara ADD COLUMN completed_at DATETIME")
        print("  ✓ Colonna gara.completed_at")

    # Il momento in cui il giudizio arriva su questo database: si giudicano
    # solo le gare concluse da qui in poi. Una riga sola, scritta la prima
    # volta: rieseguire la migration non sposta la data.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS giudizio_attivazione (
            id INTEGER NOT NULL PRIMARY KEY,
            attivato_at DATETIME NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """)
    adesso = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")
    cursor.execute(
        "INSERT OR IGNORE INTO giudizio_attivazione "
        "(id, attivato_at, created_at, updated_at) VALUES (1, ?, ?, ?)",
        (adesso, adesso, adesso),
    )
    print("  ✓ Giudizio attivo per le gare concluse da ora")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
