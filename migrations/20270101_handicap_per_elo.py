"""L'handicap in triangoli per ELO (ADR-131).

`gara.handicap_points_per_level`: quanti punti di ELO vale un livello di
categoria. NULL = il valore dell'app. Nessun backfill: le gare di oggi non usano
questo handicap.

`match.handicap_type`: il tipo di handicap con cui è nata la partita. NULL sulle
partite di prima: il tipo di allora non è scritto da nessuna parte.

Una tabella assente è un no-op dichiarato, non un errore.
"""

import sqlite3

migration_name = "20270101_handicap_per_elo"

COLONNE = (
    ("gara", "handicap_points_per_level", "INTEGER"),
    ("match", "handicap_type", "VARCHAR(20)"),
)


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        for tabella, colonna, tipo in COLONNE:
            presenti = {
                riga[1] for riga in conn.execute(f"PRAGMA table_info({tabella})")
            }
            if not presenti:
                print(f"  ⏭️  tabella {tabella} assente")
            elif colonna in presenti:
                print(f"  ⏭️  {tabella}.{colonna} già esistente")
            else:
                conn.execute(f"ALTER TABLE {tabella} ADD COLUMN {colonna} {tipo}")
                conn.commit()
                print(f"  ✓ Aggiunta colonna {tabella}.{colonna}")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
