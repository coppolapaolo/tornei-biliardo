"""Chi ha preso da sé il ruolo di direttore (ADR-089).

Da oggi qualunque giocatore registrato crea una gara singola e ne diventa il
direttore, senza approvazione. `user.self_promoted_director_at` dice quando:
serve a riconoscere chi è *alla prima gara* (una gara aperta alla volta, si
gioca da 3 iscritti) e a non confonderlo con chi il ruolo l'ha avuto da un
amministratore, che resta com'era.

Nessun backfill: tutti i direttori di oggi l'hanno avuto da un amministratore,
e la colonna vuota dice proprio questo.

Una tabella assente è un no-op dichiarato, non un errore: una migration che
solleva non viene marcata applicata e `auto_deploy` la ritenta ogni notte.
"""

import sqlite3

migration_name = "20261220_direttore_da_se"


def _colonne(cursor, tabella):
    return {riga[1] for riga in cursor.execute(f'PRAGMA table_info("{tabella}")')}


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db") -> None:
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        presenti = _colonne(cursor, "user")
        if not presenti:
            print("  ⏭️  tabella user assente")
        elif "self_promoted_director_at" in presenti:
            print("  ⏭️  user.self_promoted_director_at già esistente")
        else:
            cursor.execute(
                'ALTER TABLE "user" ADD COLUMN self_promoted_director_at DATETIME'
            )
            print("  ✓ Aggiunta colonna user.self_promoted_director_at")
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
