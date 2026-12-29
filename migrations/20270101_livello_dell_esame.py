"""Un esame può essere un gradino di una scala (ADR-119).

`exam.level` è facoltativo: gli esami che ci sono restano senza livello, e nella
pagina stanno sotto la scala. Idempotente.
"""

import sqlite3

migration_name = "20270101_livello_dell_esame"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        colonne = {riga[1] for riga in conn.execute("PRAGMA table_info(exam)")}
        if colonne and "level" not in colonne:
            conn.execute("ALTER TABLE exam ADD COLUMN level INTEGER")
        conn.commit()
        print("  ✓ exam.level")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
