"""Rigenera ``data/geonames/citta_it.tsv`` dal dump di GeoNames (ADR-088).

Non gira mai in produzione e non scarica niente: legge due file che si
scaricano a mano da https://download.geonames.org/export/dump/ —
``cities500.txt`` (dentro ``cities500.zip``) e ``IT.txt`` (dentro
``alternatenames/IT.zip``) — e scrive l'elenco offline delle città italiane
che la migration ``20261220_citta_e_zona`` carica nel DB.

Il secondo file serve ai nomi: GeoNames scrive i capoluoghi in inglese
(«Rome», «Milan», «Turin»), e i nomi italiani stanno fra i nomi alternativi
con lingua ``it``. Quando c'è, vince quello: è anche il nome ufficiale del
comune («San Lazzaro di Savena» invece di «San Lazzaro»).

Tiene solo l'Italia e solo i **comuni** (sedi comunali e capoluoghi: codici
GeoNames PPLA, PPLA2, PPLA3, PPLA4, PPLC). Le frazioni e i quartieri (PPL,
PPLX) restano fuori: «la città più vicina» deve essere un nome che chi gioca
riconosce come la propria città, non «Circoscrizione VIII».

Uso::

    python scripts/genera_citta_it.py /percorso/cities500.txt /percorso/IT.txt

I dati sono di GeoNames, licenza CC BY 4.0: l'attribuzione sta nel footer
dell'app e in ``data/geonames/LEGGIMI.md``.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from utils.geo import normalizza_nome_citta  # noqa: E402

DESTINAZIONE = RADICE / "data" / "geonames" / "citta_it.tsv"

#: I codici GeoNames che indicano un comune (sede amministrativa).
CODICI_COMUNE = {"PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLC"}

#: Le regioni col nome italiano: GeoNames le dà in inglese («The Marches»).
REGIONI = {
    "01": "Abruzzo",
    "02": "Basilicata",
    "03": "Calabria",
    "04": "Campania",
    "05": "Emilia-Romagna",
    "06": "Friuli Venezia Giulia",
    "07": "Lazio",
    "08": "Liguria",
    "09": "Lombardia",
    "10": "Marche",
    "11": "Molise",
    "12": "Piemonte",
    "13": "Puglia",
    "14": "Sardegna",
    "15": "Sicilia",
    "16": "Toscana",
    "17": "Trentino-Alto Adige",
    "18": "Umbria",
    "19": "Valle d'Aosta",
    "20": "Veneto",
}

INTESTAZIONE = (
    "id",
    "nome",
    "chiave",
    "provincia",
    "regione",
    "latitudine",
    "longitudine",
    "popolazione",
)


def nomi_italiani(sorgente: Path) -> dict[int, str]:
    """Il nome italiano di ogni luogo, dai nomi alternativi di GeoNames.

    Colonne: id, geonameid, lingua, nome, preferito, breve, colloquiale,
    storico. Si scartano i nomi colloquiali e storici; fra quelli rimasti
    vince il preferito, poi il primo.
    """
    candidati: dict[int, list[tuple[bool, str]]] = {}
    with sorgente.open(encoding="utf-8") as f:
        for campi in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(campi) < 8 or campi[2] != "it":
                continue
            if campi[6] == "1" or campi[7] == "1":
                continue
            candidati.setdefault(int(campi[1]), []).append((campi[4] == "1", campi[3]))
    return {
        gid: next((n for pref, n in voci if pref), voci[0][1])
        for gid, voci in candidati.items()
    }


def righe(sorgente: Path, italiani: dict[int, str]):
    with sorgente.open(encoding="utf-8") as f:
        for campi in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(campi) < 15 or campi[8] != "IT" or campi[7] not in CODICI_COMUNE:
                continue
            nome = italiani.get(int(campi[0]), campi[1])
            yield (
                int(campi[0]),
                nome,
                normalizza_nome_citta(nome),
                campi[11],
                REGIONI.get(campi[10], ""),
                round(float(campi[4]), 5),
                round(float(campi[5]), 5),
                int(campi[14] or 0),
            )


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    italiani = nomi_italiani(Path(argv[2]))
    elenco = sorted(righe(Path(argv[1]), italiani), key=lambda r: (r[2], -r[7], r[0]))
    DESTINAZIONE.parent.mkdir(parents=True, exist_ok=True)
    with DESTINAZIONE.open("w", encoding="utf-8", newline="") as f:
        scrittore = csv.writer(f, delimiter="\t", lineterminator="\n")
        scrittore.writerow(INTESTAZIONE)
        scrittore.writerows(elenco)
    print(f"Scritte {len(elenco)} città in {DESTINAZIONE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
