"""Promemoria per i match individuali in programma.

Pensato per girare come scheduled task **ogni ora**. La cadenza non è una
scelta di comodo: su PythonAnywhere gli scheduled task non scendono sotto
l'ora, e lo script nasceva invece con una finestra di 15 minuti, presupponendo
di girare ogni quarto d'ora. Registrato così avrebbe coperto 15 minuti su 60 e
tre promemoria su quattro non sarebbero partiti; la finestra è quindi allineata
alla cadenza reale (60 minuti, cfr. ``send_match_reminders``). Il promemoria
arriva fra le 2 e le 3 ore prima del match invece che a due ore esatte — per
questo il messaggio riporta l'orario dell'incontro invece di promettere "fra
due ore".

Non è accorpabile a ``daily_jobs.py``: quello è il runner dei lavori
*giornalieri*, questo ha una cadenza sua.

Dal 2026-09-29 fa anche il giro delle **notifiche accorpate** delle modifiche
alle gare (ADR-075, ``models/storia/avvisi.py``): quelle che hanno aspettato
30 minuti senza nuove modifiche partono qui. È l'unico lavoro orario, e un
secondo scheduled task sarebbe una cosa in più da ricordarsi di configurare.

Usage:
    python scripts/send_match_reminders.py

PythonAnywhere scheduled task setup:
    Command: cd /home/paolocoppola/mysite && python scripts/send_match_reminders.py
    Frequency: oraria
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# Servono entrambe: la radice del progetto (per `app`, `models`) e la cartella
# scripts (per `prod_env`). La radice va inserita per ultima così da restare
# davanti a `scripts/` in sys.path — stessa ragione spiegata in daily_jobs.py.
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.dirname(_HERE))

from esito import annota  # noqa: E402
from prod_env import bootstrap_and_create_app  # noqa: E402


def main() -> int:
    """Send reminders for upcoming matches."""
    # Lo scheduled task è un processo separato e non eredita le variabili del
    # file WSGI: `bootstrap_and_create_app` le carica e *poi* importa l'app.
    # L'ordine conta — vedi la sua docstring: qui l'import di `app` in cima al
    # file faceva morire il task ogni ora su SECRET_KEY, e prima ancora
    # derivava il cipher dalla chiave di sviluppo, che avrebbe reso le email
    # dei giocatori illeggibili e i promemoria muti anche a errore risolto.
    app = bootstrap_and_create_app()

    with app.app_context():
        from models.individual_match.match_lifecycle_service import (
            MatchLifecycleService,
        )

        reminded_ids = MatchLifecycleService.send_match_reminders()

        if reminded_ids:
            print(f"Sent reminders for {len(reminded_ids)} matches: {reminded_ids}")
        else:
            # Nessun match nella finestra, oppure nessun giocatore
            # raggiungibile: `send_match_reminders` conta solo i match per cui
            # è uscita almeno una notifica.
            print("No reminders sent")

        from models.storia.avvisi import AvvisiModifiche

        avvisati = AvvisiModifiche.invia_scaduti()
        print(f"Notifiche di modifica alle gare: {avvisati} consegnate")

    return 0


def main_con_esito() -> int:
    try:
        codice = main()
    except Exception as errore:
        annota("promemoria", False, type(errore).__name__)
        raise
    annota("promemoria", codice == 0)
    return codice


if __name__ == "__main__":
    sys.exit(main_con_esito())
