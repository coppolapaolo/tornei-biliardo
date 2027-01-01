"""Da quanto deve partire ogni categoria nell'handicap basato sull'ELO.

Rigioca la storia delle gare con `models.rating.forza.Forze`, prova i valori di
partenza e tiene quelli che prevedono meglio i triangoli. Ogni partita è
prevista **prima** di impararne il risultato. Confronta due modelli: un numero
solo di punti per livello, oppure un valore per ogni categoria.

Le partite con la wild ball non insegnano niente alle forze, perché il
triangolo giocato non è quello vero; servono però a misurare il divario, se si
stima insieme quanto vale una wild ball. Quante se ne davano non è scritto nel
database, quindi si provano le due ipotesi.

SOLA LETTURA, si lancia con la web app accesa; nessun nome di giocatore.

    venv/bin/python scripts/partenze_handicap.py
    venv/bin/python scripts/partenze_handicap.py --ordine "A,B,C,N.C.,E"
"""

from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from models.rating import rack_engine as motore  # noqa: E402
from models.rating.forza import Forze, vantaggio  # noqa: E402
from scripts.calibrazione_elo import (  # noqa: E402
    NON_SI_SA,
    PREDEFINITO,
    come_si_e_giocata,
    fotografia,
    nomi_delle_categorie,
    triangoli_vinti,
    ultime_categorie,
    partite_giocate,
)

ORDINE = "A,B,C,N.C.,E"
#: Quanto i triangoli di una partita si somigliano più del caso (misurata il
#: 2027-01-01 da `calibrazione_elo.py`): allarga gli intervalli di altrettanto.
DISPERSIONE = 1.4
#: Oltre, il 95% degli intervalli a un parametro non arriva.
SOGLIA = 3.84 * DISPERSIONE
PASSO = 10
LIMITE = 600

Punti = Dict[str, float]


class Giocata(NamedTuple):
    uno: int
    due: int
    vinti_uno: int
    vinti_due: int
    #: Livelli di differenza: positivi se `uno` è di categoria superiore.
    livelli: int
    fra_categorie: bool
    modo: str


def leggi(
    db: sqlite3.Connection, ordine: Sequence[str]
) -> Tuple[List[Giocata], Dict[int, str]]:
    """Le partite da prevedere, in ordine, e la categoria di ognuno."""
    nomi = nomi_delle_categorie(db)
    livello = {nome: n for n, nome in enumerate(ordine)}
    categoria = {
        uid: nome for uid, nome in ultime_categorie(db, nomi).items() if nome in livello
    }
    nell_elo = {
        r[0]
        for r in db.execute(
            "SELECT match_id FROM match_rating_history"
            " WHERE rating_system = 'ELO' AND match_id IS NOT NULL"
        )
    }
    giocate = []
    for m in partite_giocate(db):
        uno, due = m["player1_id"], m["player2_id"]
        modo = "elo" if m["id"] in nell_elo else come_si_e_giocata(m)
        v1, v2 = triangoli_vinti(m)
        if modo in ("alla pari", NON_SI_SA) or v1 + v2 <= 0 or min(v1, v2) < 0:
            continue
        note = uno in categoria and due in categoria
        if modo == "al tavolo" and not note:
            continue
        distanza = livello[categoria[due]] - livello[categoria[uno]] if note else 0
        giocate.append(Giocata(uno, due, v1, v2, distanza, distanza != 0, modo))
    return giocate, categoria


# ── I modelli ───────────────────────────────────────────────────────────────


class Modello(NamedTuple):
    """Parametri da stimare, e come diventano partenze e peso della wild ball."""

    nomi: Tuple[str, ...]
    partenza: Callable[[Punti, str], float]


def per_livello(ordine: Sequence[str], riferimento: str) -> Modello:
    zero = ordine.index(riferimento)
    return Modello(
        ("livello", "wild"),
        lambda p, nome: p["livello"] * (zero - ordine.index(nome)),
    )


def per_categoria(presenti: Sequence[str], riferimento: str) -> Modello:
    altre = tuple(nome for nome in presenti if nome != riferimento)
    return Modello((*altre, "wild"), lambda p, nome: p.get(nome, 0.0))


def forze_iniziali(modello: Modello, punti: Punti, categoria: Dict[int, str]) -> Forze:
    return Forze(
        {
            uid: motore.PARTENZA + modello.partenza(punti, nome)
            for uid, nome in categoria.items()
        }
    )


def differenze(
    modello: Modello,
    punti: Punti,
    giocate: Sequence[Giocata],
    categoria: Dict[int, str],
    una_sola: bool,
) -> List[float]:
    """Le differenze di forza prima di ogni partita, tolta la wild ball."""
    forze = forze_iniziali(modello, punti, categoria)
    risultato = []
    for g in giocate:
        differenza = forze.differenza(g.uno, g.due)
        if g.modo == "al tavolo":
            quante = (g.livelli > 0) - (g.livelli < 0) if una_sola else g.livelli
            differenza -= punti["wild"] * quante
        else:
            forze.impara(g.uno, g.due, g.vinti_uno, g.vinti_due)
        risultato.append(differenza)
    return risultato


def scarto(giocate: Sequence[Giocata], previste: Sequence[float]) -> float:
    """Meno due volte la log-verosimiglianza: più è basso, meglio prevede."""
    totale = 0.0
    for g, differenza in zip(giocate, previste):
        q = motore.probabilita_rack(differenza, 0)
        totale -= g.vinti_uno * math.log(q) + g.vinti_due * math.log(1 - q)
    return 2 * totale


def stima(
    misura: Callable[[Punti], float], inizio: Punti, fermo: Optional[str] = None
) -> Tuple[Punti, float]:
    """Il minimo, un parametro alla volta a passi sempre più piccoli."""
    punti, migliore = dict(inizio), misura(inizio)
    passo = 8 * PASSO
    while passo >= PASSO:
        mosso = False
        for nome in punti:
            if nome == fermo:
                continue
            for verso in (passo, -passo):
                prova = {**punti, nome: punti[nome] + verso}
                if abs(prova[nome]) <= LIMITE and (valore := misura(prova)) < migliore:
                    punti, migliore, mosso = prova, valore, True
                    break
        if not mosso:
            passo //= 2
    return punti, migliore


def margine(
    misura: Callable[[Punti], float], punti: Punti, minimo: float, nome: str
) -> Tuple[float, float]:
    """Fin dove `nome` resta compatibile coi dati, riadattando gli altri."""
    estremi = []
    for verso in (-2 * PASSO, 2 * PASSO):
        prova = dict(punti)
        while abs(prova[nome] + verso) <= LIMITE:
            successivo = {**prova, nome: prova[nome] + verso}
            successivo, valore = stima(misura, successivo, fermo=nome)
            if valore - minimo > SOGLIA:
                break
            prova = successivo
        estremi.append(prova[nome])
    return estremi[0], estremi[1]


# ── Stampa ──────────────────────────────────────────────────────────────────


def stampa_equilibrio(
    titolo: str, giocate: Sequence[Giocata], previste: Sequence[float]
) -> None:
    """Le partite vere fra categorie diverse, col vantaggio che si darebbe ora.

    Solo quelle senza wild ball. Nelle «al N» i triangoli giocati dipendono da
    come è andata: il conto resta indicativo.
    """
    coppie = [
        (g, d)
        for g, d in zip(giocate, previste)
        if g.fra_categorie and g.modo != "al tavolo"
    ]
    if not coppie:
        return
    forte = pari = 0
    for g, d in coppie:
        # Visto da chi è di categoria superiore.
        verso = 1 if g.livelli > 0 else -1
        aiuto = vantaggio(d, g.vinti_uno + g.vinti_due) * (1 if d < 0 else -1)
        saldo = verso * (g.vinti_uno - g.vinti_due + aiuto)
        forte += saldo > 0
        pari += saldo == 0
    n = len(coppie)
    print(
        f"  {titolo:26} {n:4} partite: categoria superiore vince {forte / n:4.0%}"
        f" pari {pari / n:4.0%} -> {(forte + pari / 2) / n:.0%}"
    )


def main(argomenti: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Le partenze dell'handicap su ELO")
    parser.add_argument("--database", type=Path, default=PREDEFINITO)
    parser.add_argument("--ordine", default=ORDINE, help="dalla più forte")
    scelte = parser.parse_args(argomenti)
    if not scelte.database.is_file():
        print(f"Nessun database in {scelte.database}", file=sys.stderr)
        return 1
    ordine = [nome.strip().upper() for nome in scelte.ordine.split(",")]

    db = fotografia(scelte.database)
    try:
        giocate, categoria = leggi(db, ordine)
    finally:
        db.close()
    incontrate = {
        categoria[u] for g in giocate if g.fra_categorie for u in (g.uno, g.due)
    }
    presenti = [nome for nome in ordine if nome in incontrate]
    if len(presenti) < 2:
        print("Nessuna partita fra categorie diverse: niente da stimare.")
        return 0

    # Lo zero è la categoria più numerosa, quella misurata meglio.
    tutte = list(categoria.values())
    riferimento = max(presenti, key=tutte.count)
    conto = {
        modo: sum(g.fra_categorie and g.modo == modo for g in giocate)
        for modo in ("elo", "triangoli", "al tavolo")
    }
    print(f"{len(giocate)} partite; fra categorie diverse: {conto}")
    print(f"Punti sopra {riferimento}, che parte da {motore.PARTENZA:.0f}")

    livello = per_livello(ordine, riferimento)
    singole = per_categoria(presenti, riferimento)
    for una_sola in (False, True):
        come = "una wild ball in tutto" if una_sola else "una wild ball per livello"
        print(f"\n=== {come}")
        minimi = {}
        for titolo, modello in (
            ("un numero per livello", livello),
            ("un valore per categoria", singole),
        ):

            def misura(punti: Punti, modello: Modello = modello) -> float:
                return scarto(
                    giocate, differenze(modello, punti, giocate, categoria, una_sola)
                )

            punti, minimo = stima(misura, {nome: 0.0 for nome in modello.nomi})
            minimi[titolo] = minimo
            print(f"  {titolo}: scarto {minimo:.1f}")
            for nome in modello.nomi:
                basso, alto = margine(misura, punti, minimo, nome)
                print(f"    {nome:8} {punti[nome]:+5.0f}  ({basso:+.0f}..{alto:+.0f})")
            stampa_equilibrio(
                titolo,
                giocate,
                differenze(modello, punti, giocate, categoria, una_sola),
            )
        guadagno = minimi["un numero per livello"] - minimi["un valore per categoria"]
        print(
            f"  Il secondo prevede meglio di {guadagno / DISPERSIONE:.1f}"
            f" con {len(singole.nomi) - len(livello.nomi)} numeri in piu'"
            " (conta sopra 3,8 con 1, 6,0 con 2, 7,8 con 3)"
        )

    print("\n=== Per confronto")
    for punti_livello in (0, 100):
        stampa_equilibrio(
            "tutti partono uguali" if not punti_livello else "100 punti per livello",
            giocate,
            differenze(
                livello,
                {"livello": float(punti_livello), "wild": 0.0},
                giocate,
                categoria,
                False,
            ),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
