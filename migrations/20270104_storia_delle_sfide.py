"""La storia delle modifiche vale anche per le sfide individuali (ADR-075).

`settings_change.individual_match_id`: la sfida di cui parla la voce, NULL per
tutte le altre. Idempotente.
"""

import sqlite3

migration_name = "20270104_storia_delle_sfide"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        colonne = {r[1] for r in conn.execute("PRAGMA table_info(settings_change)")}
        if colonne and "individual_match_id" not in colonne:
            conn.execute(
                "ALTER TABLE settings_change ADD COLUMN individual_match_id INTEGER "
                "REFERENCES individual_match(id) ON DELETE CASCADE"
            )
        if colonne:
            conn.execute(
                "CREATE INDEX IF NOT EXISTS ix_settings_change_individual_match_id "
                "ON settings_change (individual_match_id)"
            )
        conn.commit()
        print("  ✓ Storia delle modifiche sulle sfide")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
