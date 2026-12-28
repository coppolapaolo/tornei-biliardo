"""Quante partite sono state segnate triangolo per triangolo, al tavolo.

Serve a decidere se le statistiche «quanto vinci quando apri» e «runout» hanno
abbastanza dati. Un risultato scritto alla fine crea i triangoli tutti insieme,
prima quelli di un giocatore e poi quelli dell'altro: chi apriva non si sa.

SOLA LETTURA: apre il file in modalità ro, quindi si può lanciare con la web app
accesa. Stampa solo conteggi, nessun nome. Non usa il codice dell'app.

    python3 scripts/quanti_triangoli_dal_vivo.py instance/billiard_campionato.db
"""

import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

#: Meno di così fra un triangolo e l'altro, di norma: non si stava giocando.
SECONDI_FRA_TRIANGOLI = 60
#: Quante partite dal vivo servono a un giocatore perché il numero dica qualcosa.
SOGLIE = (3, 5, 10, 20)

FONTI = {
    "Gare": ("rack", "match", "match_id"),
    "Sfide": ("individual_rack", "individual_match", "match_id"),
}


def triangoli(db: sqlite3.Connection, tabella: str, partite: str, chiave: str):
    """I triangoli non cancellati delle partite finite, partita per partita."""
    righe = db.execute(f"""
        SELECT r.{chiave}, r.added_at, r.winner_id, r.break_player_id, r.is_run_out
        FROM {tabella} r JOIN {partite} m ON m.id = r.{chiave}
        WHERE m.status IN ('completed', 'validated')
          AND coalesce(r.is_deleted, 0) = 0
        ORDER BY r.{chiave}, r.rack_number
        """)
    per_partita = defaultdict(list)
    for partita, *resto in righe:
        per_partita[partita].append(resto)
    return per_partita


def come_e_segnata(righe) -> str:
    """Dal ritmo: dal vivo, in fretta, tutta insieme, oppure non si sa."""
    momenti = sorted(datetime.fromisoformat(r[0]) for r in righe if r[0])
    if len(momenti) < 3 or len(momenti) < len(righe):
        return "non si sa"
    if (momenti[-1] - momenti[0]).total_seconds() < 5:
        return "tutta insieme"
    passi = [(b - a).total_seconds() for a, b in zip(momenti, momenti[1:])]
    return "dal vivo" if median(passi) >= SECONDI_FRA_TRIANGOLI else "in fretta"


def main(percorso: str) -> None:
    db = sqlite3.connect(f"{Path(percorso).resolve().as_uri()}?mode=ro", uri=True)
    aperture = Counter()
    vinte_aprendo = Counter()
    partite_di = Counter()
    for nome, (tabella, partite, chiave) in FONTI.items():
        modi, con_apertura, runout, vivi = Counter(), 0, Counter(), 0
        for righe in triangoli(db, tabella, partite, chiave).values():
            modo = come_e_segnata(righe)
            modi[modo] += 1
            runout[modo] += sum(1 for r in righe if r[3])
            if modo != "dal vivo":
                continue
            vivi += len(righe)
            con_apertura += sum(1 for r in righe if r[2])
            for giocatore in {g for r in righe for g in (r[1], r[2]) if g}:
                partite_di[giocatore] += 1
            for _quando, vincitore, apre, _runout in righe:
                if apre:
                    aperture[apre] += 1
                    vinte_aprendo[apre] += vincitore == apre
        print(f"\n{nome}: {sum(modi.values())} partite finite con i triangoli")
        for modo in ("dal vivo", "in fretta", "tutta insieme", "non si sa"):
            print(f"  {modo:14} {modi[modo]:5}   runout marcati {runout[modo]:4}")
        print(f"  triangoli dal vivo {vivi}, con chi apriva {con_apertura}")

    print("\nGiocatori con almeno N partite dal vivo")
    for soglia in SOGLIE:
        print(f"  {soglia:3}  {sum(n >= soglia for n in partite_di.values()):4}")
    if aperture:
        quota = 100 * sum(vinte_aprendo.values()) / sum(aperture.values())
        print(
            f"\nChi apre vince il triangolo: {quota:.1f}% di {sum(aperture.values())}"
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
