"""L'handicap a triangoli per categoria (ADR-095).

Due colonne:

* `gara.handicap_type` — come funziona l'handicap della gara: «al_tavolo», che
  è quello di sempre e che l'app non calcola, oppure «triangoli»;
* `categoria.livello` — la forza della categoria, 1 la più forte. NULL finché
  il direttore non lo scrive: chi non usa l'handicap in triangoli non ne ha
  bisogno.

Il vantaggio di ogni partita sta in `match.player1_handicap` e
`match.player2_handicap`, che esistono dall'inizio e che nessuno aveva mai
scritto. Nessun backfill: il default «al_tavolo» descrive le gare di oggi. Una
tabella assente è un no-op dichiarato, non un errore.
"""

import sqlite3

migration_name = "20261224_handicap_a_triangoli"

_COLONNE = (
    ("gara", "handicap_type", "VARCHAR(20) NOT NULL DEFAULT 'al_tavolo'"),
    ("categoria", "livello", "INTEGER"),
)


def _colonne(cursor, tabella):
    return {riga[1] for riga in cursor.execute(f'PRAGMA table_info("{tabella}")')}


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        for tabella, nome, tipo in _COLONNE:
            presenti = _colonne(cursor, tabella)
            if not presenti:
                print(f"  ⏭️  tabella {tabella} assente")
                continue
            if nome in presenti:
                print(f"  ⏭️  {tabella}.{nome} già esistente")
                continue
            cursor.execute(f'ALTER TABLE "{tabella}" ADD COLUMN {nome} {tipo}')
            print(f"  ✓ Aggiunta colonna {tabella}.{nome}")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
