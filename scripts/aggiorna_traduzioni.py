#!/usr/bin/env python3
"""Porta nei cataloghi `.po` le stringhe del codice: aggiunte, tolte, cambiate.

È il primo passo della skill `translate`:

    python scripts/aggiorna_traduzioni.py

Le stringhe si estraggono in un modello temporaneo e i cataloghi si aggiornano
da lì. I `.mo` non si compilano a mano: lo fa l'app quando parte
(`utils/cataloghi.py`).

I cataloghi sono fatti per stare in più PR aperte insieme. Le voci sono in
ordine alfabetico e senza la riga del codice da cui vengono: con le righe,
aggiungerne una in cima a un file ne riscriveva centinaia, e due PR andavano in
conflitto senza avere toccato la stessa frase.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent

ESTRAI = [
    "extract",
    "-F",
    "babel.cfg",
    # Senza, scansiona anche `venv/` ed estrae le stringhe delle librerie.
    # `.*` e `_*` sono i default di Babel, da conservare.
    "--ignore-dirs",
    "venv .* _* node_modules",
    # Babel riconosce da solo `_`, `gettext` e `ngettext`: le stringhe pigre no,
    # e resterebbero in italiano per chi legge in inglese (ADR-062).
    "-k",
    "_l",
    "-k",
    "lazy_gettext",
    "-k",
    "lazy_ngettext:1,2",
    "--no-location",
    "--sort-output",
]

AGGIORNA = [
    "update",
    "-d",
    "translations",
    # Le voci tolte dal codice spariscono, invece di restare commentate.
    "--ignore-obsolete",
    # La data del modello cambierebbe in ogni PR, sempre sulla stessa riga.
    "--ignore-pot-creation-date",
]


def _pybabel(*argomenti: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "babel.messages.frontend", *argomenti],
        cwd=RADICE,
        check=True,
    )


def main() -> None:
    with tempfile.TemporaryDirectory() as cartella:
        modello = str(Path(cartella) / "messages.pot")
        _pybabel(*ESTRAI, "-o", modello, ".")
        _pybabel(*AGGIORNA, "-i", modello)


if __name__ == "__main__":
    main()
