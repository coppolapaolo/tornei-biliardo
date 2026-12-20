"""La gara di chi organizza da sé e non è ancora un garante (ADR-093).

Tre colonne su `gara`:

* `attende_garanzia` — fissata all'avvio della gara: chi la organizza si è
  fatto direttore da sé e non ha ancora un voto visibile. Le sue partite non
  muovono l'ELO finché la gara non diventa definitiva;
* `garanzia_fino_al` — fissata alla conclusione: `completed_at` più i giorni
  di attesa. Passata quella data senza contestazioni la gara è definitiva da
  sola, senza scheduled task;
* `elo_definitivo_at` — quando l'ELO delle sue partite è stato davvero
  applicato. È la riga che i tre processi web si contendono con un `UPDATE …
  WHERE elo_definitivo_at IS NULL`: lo fa uno solo.

Nessun backfill: le gare di oggi sono dei direttori di oggi, e per loro il
default — non attende — è la verità. Una tabella assente è un no-op
dichiarato, non un errore: una migration che solleva non viene marcata
applicata e `auto_deploy` la ritenta ogni notte.
"""

import sqlite3

migration_name = "20261221_garanzia_della_gara"


def _colonne(cursor, tabella):
    return {riga[1] for riga in cursor.execute(f'PRAGMA table_info("{tabella}")')}


_COLONNE = (
    ("attende_garanzia", "BOOLEAN NOT NULL DEFAULT 0"),
    ("garanzia_fino_al", "DATETIME"),
    ("elo_definitivo_at", "DATETIME"),
)


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        presenti = _colonne(cursor, "gara")
        if not presenti:
            print("  ⏭️  tabella gara assente")
            return
        for nome, tipo in _COLONNE:
            if nome in presenti:
                print(f"  ⏭️  gara.{nome} già esistente")
                continue
            cursor.execute(f'ALTER TABLE "gara" ADD COLUMN {nome} {tipo}')
            print(f"  ✓ Aggiunta colonna gara.{nome}")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS ix_gara_garanzia_fino_al "
            'ON "gara" (garanzia_fino_al)'
        )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
