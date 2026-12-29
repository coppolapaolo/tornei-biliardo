#!/usr/bin/env python3
"""Quanto costa leggere il database dal disco di questo server.

    cd /home/paolocoppola/mysite && venv/bin/python scripts/misura_disco.py

**Legge soltanto** e si può lanciare con il sito acceso: apre il database in
sola lettura, per una decina di secondi, a colpi di pochi millisecondi.

Risponde a una domanda. Fuori da una transazione ogni SELECT prende e lascia i
lock del file e ricontrolla che nessuno l'abbia cambiato: su un disco locale
non costa niente, su un disco di rete ogni passo è un viaggio. Se la stessa
lettura dentro una transazione aperta costa molto meno, vale la pena che una
pagina legga tutto in una transazione sola. Per confronto rifà le misure su un
database vuoto nella cartella temporanea.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import statistics
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from typing import Callable

RADICE = Path(__file__).resolve().parent.parent
DATABASE = RADICE / "instance" / "billiard_campionato.db"

GIRI = 200
#: Query di una pagina pesante: la dashboard ne fa circa tante.
QUERY_DI_UNA_PAGINA = 130
#: Quante per transazione: corte, per non far aspettare chi sta salvando.
LETTURE_PER_TRANSAZIONE = 20

LETTURA = "SELECT count(*) FROM (SELECT 1 FROM sqlite_master LIMIT 1)"


def _millisecondi(gesto: Callable[[], object]) -> float:
    inizio = perf_counter()
    gesto()
    return (perf_counter() - inizio) * 1000


def _riga(nome: str, tempi: list[float]) -> float:
    ordinati = sorted(tempi)
    mediana = statistics.median(ordinati)
    p95 = ordinati[int(len(ordinati) * 0.95)]
    print(f"  {nome:<44} mediana {mediana:8.3f} ms   95% {p95:8.3f} ms")
    return mediana


def _apri(database: Path) -> sqlite3.Connection:
    connessione = sqlite3.connect(
        f"{database.resolve().as_uri()}?mode=ro", uri=True, isolation_level=None
    )
    connessione.execute("PRAGMA busy_timeout=5000")
    return connessione


def _apri_e_leggi(database: Path) -> None:
    connessione = _apri(database)
    connessione.execute(LETTURA).fetchall()
    connessione.close()


def _in_transazione(connessione: sqlite3.Connection) -> list[float]:
    """I tempi delle letture in transazioni corte. La prima di ognuna prende i
    lock: la paga la pagina una volta sola, quindi qui non conta."""
    tempi = []
    for _ in range(GIRI // LETTURE_PER_TRANSAZIONE):
        connessione.execute("BEGIN")
        connessione.execute(LETTURA).fetchall()
        for _ in range(LETTURE_PER_TRANSAZIONE):
            tempi.append(_millisecondi(lambda: connessione.execute(LETTURA).fetchall()))
        connessione.execute("COMMIT")
    return tempi


def misura(database: Path) -> tuple[float, float]:
    """Stampa le misure; restituisce la mediana fuori e dentro la transazione."""
    _riga("stat del file", [_millisecondi(database.stat) for _ in range(GIRI)])
    _riga(
        "aprire il database e fare una lettura",
        [_millisecondi(lambda: _apri_e_leggi(database)) for _ in range(20)],
    )
    connessione = _apri(database)
    try:
        connessione.execute(LETTURA).fetchall()
        fuori = _riga(
            "una SELECT, fuori da una transazione",
            [
                _millisecondi(lambda: connessione.execute(LETTURA).fetchall())
                for _ in range(GIRI)
            ],
        )
        dentro = _riga(
            "la stessa, in una transazione aperta", _in_transazione(connessione)
        )
    finally:
        connessione.close()
    return fuori, dentro


def _database_di_confronto(cartella: str) -> Path:
    database = Path(cartella) / "confronto.db"
    connessione = sqlite3.connect(database)
    connessione.execute("CREATE TABLE prova (id INTEGER PRIMARY KEY)")
    connessione.commit()
    connessione.close()
    return database


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--database", type=Path, default=DATABASE)
    database: Path = parser.parse_args().database
    if not database.exists():
        print(f"Nessun database in {database}", file=sys.stderr)
        return 1

    print(f"Database dell'app ({os.path.getsize(database) / 1e6:.1f} MB)")
    fuori, dentro = misura(database)

    print("Database vuoto nella cartella temporanea, per confronto")
    with tempfile.TemporaryDirectory() as cartella:
        misura(_database_di_confronto(cartella))

    print(
        f"\nUna pagina da {QUERY_DI_UNA_PAGINA} query spende in lock e controlli "
        f"circa {(fuori - dentro) * QUERY_DI_UNA_PAGINA:.0f} ms, che una "
        "transazione di lettura risparmierebbe."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
