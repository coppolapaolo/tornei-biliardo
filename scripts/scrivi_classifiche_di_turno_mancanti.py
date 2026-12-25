r"""Scrive le classifiche di turno che mancano nelle gare già giocate.

**Perché serve.** Fino ad ADR-097 le righe di `round_classification` le
scriveva l'apertura della pagina della gara. Un turno chiuso di una gara che
nessuno ha più aperto può esserne rimasto senza, e da quando la pagina legge
soltanto non le scriverebbe più nessuno.

**Perché non è una migration.** Una classifica non si ricava con l'SQL: dipende
dal sistema della gara, dalla catena degli spareggi e dal tabellone, e la
calcola `StrategyBasedClassificationService`. Una migration che chiamasse i
servizi di oggi si romperebbe al primo cambio di schema successivo. E una riga
nuova può comparire in una classifica già comunicata: si guarda l'elenco prima
di scrivere.

**Cosa NON tocca.** I turni che hanno già delle righe restano come sono.

Usage:
    python scripts/scrivi_classifiche_di_turno_mancanti.py              # dry-run
    python scripts/scrivi_classifiche_di_turno_mancanti.py --apply      # scrive
    python scripts/scrivi_classifiche_di_turno_mancanti.py --gara 12

    # sulla copia del database, per vedere prima cosa succede
    venv/bin/python scripts/scrivi_classifiche_di_turno_mancanti.py \
        --database sqlite:////tmp/prova.db

In produzione `--apply` va lanciato con la web app su **Disabled** (SQLite su
NFS), e con l'interprete del venv:

    venv/bin/python scripts/scrivi_classifiche_di_turno_mancanti.py
"""

import argparse
import logging
import os
import sys
from typing import List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
# La radice per `app` e `models`, `scripts/` per `prod_env`: anche quando il
# file viene caricato per path, come fanno i test.
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.dirname(_HERE))

from prod_env import bootstrap_and_create_app  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


def turni_mancanti(gara_id: Optional[int] = None) -> List[Tuple[int, List[int]]]:
    """Per ogni gara, i turni che dovrebbero avere una classifica e non l'hanno."""
    from models.classification.classifica_di_turno import turni_con_classifica
    from models.classification.models import RoundClassification
    from models.competition.models import Gara

    gare = Gara.query.order_by(Gara.id)
    if gara_id is not None:
        gare = gare.filter(Gara.id == gara_id)

    mancanti = []
    for gara in gare:
        attesi = turni_con_classifica(gara)
        if attesi and gara.should_update_classification_on_match_complete():
            # Nella formula casuale conta la sola complessiva: i turni
            # intermedi non li mostra e non li legge nessuno.
            attesi = {max(attesi)}
        presenti = {
            turno
            for (turno,) in RoundClassification.query.filter_by(gara_id=gara.id)
            .with_entities(RoundClassification.round_number)
            .distinct()
        }
        if attesi - presenti:
            mancanti.append((gara.id, sorted(attesi - presenti)))
    return mancanti


def scrivi(mancanti: List[Tuple[int, List[int]]]) -> None:
    """Calcola i turni indicati, con lo stesso servizio dell'applicazione."""
    from models.base import db
    from models.classification.gara_classification import (
        StrategyBasedClassificationService,
    )
    from models.competition.spareggio_service import SpareggioService

    servizio = StrategyBasedClassificationService()
    for gara_id, turni in mancanti:
        for turno in turni:
            servizio.calculate_round_classification(gara_id, turno)
        # L'ultimo turno di una gara finita allo spareggio ne porta l'esito.
        SpareggioService.reapply_final_positions_if_resolved(gara_id)
    db.session.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Scrive le righe.")
    parser.add_argument("--gara", type=int, help="Limita a una gara.")
    parser.add_argument(
        "--database", help="URI SQLAlchemy alternativo, per la prova su una copia"
    )
    args = parser.parse_args()
    if args.database:
        # Prima dell'app: `Config` legge le variabili d'ambiente all'avvio.
        os.environ["DATABASE_URL"] = args.database

    app = bootstrap_and_create_app()
    with app.app_context():
        from models.base import db
        from models.competition.models import Gara

        mancanti = turni_mancanti(args.gara)
        if not mancanti:
            logger.info("Nessuna classifica di turno mancante.")
            return 0

        for gara_id, turni in mancanti:
            gara = db.session.get(Gara, gara_id)
            logger.info(
                "gara %d «%s» (%s): turni %s",
                gara_id,
                gara.name if gara else "?",
                gara.status if gara else "?",
                ", ".join(map(str, turni)),
            )
        if args.apply:
            scrivi(mancanti)
            logger.info("Classifiche scritte per %d gare.", len(mancanti))
        else:
            logger.info("Dry-run: nulla è stato scritto. Rilancia con --apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
