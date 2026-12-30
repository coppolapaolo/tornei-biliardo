"""Tempi, errori e consegne mancate, per la pagina «Salute» (ADR-127). Idempotente."""

import sqlite3

migration_name = "20270103_salute_del_sito"

_TABELLE = {
    "tempi_del_giorno": """
        CREATE TABLE IF NOT EXISTS tempi_del_giorno (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            giorno DATE NOT NULL,
            endpoint VARCHAR(80) NOT NULL,
            richieste INTEGER NOT NULL,
            lente INTEGER NOT NULL,
            mediana FLOAT NOT NULL,
            p95 FLOAT NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_tempi_del_giorno UNIQUE (giorno, endpoint)
        )
        """,
    "errori_del_giorno": """
        CREATE TABLE IF NOT EXISTS errori_del_giorno (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            giorno DATE NOT NULL,
            stato INTEGER NOT NULL,
            endpoint VARCHAR(80) NOT NULL DEFAULT '',
            da_endpoint VARCHAR(80) NOT NULL DEFAULT '',
            volte INTEGER NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_errori_del_giorno
                UNIQUE (giorno, stato, endpoint, da_endpoint)
        )
        """,
    "mancata_consegna": """
        CREATE TABLE IF NOT EXISTS mancata_consegna (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canale VARCHAR(10) NOT NULL,
            motivo VARCHAR(80) NOT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
}


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        for nome, sql in _TABELLE.items():
            conn.execute(sql)
            print(f"  ✓ {nome}")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
