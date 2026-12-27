"""Via `user.gamification_override`: non c'è più niente da scavalcare.

Dalla ADR-105 ogni funzione è aperta a chi è registrato, e la deroga che
l'amministratore dava a un utente non deroga più a niente. Le regole di sblocco
(`feature_config`, `user_feature_usage`) restano nel database, senza che nessuno
le legga, fino alla PR che toglie tutte le tabelle della vecchia gamification.

Idempotente: se la colonna non c'è, non fa niente. Dove SQLite non sa togliere
una colonna (prima della 3.35) la lascia: ha un valore di default, quindi le
iscrizioni nuove passano lo stesso.
"""

import sqlite3

migration_name = "20261229_funzioni_aperte_a_tutti"

DROP_COLUMN_MIN_VERSION = (3, 35, 0)


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        colonne = {riga[1] for riga in conn.execute("PRAGMA table_info(user)")}
        if "gamification_override" not in colonne:
            print("  ⏭️  user.gamification_override già assente")
            return
        if sqlite3.sqlite_version_info < DROP_COLUMN_MIN_VERSION:
            print("  ⏭️  SQLite senza DROP COLUMN: la colonna resta, inerte")
            return
        conn.execute("ALTER TABLE user DROP COLUMN gamification_override")
        conn.commit()
        print("  ✓ user.gamification_override rimossa")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
