"""La scheda preparata per una seduta sola (ADR-113).

`training_sheet.is_one_off`: quelle che ci sono già sono tutte schede tenute,
quindi il valore predefinito è falso. Idempotente.
"""

import sqlite3

migration_name = "20270102_scheda_preparata"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        colonne = {
            riga[1] for riga in conn.execute("PRAGMA table_info(training_sheet)")
        }
        if not colonne:
            print("  · training_sheet non c'è: niente da fare")
            return
        if "is_one_off" not in colonne:
            conn.execute(
                "ALTER TABLE training_sheet "
                "ADD COLUMN is_one_off BOOLEAN NOT NULL DEFAULT 0"
            )
        conn.commit()
        print("  ✓ training_sheet.is_one_off")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
