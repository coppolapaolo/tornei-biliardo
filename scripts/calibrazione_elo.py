"""Quanto bene l'ELO prevede i triangoli: previsto contro giocato.

Serve a decidere se dall'ELO si può calcolare un vantaggio in triangoli che
porti una partita vicino al 50%. Ogni partita è confrontata con i rating che i
due avevano **prima** di giocarla, letti da ``match_rating_history``: nessuna
previsione vede il risultato che prevede.

Guarda anche le partite fra categorie diverse, che nelle gare con handicap non
muovono l'ELO (ADR-049): se due categorie si incontrano solo lì, niente lega i
loro rating, e la differenza fra un A e un C non misura la forza.

SOLA LETTURA: apre il database in modalità ro, quindi si lancia con la web app
accesa. Stampa solo conteggi e medie, nessun nome di giocatore.

    venv/bin/python scripts/calibrazione_elo.py
    venv/bin/python scripts/calibrazione_elo.py --database copia.db
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    NamedTuple,
    Optional,
    Sequence,
    Tuple,
)

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from models.rating import rack_engine as motore  # noqa: E402
from models.rating.forza import vantaggio  # noqa: E402

PREDEFINITO = RADICE / "instance" / "billiard_campionato.db"

DIFFERENZE = ((0, 25), (25, 50), (50, 100), (100, 150), (150, math.inf))
#: Triangoli già giocati da quello dei due che ne ha meno.
ESPERIENZA = ((0, 30), (30, 100), (100, math.inf))
RICAMPIONI = 400
#: Sotto questo numero un divario fra categorie sarebbe solo rumore.
MIN_TRIANGOLI_DIVARIO = 20
NON_SI_SA = "non si sa"


class Partita(NamedTuple):
    """Una partita vista da chi aveva l'ELO più alto.

    Fra categorie diverse è vista dalla prima delle due, e la differenza può
    essere negativa.
    """

    forte: int
    debole: int
    differenza: float
    vinti: int
    persi: int
    esperienza: int
    esatti: bool

    @property
    def triangoli(self) -> int:
        return self.vinti + self.persi


# ── Lettura ─────────────────────────────────────────────────────────────────


def _punteggi(db: sqlite3.Connection, tabella: str) -> Dict[int, sqlite3.Row]:
    """Le partite a due e a set unico: le altre non hanno i triangoli qui.

    Restano fuori anche le gare che attendono la garanzia (ADR-093): entrano
    nell'ELO giorni dopo, e il rating salvato può già conoscere partite
    giocate nel frattempo.
    """
    solo_gare = (
        "AND coalesce(is_trio, 0) = 0 AND gara_id NOT IN"
        " (SELECT id FROM gara WHERE attende_garanzia)"
        if tabella == "match"
        else ""
    )
    return {
        r["id"]: r
        for r in db.execute(
            f"SELECT * FROM {tabella} WHERE player1_id IS NOT NULL"
            f" AND player2_id IS NOT NULL AND coalesce(is_multi_set, 0) = 0 {solo_gare}"
        )
    }


def _campo(riga: sqlite3.Row, nome: str) -> Any:
    """Il campo, o None se questo database non ha ancora la colonna."""
    return riga[nome] if nome in riga.keys() else None


def triangoli_vinti(riga: sqlite3.Row) -> Tuple[int, int]:
    """I triangoli vinti al tavolo, senza l'eventuale vantaggio (ADR-095)."""
    return (
        (riga["player1_score"] or 0) - (_campo(riga, "player1_handicap") or 0),
        (riga["player2_score"] or 0) - (_campo(riga, "player2_handicap") or 0),
    )


def leggi_partite(db: sqlite3.Connection, pool: str) -> Tuple[List[Partita], int]:
    """Le partite del pool, e quante sono state scartate.

    Di ogni partita si rifà il conto del motore: se non torna con la variazione
    salvata, o i triangoli non sono quelli contati allora, il punteggio letto
    non è quello che l'ELO ha visto e la partita resta fuori.
    """
    fonti = {
        "match_id": _punteggi(db, "match"),
        "individual_match_id": _punteggi(db, "individual_match"),
    }
    righe: Dict[Tuple[str, int], Dict[int, sqlite3.Row]] = {}
    for r in db.execute(
        "SELECT * FROM match_rating_history WHERE rating_system = ? ORDER BY id",
        (pool,),
    ):
        fonte = "match_id" if r["match_id"] is not None else "individual_match_id"
        righe.setdefault((fonte, r[fonte]), {})[r["user_id"]] = r

    giocati: Dict[int, int] = defaultdict(int)
    partite, scartate = [], 0
    for (fonte, id_), coppia in righe.items():
        prima = {uid: giocati[uid] for uid in coppia}
        for uid, r in coppia.items():
            giocati[uid] += r["robustness_increment"]
        riga = fonti[fonte].get(id_)
        if riga is None or set(coppia) != {riga["player1_id"], riga["player2_id"]}:
            scartate += 1
            continue
        uno, due = riga["player1_id"], riga["player2_id"]
        elo1, elo2 = coppia[uno]["old_rating"], coppia[due]["old_rating"]
        v1, v2 = triangoli_vinti(riga)
        atteso = motore.variazione(elo1, elo2, v1, v2, prima[uno], prima[due])
        contati = {r["robustness_increment"] for r in coppia.values()}
        torna = contati == {v1 + v2} and abs(atteso - coppia[uno]["delta"]) <= 0.05
        if v1 + v2 <= 0 or not torna:
            scartate += 1
            continue
        if elo1 < elo2:
            uno, due, elo1, elo2, v1, v2 = due, uno, elo2, elo1, v2, v1
        al_n = _campo(riga, "is_race_to")
        partite.append(
            Partita(
                uno,
                due,
                elo1 - elo2,
                v1,
                v2,
                min(prima.values()),
                esatti=al_n is not None and not al_n,
            )
        )
    return partite, scartate


# ── Misure ──────────────────────────────────────────────────────────────────


def pendenza(partite: Sequence[Partita], pesi: Optional[Sequence[float]] = None):
    """Per quanto moltiplicare le differenze di ELO perché tornino i triangoli.

    1 = le differenze sono giuste; più di 1 = quelle vere sono più grandi.
    È la massima verosimiglianza di una logistica senza intercetta (Newton).
    """
    pesi = pesi or [1.0] * len(partite)
    b = 1.0
    for _ in range(25):
        gradiente = curvatura = 0.0
        for p, peso in zip(partite, pesi):
            x = p.differenza * math.log(2) / 100
            q = 1 / (1 + math.exp(-b * x))
            gradiente += peso * x * (p.vinti - p.triangoli * q)
            curvatura += peso * x * x * p.triangoli * q * (1 - q)
        if curvatura < 1e-9:
            return None
        passo = max(-1.0, min(1.0, gradiente / curvatura))
        b += passo
        if abs(passo) < 1e-6:
            break
    return b


def intervallo(
    partite: Sequence[Partita], misura: Callable[..., Optional[float]]
) -> Tuple[float, float]:
    """Intervallo al 95%, ricampionando i **giocatori** e non le partite.

    Le partite di una stessa persona si somigliano: trattarle come indipendenti
    farebbe sembrare il risultato più sicuro di quanto è (ADR-052).
    """
    caso = random.Random(1)
    giocatori = sorted({g for p in partite for g in (p.forte, p.debole)})
    valori = []
    for _ in range(RICAMPIONI):
        volte: Dict[int, int] = defaultdict(int)
        for g in caso.choices(giocatori, k=len(giocatori)):
            volte[g] += 1
        pesi = [float(volte[p.forte] * volte[p.debole]) for p in partite]
        valore = misura(partite, pesi)
        if valore is not None:
            valori.append(valore)
    valori.sort()
    if not valori:
        return math.nan, math.nan
    return valori[int(0.025 * len(valori))], valori[int(0.975 * len(valori)) - 1]


# ── Stampa ──────────────────────────────────────────────────────────────────


def _fascia(da: float, a: float) -> str:
    return f"{da:.0f}+" if a == math.inf else f"{da:.0f}-{a:.0f}"


def stampa_calibrazione(partite: Sequence[Partita]) -> None:
    print("  diff. ELO  partite  triang.  previsto  vinti dal piu' forte")
    for da, a in DIFFERENZE:
        gruppo = [p for p in partite if da <= p.differenza < a]
        if not gruppo:
            continue
        n = sum(p.triangoli for p in gruppo)
        previsto = sum(
            p.triangoli * motore.probabilita_rack(p.differenza, 0) for p in gruppo
        )
        reale = sum(p.vinti for p in gruppo) / n
        errore = 196 * math.sqrt(reale * (1 - reale) / n)
        print(
            f"  {_fascia(da, a):9} {len(gruppo):8} {n:8} {100 * previsto / n:8.0f}%"
            f"  {100 * reale:.0f}% (+/-{errore:.0f})"
        )


def stampa_pendenza(partite: Sequence[Partita]) -> None:
    print("  Differenza vera / differenza di ELO (1 = giusta)")
    for da, a in ((0, math.inf),) + ESPERIENZA:
        gruppo = [p for p in partite if da <= p.esperienza < a]
        b = pendenza(gruppo) if len(gruppo) >= 30 else None
        nome = "tutte" if (da, a) == (0, math.inf) else f"{_fascia(da, a)} giocati"
        if b is None:
            print(f"    {nome:15} {len(gruppo):4} partite: troppo poche")
            continue
        basso, alto = intervallo(gruppo, pendenza)
        print(
            f"    {nome:15} {len(gruppo):4} partite: {b:.2f} ({basso:.2f}..{alto:.2f})"
        )


def stampa_informazione(partite: Sequence[Partita]) -> None:
    perdita = 0.0
    dispersione = 0.0
    for p in partite:
        q = motore.probabilita_rack(p.differenza, 0)
        perdita -= p.vinti * math.log(q) + p.persi * math.log(1 - q)
        dispersione += (p.vinti - p.triangoli * q) ** 2 / (p.triangoli * q * (1 - q))
    n = sum(p.triangoli for p in partite)
    print(f"  Log-loss {perdita / n:.4f} (moneta {math.log(2):.4f})")
    print(
        f"  Dispersione {dispersione / len(partite):.2f} (1 = triangoli indipendenti)"
    )


def stampa_vantaggio(partite: Sequence[Partita]) -> None:
    """I risultati veri, con aggiunto il vantaggio che l'ELO avrebbe dato."""
    esatte = [p for p in partite if p.esatti]
    print("  Partite vere a triangoli esatti, risultato del piu' debole")
    for nome, da in (("tutte", 0), ("diff. 50+", 50), ("diff. 100+", 100)):
        gruppo = [p for p in esatte if p.differenza >= da]
        if not gruppo:
            continue
        for come in ("senza", "con"):
            saldi = [
                p.persi
                - p.vinti
                + (vantaggio(p.differenza, p.triangoli) if come == "con" else 0)
                for p in gruppo
            ]
            vinte = mean(s > 0 for s in saldi)
            pari = mean(s == 0 for s in saldi)
            print(
                f"    {nome:10} {len(gruppo):4} {come:5} vantaggio: vince {vinte:4.0%}"
                f" pari {pari:4.0%} -> {vinte + pari / 2:.0%}"
            )


def stampa_gruppi(db: sqlite3.Connection, pool: str) -> None:
    """Quanti gruppi di giocatori non si sono mai incontrati fra loro.

    Conta tutto ciò che ha mosso l'ELO, trii e partite a set compresi: legano
    i rating anche quando il loro punteggio non serve alla calibrazione.
    """
    vicini = defaultdict(set)
    for uno, altro in db.execute(
        "SELECT a.user_id, b.user_id FROM match_rating_history a"
        " JOIN match_rating_history b ON b.rating_system = a.rating_system"
        " AND b.user_id <> a.user_id AND (b.match_id = a.match_id"
        " OR b.individual_match_id = a.individual_match_id)"
        " WHERE a.rating_system = ?",
        (pool,),
    ):
        vicini[uno].add(altro)
    visti: set = set()
    misure = []
    for inizio in vicini:
        if inizio in visti:
            continue
        da_vedere, quanti = [inizio], 0
        visti.add(inizio)
        while da_vedere:
            quanti += 1
            for altro in vicini[da_vedere.pop()] - visti:
                visti.add(altro)
                da_vedere.append(altro)
        misure.append(quanti)
    print(f"  Gruppi collegati (giocatori): {sorted(misure, reverse=True)}")


def partite_giocate(db: sqlite3.Connection) -> Iterable[sqlite3.Row]:
    """Le partite di gara a due e a set unico giocate al tavolo, in ordine.

    Nelle gare di chi non è ancora garante valgono le esclusioni dell'ELO
    (`models/organizzatore/garanzia.py`): l'attesa, la contesa, e chi dice di
    non avere giocato.
    """
    return db.execute(
        "SELECT m.*, coalesce(m.has_handicap, g.has_handicap, 0) AS con_handicap,"
        " g.handicap_type AS tipo_handicap"
        " FROM match m JOIN gara g ON g.id = m.gara_id"
        " WHERE m.status IN ('completed', 'validated')"
        " AND coalesce(g.is_prova, 0) = 0 AND coalesce(m.is_trio, 0) = 0"
        " AND coalesce(m.is_multi_set, 0) = 0"
        " AND m.player1_id IS NOT NULL AND m.player2_id IS NOT NULL"
        # A tavolino, con la regola di `Match.is_walkover`: non si è giocato.
        " AND NOT (m.status = 'completed' AND m.winner_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM rack r WHERE r.match_id = m.id"
        " AND coalesce(r.is_deleted, 0) = 0))"
        " AND NOT (coalesce(g.attende_garanzia, 0) = 1 AND ("
        " g.garanzia_fino_al IS NULL OR g.garanzia_fino_al > datetime('now')"
        " OR EXISTS (SELECT 1 FROM gara_contesa c WHERE c.gara_id = g.id)"
        " OR EXISTS (SELECT 1 FROM giudizio_gara v WHERE v.gara_id = g.id"
        " AND v.non_giocata = 1 AND v.user_id IN (m.player1_id, m.player2_id))))"
        " ORDER BY m.ended_at, m.id"
    )


def come_si_e_giocata(partita: sqlite3.Row) -> str:
    """Con quale aiuto per il più debole, perché non tutti si possono togliere.

    Il vantaggio in triangoli si sottrae dal punteggio e lascia triangoli veri.
    Quello concordato al tavolo, di solito la wild ball, cambia il triangolo:
    lì il divario misurato è più piccolo di quello vero.

    Il tipo scritto sulla gara è quello di oggi e può essere cambiato fra un
    turno e l'altro. Dall'ADR-131 la partita porta quello con cui è nata. Per le
    partite di prima decide il vantaggio scritto su di loro: se c'è, i triangoli
    sono veri; se manca in una gara che oggi è in triangoli, non si sa.
    """
    if not partita["con_handicap"]:
        return "alla pari"
    nata_con = _campo(partita, "handicap_type")
    if nata_con is not None:
        return "triangoli" if nata_con.startswith("triangoli") else "al tavolo"
    if partita["player1_handicap"] or partita["player2_handicap"]:
        return "triangoli"
    if str(partita["tipo_handicap"]).startswith("triangoli"):
        return NON_SI_SA
    return "al tavolo"


def divario(
    partite: Sequence[Partita], pesi: Optional[Sequence[float]] = None
) -> Optional[float]:
    """I punti di ELO che spiegano la quota di triangoli vinti dalla prima."""
    pesi = pesi or [1.0] * len(partite)
    vinti = sum(peso * p.vinti for p, peso in zip(partite, pesi))
    persi = sum(peso * p.persi for p, peso in zip(partite, pesi))
    if not vinti or not persi:
        return None
    return motore.SCALA * math.log2(vinti / persi)


def _descrivi_divario(partite: Sequence[Partita]) -> str:
    punti = divario(partite)
    if punti is None or sum(p.triangoli for p in partite) < MIN_TRIANGOLI_DIVARIO:
        return "pochi"
    basso, alto = intervallo(partite, divario)
    return f"{punti:+.0f} ({basso:+.0f}..{alto:+.0f})"


def avversari_per_categoria(
    db: sqlite3.Connection, pool: str, categorie: Dict[int, str]
) -> Dict[int, Tuple[float, float, float]]:
    """I triangoli dell'ELO di ognuno: con pari categoria, con altre, non si sa.

    Un ELO fatto contro altre categorie contiene già una parte del divario, per
    quanti triangoli siano in tutto: conta contro chi, non soltanto quanti.
    """
    conti: Dict[int, List[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for io, lui, triangoli, avversari in db.execute(
        "SELECT a.user_id, b.user_id, a.robustness_increment,"
        " count(*) OVER (PARTITION BY a.id)"
        " FROM match_rating_history a JOIN match_rating_history b"
        " ON b.rating_system = a.rating_system AND b.user_id <> a.user_id"
        " AND (b.match_id = a.match_id"
        " OR b.individual_match_id = a.individual_match_id)"
        " WHERE a.rating_system = ?",
        (pool,),
    ):
        if io not in categorie:
            continue
        if lui not in categorie:
            dove = 2
        else:
            dove = 0 if categorie[lui] == categorie[io] else 1
        # In un trio i triangoli si dividono fra i due avversari.
        conti[io][dove] += triangoli / avversari
    return {uid: (pari, altre, ignote) for uid, (pari, altre, ignote) in conti.items()}


def nomi_delle_categorie(db: sqlite3.Connection) -> Dict[int, str]:
    return {
        r["id"]: (r["name"] or "?").strip().upper()
        for r in db.execute("SELECT id, name FROM categoria")
    }


def ultime_categorie(db: sqlite3.Connection, nomi: Dict[int, str]) -> Dict[int, str]:
    """L'ultima categoria di ognuno, in qualunque gara l'abbia avuta."""
    return {
        r["user_id"]: nomi.get(r["categoria_id"], "?")
        for r in db.execute(
            "SELECT user_id, categoria_id FROM inscription"
            " WHERE categoria_id IS NOT NULL ORDER BY id"
        )
    }


def stampa_categorie(db: sqlite3.Connection, pool: str) -> None:
    """Le categorie a confronto: ELO medio, e le partite che l'ELO non vede."""
    nomi = nomi_delle_categorie(db)
    elo = {
        r["user_id"]: r["rating_value"]
        for r in db.execute(
            "SELECT user_id, rating_value FROM player_rating WHERE rating_system = ?",
            (pool,),
        )
    }
    ultima = ultime_categorie(db, nomi)
    per_nome = defaultdict(list)
    for uid, nome in ultima.items():
        if uid in elo:
            per_nome[nome].append(uid)
    avversari = avversari_per_categoria(db, pool, ultima)
    print("\nPer ultima categoria: ELO medio, e contro chi e' stato fatto")
    print("(massimo = la quota contro altre categorie di chi ne ha di piu')")
    medie = {nome: mean(elo[u] for u in chi) for nome, chi in per_nome.items()}
    for nome, media in sorted(medie.items(), key=lambda v: -v[1]):
        conti = [avversari[u] for u in per_nome[nome] if u in avversari]
        pari, altre, ignote = (sum(c[k] for c in conti) for k in range(3))
        totale = (pari + altre + ignote) or 1
        massimo = max((c[1] / sum(c) for c in conti), default=0)
        print(
            f"  {nome[:12]:12} {len(per_nome[nome]):3} giocatori  {media:.0f}"
            f"  pari cat. {pari / totale:.0%}  altre {altre / totale:.0%}"
            f"  non si sa {ignote / totale:.0%}  (massimo {massimo:.0%})"
        )

    coppie: Dict[Tuple[str, str, str], List[Partita]] = defaultdict(list)
    for m in partite_giocate(db):
        fissate = json.loads(_campo(m, "categories_snapshot") or "{}")
        modo = come_si_e_giocata(m)
        if modo == NON_SI_SA:
            continue
        lati = []
        for uid, vinti in zip((m["player1_id"], m["player2_id"]), triangoli_vinti(m)):
            # Senza handicap le categorie di solito non si assegnano: vale
            # l'ultima che il giocatore ha avuto altrove.
            categoria = nomi.get(fissate.get(str(uid)))
            if categoria is None and modo == "alla pari":
                categoria = ultima.get(uid)
            lati.append((categoria, uid, vinti))
        if any(c is None for c, _, _ in lati) or lati[0][0] == lati[1][0]:
            continue
        (c1, u1, v1), (c2, u2, v2) = sorted(lati, key=lambda lato: str(lato[0]))
        if v1 + v2 <= 0 or min(v1, v2) < 0 or u1 not in elo or u2 not in elo:
            continue
        coppie[(str(c1), str(c2), modo)].append(
            Partita(u1, u2, elo[u1] - elo[u2], v1, v2, 0, True)
        )
    print("\nFra categorie diverse: triangoli vinti dalla prima, e divario in ELO")
    print("(previsto = con l'ELO di oggi; al tavolo = il divario vero e' maggiore)")
    for (c1, c2, modo), partite in sorted(coppie.items()):
        n = sum(p.triangoli for p in partite)
        vinti = sum(p.vinti for p in partite)
        previsti = sum(
            p.triangoli * motore.probabilita_rack(p.differenza, 0) for p in partite
        )
        print(
            f"  {c1[:8]}-{c2[:8]} {modo:9} {len(partite):3} partite {n:4} tr."
            f"  previsto {previsti / n:.0%}  vinti {vinti / n:.0%}"
            f"  divario {_descrivi_divario(partite)}"
        )


def apri(percorso: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{percorso.resolve().as_uri()}?mode=ro", uri=True)


def fotografia(percorso: Path) -> sqlite3.Connection:
    """Una copia in memoria: tutte le letture vedono lo stesso istante.

    Col sito acceso una partita può chiudersi fra una query e l'altra, e il
    file vero resta libero mentre si fanno i conti.
    """
    copia = sqlite3.connect(":memory:")
    vero = apri(percorso)
    try:
        vero.backup(copia)
    finally:
        vero.close()
    copia.row_factory = sqlite3.Row
    return copia


def main(argomenti: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Quanto l'ELO prevede i triangoli")
    parser.add_argument("--database", type=Path, default=PREDEFINITO)
    percorso = parser.parse_args(argomenti).database
    if not percorso.is_file():
        print(f"Nessun database in {percorso}", file=sys.stderr)
        return 1

    db = fotografia(percorso)
    try:
        for pool, nome in (("ELO", "GARE"), ("ELO_GLOBAL", "GARE E SFIDE CONFERMATE")):
            partite, scartate = leggi_partite(db, pool)
            print(f"\n=== {nome}: {len(partite)} partite (scartate {scartate})")
            if not partite:
                continue
            stampa_calibrazione(partite)
            stampa_pendenza(partite)
            stampa_informazione(partite)
            stampa_vantaggio(partite)
            stampa_gruppi(db, pool)
        stampa_categorie(db, "ELO")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
