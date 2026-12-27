"""Corregge un risultato in una gara GIÀ CONCLUSA, dalla console.

Dal 2026-12-27 si fa dall'app: la matita accanto alla partita, con l'anteprima
di quello che cambia (ADR-104). Questo script chiama lo stesso servizio e
serve quando l'app non basta, per esempio per provare su una copia del
database.

    # 1. ELENCO delle partite della gara, per trovare l'id e l'ordine dei
    #    giocatori (la gara si indica con l'id o con lo slug dell'indirizzo)
    venv/bin/python scripts/correggi_risultato_gara_conclusa.py \\
        --gara ronin-cup-2-gara-3 --elenca

    # 2. PROVA: fa la correzione vera e poi la annulla. Il punteggio è
    #    nell'ordine giocatore1-giocatore2 dell'elenco; nel trio sono tre
    #    numeri
    venv/bin/python scripts/correggi_risultato_gara_conclusa.py \\
        --partita 1234 --punteggio 3-2 --by <ID_ADMIN> \\
        --database sqlite:////tmp/prova.db

    # 3. ESECUZIONE sul database vero (web app su Disabled, backup fresco)
    venv/bin/python scripts/correggi_risultato_gara_conclusa.py \\
        --partita 1234 --punteggio 3-2 --by <ID_ADMIN> \\
        --nota "segnalato dai giocatori" --commit

Il backup di SQLite per il punto 2 è sicuro anche a sito acceso, un `cp` del
file no: `sqlite3 instance/billiard_campionato.db ".backup /tmp/prova.db"`.

⚠️  IN PRODUZIONE VA ESEGUITO CON LA WEB APP SU **Disabled**, e riabilitata
subito dopo: lo storage di PythonAnywhere è NFS e SQLite non regge scritture
concorrenti.
"""

import argparse
import logging
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# Servono entrambe: la radice del progetto (per `app`, `models`) e la cartella
# scripts (per `prod_env`). La radice va inserita per ultima, così resta davanti.
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.dirname(_HERE))

from prod_env import PRODUCTION_REQUIRED, bootstrap_and_create_app  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(message)s")


def _punteggio(testo: str):
    try:
        punti = [int(p) for p in testo.replace("–", "-").split("-")]
    except ValueError:
        punti = []
    if len(punti) not in (2, 3):
        raise argparse.ArgumentTypeError("il punteggio si scrive così: 3-2")
    return punti


def _trova_gara(db, Gara, valore: str):
    if valore.isdigit():
        return db.session.get(Gara, int(valore))
    return Gara.query.filter_by(slug=valore).first()


def _elenca(gara, Match) -> None:
    print(f"Gara {gara.id} «{gara.display_name}» — stato {gara.status}\n")
    partite = (
        Match.query.filter_by(gara_id=gara.id)
        .order_by(Match.round_number, Match.id)
        .all()
    )
    turno = None
    for m in partite:
        if m.round_number != turno:
            turno = m.round_number
            print(f"Turno {turno}")
        if m.is_bye:
            nome = m.player1.username if m.player1 else "?"
            print(f"  partita {m.id:>6}  {nome} — X")
            continue
        p1 = m.player1.username if m.player1 else "?"
        p2 = m.player2.username if m.player2 else "?"
        print(
            f"  partita {m.id:>6}  giocatore1 {p1}  {m.player1_score}-"
            f"{m.player2_score}  giocatore2 {p2}"
        )


def _tabella(titolo, righe, colonne) -> None:
    print(f"\n  {titolo}")
    if not righe:
        print("    (vuota)")
        return
    print("    " + "  ".join(colonne))
    for riga in righe:
        print("    " + "  ".join(str(v) for v in riga))


def _stampa(esito) -> None:
    prima, dopo = esito.vincitori
    print(f"Vincitore della gara: {prima} → {dopo}")
    colonne = ("pos", "era", "giocatore", "vinte", "diff")
    for titolo, coppie in (
        ("CLASSIFICA DELLA GARA", esito.classifica),
        ("CLASSIFICA DEL CAMPIONATO, chi cambia", esito.generale),
    ):
        _tabella(
            titolo,
            [
                (r.posizione, era.posizione if era else "—", r.nome, r.vinte)
                + (r.differenza,)
                for era, r in coppie
            ],
            colonne,
        )
    _tabella("ELO CHE CAMBIA", esito.elo, ("giocatore", "prima", "dopo"))
    for avviso in esito.avvisi:
        print(f"\n  - {avviso}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--gara", help="id o slug della gara (con --elenca)")
    parser.add_argument("--elenca", action="store_true", help="elenca le partite")
    parser.add_argument("--partita", type=int, help="id della partita da correggere")
    parser.add_argument(
        "--punteggio", type=_punteggio, help="giocatore1-giocatore2, per esempio 3-2"
    )
    parser.add_argument("--by", type=int, help="id dell'admin che corregge")
    parser.add_argument("--nota", default=None, help="perché si corregge")
    parser.add_argument(
        "--commit", action="store_true", help="scrive davvero (default: prova)"
    )
    parser.add_argument(
        "--database", help="URI SQLAlchemy alternativo, per la prova su una copia"
    )
    args = parser.parse_args()

    if args.elenca and not args.gara:
        parser.error("--elenca vuole --gara")
    if not args.elenca and not (args.partita and args.punteggio and args.by):
        parser.error("servono --partita, --punteggio e --by (oppure --gara --elenca)")

    if args.database:
        # Prima di costruire l'app: la config legge l'ambiente all'avvio.
        os.environ["DATABASE_URL"] = args.database

    # L'app si costruisce DOPO aver caricato le env (test_script_import_order).
    app = bootstrap_and_create_app(required=PRODUCTION_REQUIRED + ("ENCRYPTION_KEY",))

    from models import db
    from models.competition.models import Gara
    from models.match.correction_service import MatchCorrectionService
    from models.match.correzione_gara_conclusa import anteprima
    from models.match.models import Match

    # `test_request_context`: le frasi tradotte vogliono la lingua di qualcuno.
    with app.test_request_context():
        print(f"Database: {app.config.get('SQLALCHEMY_DATABASE_URI')}\n")
        if args.elenca:
            gara = _trova_gara(db, Gara, args.gara)
            if gara is None:
                print(f"Gara «{args.gara}» non trovata")
                return 1
            _elenca(gara, Match)
            return 0

        p1, p2, p3 = (args.punteggio + [None])[:3]
        try:
            esito = anteprima(args.partita, p1, p2, args.by, player3_score=p3)
            if args.commit:
                MatchCorrectionService.correct_result(
                    args.partita, p1, p2, args.by, note=args.nota, player3_score=p3
                )
        except ValueError as motivo:
            print(f"Correzione NON fatta, niente è stato scritto.\nMotivo: {motivo}")
            return 1

        print("ESEGUITO" if args.commit else "PROVA: niente è stato scritto")
        _stampa(esito)
    return 0


if __name__ == "__main__":
    sys.exit(main())
