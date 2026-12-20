"""Le città offline e la zona di chi guarda (ADR-088).

1. Crea la tabella `citta` (con `created_at`/`updated_at`, come ogni entità di
   `BaseModel`) e la riempie da `data/geonames/citta_it.tsv`: i comuni italiani
   di GeoNames, licenza CC BY 4.0. Le righe si aggiornano per `id` (il
   geonameid), quindi rilanciata non duplica niente e, se il file è stato
   rigenerato, porta le correzioni.
2. Aggiunge a `user` la città scelta dall'elenco (`home_city_id`) e il raggio
   della zona (`home_radius_km`). Nessun backfill: chi aveva scritto la città a
   mano la tiene com'è, e la zona la ritrova per nome.

Le date di `created_at`/`updated_at` si scrivono nell'INSERT, senza contare
sul DEFAULT della tabella: se l'app parte col codice nuovo prima della
migration, `db.create_all()` crea `citta` dal modello, cioè con le due colonne
NOT NULL e senza DEFAULT in SQL, e il `CREATE TABLE IF NOT EXISTS` qui sotto
non la tocca più.

Un file assente o una tabella `user` assente sono un no-op dichiarato, non un
errore: una migration che solleva non viene marcata applicata e `auto_deploy`
la ritenta ogni notte per niente.
"""

import csv
import sqlite3
from pathlib import Path

migration_name = "20261220_citta_e_zona"

FILE_CITTA = (
    Path(__file__).resolve().parent.parent / "data" / "geonames" / "citta_it.tsv"
)

CREA_CITTA = """
CREATE TABLE IF NOT EXISTS citta (
    id INTEGER PRIMARY KEY,
    nome VARCHAR(120) NOT NULL,
    chiave VARCHAR(120) NOT NULL,
    provincia VARCHAR(3),
    regione VARCHAR(60),
    paese VARCHAR(2) NOT NULL DEFAULT 'IT',
    latitude FLOAT NOT NULL,
    longitude FLOAT NOT NULL,
    popolazione INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

UPSERT = """
INSERT INTO citta (id, nome, chiave, provincia, regione, paese,
                   latitude, longitude, popolazione, created_at, updated_at)
VALUES (?, ?, ?, ?, ?, 'IT', ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
ON CONFLICT(id) DO UPDATE SET
    nome = excluded.nome,
    chiave = excluded.chiave,
    provincia = excluded.provincia,
    regione = excluded.regione,
    latitude = excluded.latitude,
    longitude = excluded.longitude,
    popolazione = excluded.popolazione,
    updated_at = CURRENT_TIMESTAMP
WHERE citta.nome IS NOT excluded.nome
   OR citta.chiave IS NOT excluded.chiave
   OR citta.provincia IS NOT excluded.provincia
   OR citta.regione IS NOT excluded.regione
   OR citta.latitude IS NOT excluded.latitude
   OR citta.longitude IS NOT excluded.longitude
   OR citta.popolazione IS NOT excluded.popolazione
"""

COLONNE_USER = (
    ("home_city_id", "INTEGER REFERENCES citta(id)"),
    ("home_radius_km", "INTEGER"),
)


def _colonne(cursor, tabella):
    return {riga[1] for riga in cursor.execute(f'PRAGMA table_info("{tabella}")')}


def carica_citta(cursor, percorso: Path = FILE_CITTA) -> int:
    """Carica (o aggiorna) le città dal file. Ritorna quante righe ha letto."""
    with percorso.open(encoding="utf-8", newline="") as f:
        lettore = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        righe = [
            (
                int(r["id"]),
                r["nome"],
                r["chiave"],
                r["provincia"] or None,
                r["regione"] or None,
                float(r["latitudine"]),
                float(r["longitudine"]),
                int(r["popolazione"] or 0),
            )
            for r in lettore
        ]
    cursor.executemany(UPSERT, righe)
    return len(righe)


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(CREA_CITTA)
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_citta_chiave ON citta (chiave)")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS ix_citta_lat_lng ON citta (latitude, longitude)"
        )
        if FILE_CITTA.exists():
            lette = carica_citta(cursor)
            print(f"  ✓ città caricate o aggiornate: {lette}")
        else:
            print(f"  ⏭️  {FILE_CITTA} assente: tabella citta vuota")

        presenti = _colonne(cursor, "user")
        if not presenti:
            print("  ⏭️  tabella user assente")
        for colonna, tipo in COLONNE_USER:
            if not presenti:
                break
            if colonna in presenti:
                print(f"  ⏭️  user.{colonna} già esistente")
                continue
            cursor.execute(f'ALTER TABLE "user" ADD COLUMN {colonna} {tipo}')
            print(f"  ✓ Aggiunta colonna user.{colonna}")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
