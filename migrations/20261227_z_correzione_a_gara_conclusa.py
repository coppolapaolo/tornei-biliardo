"""`match_correction.a_gara_conclusa`: corretta quando la gara era già chiusa (ADR-104).

La pagina del campionato dice quali correzioni hanno cambiato una classifica
già definitiva. Sulle righe esistenti si ricava dalle date, dove la gara ha
scritto quando si è conclusa.

Idempotente: se la colonna c'è già, è un no-op.
"""

import sqlite3

migration_name = "20261227_z_correzione_a_gara_conclusa"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    try:
        colonne = {
            riga[1] for riga in cursor.execute("PRAGMA table_info(match_correction)")
        }
        if "a_gara_conclusa" in colonne:
            print("  = match_correction.a_gara_conclusa già presente")
            return
        cursor.execute(
            "ALTER TABLE match_correction "
            "ADD COLUMN a_gara_conclusa BOOLEAN NOT NULL DEFAULT 0"
        )
        cursor.execute("""
            UPDATE match_correction SET a_gara_conclusa = 1
            WHERE created_at > (
                SELECT g.completed_at FROM gara g WHERE g.id = match_correction.gara_id
            )
            """)
        conn.commit()
        print("  ✓ match_correction.a_gara_conclusa")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
