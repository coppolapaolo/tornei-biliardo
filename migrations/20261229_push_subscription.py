"""Gli avvisi push (ADR-114): i dispositivi e gli avvisi tolti. Idempotente."""

import sqlite3

migration_name = "20261229_push_subscription"


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS push_subscription (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
                endpoint TEXT NOT NULL UNIQUE,
                p256dh VARCHAR(120) NOT NULL,
                auth VARCHAR(40) NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_push_subscription_user_id "
            "ON push_subscription (user_id)"
        )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS push_exclusion (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES user(id) ON DELETE CASCADE,
                criterio VARCHAR(20) NOT NULL,
                valore VARCHAR(40) NOT NULL,
                created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_push_exclusion_scelta
                    UNIQUE (user_id, criterio, valore)
            )
            """)
        conn.commit()
        print("  ✓ push_subscription e push_exclusion")
    finally:
        conn.close()


if __name__ == "__main__":
    upgrade_sqlite()
