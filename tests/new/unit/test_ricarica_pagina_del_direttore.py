"""La pagina gara del direttore si ricarica da una strada sola.

`Polling.ricaricaQuandoFermo` aspetta che ogni card abbia salvato il suo
punteggio; `location.reload()` no, e nella gara di prova del 27/12/2026 faceva
sparire dallo schermo l'ultimo triangolo segnato in un'altra partita. Il
comportamento sta in `tests/frontend/test_card_partita.cjs`; qui si presidia
che nessun comando della pagina torni a ricaricare per conto suo.
"""

import re
from pathlib import Path

RADICE = Path(__file__).resolve().parents[3]
SORGENTI = [
    RADICE / "templates" / "direttore" / "_scripts.html",
    RADICE / "static" / "js" / "card_partita.js",
]


def test_nessuna_ricarica_diretta():
    dirette = [
        f"{sorgente.name}:{numero}"
        for sorgente in SORGENTI
        for numero, riga in enumerate(sorgente.read_text("utf-8").splitlines(), 1)
        if re.search(r"location\.reload\(", riga)
    ]
    assert dirette == [], "usa Polling.ricaricaQuandoFermo()"
