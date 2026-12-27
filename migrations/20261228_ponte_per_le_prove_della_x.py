"""Il ponte `gara_bye_challenge` per le prove della X che ne fossero senza.

Gara e turno di una prova giocata al posto della X stavano sulla prova stessa
(`challenge_attempt.gara_id` e `round_number`); dalla ADR-004 li dice il ponte.
Il codice ora legge **solo** il ponte, quindi una prova rimasta senza
diventerebbe un allenamento qualsiasi. Di norma non ce n'è nessuna: il ponte
nasce insieme alla prova, e per quelle più vecchie l'ha creato
`add_gara_bye_challenge_table.py`. Qui si chiude il caso.

La convalida del direttore non si inventa: il ponte nasce non convalidato, che è
come quella prova risultava già.

Le due colonne restano nella tabella, inerti: SQLite rifiuta di togliere una
colonna citata in una chiave esterna (vedi `20260819_categorie_competizione.py`),
e ricostruire la tabella di tutti gli allenamenti non vale il rischio.

Idempotente: chi ha già il ponte non si tocca.
"""

import sqlite3
from datetime import datetime, timezone

migration_name = "20261228_ponte_per_le_prove_della_x"

SENZA_PONTE = """
    FROM challenge_attempt AS prova
    WHERE prova.gara_id IS NOT NULL
      AND NOT EXISTS (
          SELECT 1 FROM gara_bye_challenge AS ponte
          WHERE ponte.challenge_attempt_id = prova.id
      )
"""


def _columns(cursor: sqlite3.Cursor, table: str) -> set:
    cursor.execute(f"PRAGMA table_info({table})")
    return {row[1] for row in cursor.fetchall()}


def upgrade_sqlite(db_path: str = "instance/billiard_campionato.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    try:
        if not {"gara_id", "round_number"} <= _columns(
            cursor, "challenge_attempt"
        ) or not _columns(cursor, "gara_bye_challenge"):
            print("  ⏭️  nessuna colonna da cui leggere: niente da fare")
            return

        adesso = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(" ")
        # Un ponte per giocatore e turno (`uq_gara_bye_challenge`): se quel
        # turno ne ha già uno, con un'altra prova, vale quello.
        cursor.execute(
            f"""
            INSERT OR IGNORE INTO gara_bye_challenge
                (gara_id, challenge_attempt_id, round_number, user_id, match_id,
                 is_completed, completed_at, created_at, updated_at)
            SELECT prova.gara_id, prova.id, prova.round_number, prova.user_id,
                   (SELECT id FROM match
                    WHERE match.gara_id = prova.gara_id
                      AND match.round_number = prova.round_number
                      AND match.player1_id = prova.user_id
                      AND match.is_bye = 1
                    LIMIT 1),
                   prova.completed,
                   CASE WHEN prova.completed THEN prova.attempted_at END,
                   ?, ?
            {SENZA_PONTE}
              AND prova.round_number IS NOT NULL
            ORDER BY prova.id
            """,
            (adesso, adesso),
        )
        creati = cursor.rowcount
        rimaste = cursor.execute(f"SELECT COUNT(*) {SENZA_PONTE}").fetchone()[0]
        conn.commit()
        print(f"  ✓ ponti creati: {creati}; prove rimaste senza ponte: {rimaste}")
    finally:
        conn.close()
