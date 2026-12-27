"""La storia delle modifiche vale anche per le sale (ADR-102).

* `settings_change.billiard_hall_id`: la sala di cui parla la voce, NULL per le
  voci di gare, campionati e playoff.
* La regola di sblocco `request_venue_manager` sparisce: chiunque può dire di
  gestire una sala, e nelle pagine delle funzioni restava un lucchetto su una
  porta aperta.

Idempotente.
"""

import sqlite3

migration_name = "20261228_storia_delle_sale"

FUNZIONE = "request_venue_manager"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        colonne = {r[1] for r in conn.execute("PRAGMA table_info(settings_change)")}
        if colonne and "billiard_hall_id" not in colonne:
            conn.execute(
                "ALTER TABLE settings_change ADD COLUMN billiard_hall_id INTEGER "
                "REFERENCES billiard_hall(id) ON DELETE CASCADE"
            )
        if colonne:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_settings_change_billiard_hall_id "
                "ON settings_change (billiard_hall_id)"
            )
        tabelle = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        for tabella, colonna in (
            ("user_feature_usage", "feature_code"),
            ("feature_config", "code"),
        ):
            if tabella in tabelle:
                conn.execute(f"DELETE FROM {tabella} WHERE {colonna} = ?", (FUNZIONE,))
        conn.commit()
        print("  ✓ Storia delle modifiche sulle sale")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
