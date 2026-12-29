#!/usr/bin/env python3
"""Porta le voci di `changelog/` dentro `CHANGELOG.md`, e toglie i file.

    python scripts/raccogli_changelog.py

Ogni voce va in cima alla sua sezione di «Non rilasciato». Come si scrive una
voce è in `changelog/README.md`.
"""

from __future__ import annotations

import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
NON_RILASCIATO = "## [Non rilasciato]\n"
SEZIONI = ("aggiunto", "corretto", "modificato")


def inserisci(changelog: str, sezione: str, voci: list[str]) -> str:
    """Il changelog con le voci in cima alla sezione, creata se manca."""
    inizio = changelog.index(NON_RILASCIATO) + len(NON_RILASCIATO)
    fine = changelog.find("\n## ", inizio)
    fine = len(changelog) if fine == -1 else fine

    titolo = f"### {sezione.capitalize()}\n"
    testo = "\n".join(voce.strip("\n") for voce in voci) + "\n"

    dove = changelog.find(titolo, inizio, fine)
    if dove == -1:
        return f"{changelog[:inizio]}\n{titolo}\n{testo}{changelog[inizio:]}"
    dopo_il_titolo = dove + len(titolo)
    resto = changelog[dopo_il_titolo:].lstrip("\n")
    return f"{changelog[:dopo_il_titolo]}\n{testo}{resto}"


def raccogli(radice: Path) -> int:
    """Raccoglie le voci e restituisce quante erano."""
    file_changelog = radice / "CHANGELOG.md"
    changelog = file_changelog.read_text("utf-8")
    raccolte: list[Path] = []
    for sezione in SEZIONI:
        file = sorted((radice / "changelog" / sezione).glob("*.md"))
        if file:
            voci = [voce.read_text("utf-8") for voce in file]
            changelog = inserisci(changelog, sezione, voci)
            raccolte += file

    file_changelog.write_text(changelog, "utf-8")
    for voce in raccolte:
        voce.unlink()
    return len(raccolte)


if __name__ == "__main__":
    print(f"Voci raccolte: {raccogli(RADICE)}")
    sys.exit(0)
