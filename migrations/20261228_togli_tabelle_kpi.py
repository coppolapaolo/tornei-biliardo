"""Via le tabelle dei KPI di prima: contatori, fotografie giornaliere, traguardi.

Dalla ADR-100 i KPI si calcolano dai fatti, e queste tre tabelle non le legge né
le scrive più nessuno. I fatti restano nelle loro tabelle; i contatori delle
pagine viste invece non si ricostruiscono da niente. Perciò le tabelle non vuote
si copiano prima in `kpi_rimossi.db`, accanto al database: la rimozione così si
può disfare, e chi non vuole la copia cancella un file.

Idempotente: una tabella che non c'è si salta, e una vuota si toglie senza
toccare la copia fatta prima.
"""

import sqlite3
from pathlib import Path

migration_name = "20261228_togli_tabelle_kpi"

TABELLE = ("kpi_feature_usage", "kpi_daily_snapshot", "kpi_milestone")
NOME_COPIA = "kpi_rimossi.db"


def _table_exists(cursor: sqlite3.Cursor, table: str) -> bool:
    cursor.execute(
        "SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?", (table,)
    )
    return cursor.fetchone() is not None


def _copia(cursor: sqlite3.Cursor, table: str) -> int:
    """Copia le righe della tabella nel file a parte. Ritorna quante sono."""
    righe = cursor.execute(f"SELECT COUNT(*) FROM main.{table}").fetchone()[0]
    if righe:
        cursor.execute(f"DROP TABLE IF EXISTS copia.{table}")
        cursor.execute(f"CREATE TABLE copia.{table} AS SELECT * FROM main.{table}")
    return righe


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    try:
        presenti = [t for t in TABELLE if _table_exists(cursor, t)]
        if not presenti:
            print("  ⏭️  tabelle dei vecchi KPI già assenti")
            return

        cursor.execute(
            "ATTACH DATABASE ? AS copia", (str(Path(db_path).with_name(NOME_COPIA)),)
        )
        righe = {tabella: _copia(cursor, tabella) for tabella in presenti}
        # La copia deve essere su disco prima che l'originale sparisca.
        conn.commit()

        for tabella in presenti:
            cursor.execute(f"DROP TABLE main.{tabella}")
            print(f"  ✓ {tabella} rimossa ({righe[tabella]} righe copiate)")
        conn.commit()
    finally:
        conn.close()
