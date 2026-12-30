"""Ogni lavoro periodico lascia scritto com'è andato (ADR-127).

Un file per lavoro in ``instance/lavori``, che la pagina «Salute» legge. Non
una tabella: ``backup_db.py`` e ``auto_deploy.py`` non avviano l'app apposta,
quindi qui c'è solo la libreria standard.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

CARTELLA = Path(__file__).resolve().parent.parent / "instance" / "lavori"


def annota(nome: str, riuscito: bool, dettaglio: str = "") -> None:
    """Non solleva mai: un disco pieno non deve far fallire un lavoro riuscito."""
    esito = {
        "quando": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "riuscito": riuscito,
        "dettaglio": dettaglio,
    }
    try:
        CARTELLA.mkdir(parents=True, exist_ok=True)
        provvisorio = CARTELLA / f"{nome}.tmp"
        provvisorio.write_text(json.dumps(esito), encoding="utf-8")
        # Chi legge trova il file vecchio o quello nuovo, mai uno a metà.
        os.replace(provvisorio, CARTELLA / f"{nome}.json")
    except OSError as errore:
        print(f"Esito di {nome} non scritto: {errore}")
