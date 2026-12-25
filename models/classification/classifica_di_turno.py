"""Le righe della classifica di turno seguono i risultati (ADR-097).

Una regola sola: **le righe di un turno esistono se e solo se il turno è
chiuso**. Le scrive chi cambia un risultato, nella stessa transazione; chi
mostra una classifica legge e basta.

Fino al 2026-12-25 le scriveva l'apertura della pagina della gara: se l'ultima
partita la chiudevano i due giocatori, lo schermo in sala restava senza
classifica e il turno dopo non partiva finché qualcuno non apriva la pagina.

`aggiorna_classifiche` è una chiamata diretta e non un ascoltatore
dell'EventBus: il bus cattura gli errori di chi ascolta, mentre qui un errore
deve annullare anche il risultato, perché l'abbinamento del turno dopo legge
queste righe.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING, Dict, List, Set

from models.base import db
from models.caching import cache_invalidate
from models.status_enum import GaraStatus, MatchStatus

if TYPE_CHECKING:
    from models.classification.models import RoundClassification
    from models.competition.models import Gara


@cache_invalidate(tags=["classification", "gara"])
def aggiorna_classifiche(gara_id: int, dal_turno: int = 1) -> None:
    """Riporta le righe di classifica allo stato delle partite.

    Dal turno indicato in poi, perché la classifica di un turno somma i turni
    precedenti. Si può chiamare quante volte si vuole: il risultato dipende
    solo dalle partite. Una gara conclusa non si tocca: le sue posizioni
    portano l'esito dello spareggio, e la correzione dopo la chiusura
    (`correzione_gara_conclusa`) le ricalcola per conto suo.
    """
    from models.classification.gara_classification import (
        StrategyBasedClassificationService,
    )
    from models.classification.models import RoundClassification
    from models.competition.models import Gara

    gara = db.session.get(Gara, gara_id)
    if gara is None or gara.status == GaraStatus.COMPLETED.value:
        return

    db.session.flush()
    da_scrivere = turni_con_classifica(gara)
    RoundClassification.query.filter(
        RoundClassification.gara_id == gara_id,
        RoundClassification.round_number >= dal_turno,
        RoundClassification.round_number.notin_(da_scrivere),
    ).delete()
    servizio = StrategyBasedClassificationService()
    for turno in sorted(t for t in da_scrivere if t >= dal_turno):
        servizio.calculate_round_classification(gara_id, turno)


def turni_con_classifica(gara: "Gara") -> Set[int]:
    """I turni chiusi e, nella formula casuale, la classifica complessiva.

    La complessiva sta sul turno più alto e si aggiorna a ogni partita, perché
    lì i turni nascono tutti all'avvio e si giocano intrecciati.
    """
    stati = _stati_per_turno(gara.id)
    turni = {t for t, s in stati.items() if all(map(MatchStatus.is_finished, s))}
    if gara.should_update_classification_on_match_complete() and any(
        MatchStatus.is_finished(stato) for s in stati.values() for stato in s
    ):
        turni.add(max(stati))
    return turni


def classifica_corrente(gara_id: int) -> List["RoundClassification"]:
    """La classifica più recente della gara, vuota se nessun turno è chiuso.

    Il turno 0 è la classifica di partenza (`SeedingService`): serve agli
    abbinamenti e non è un risultato da mostrare.
    """
    from models.classification.models import RoundClassification

    turno = (
        db.session.query(db.func.max(RoundClassification.round_number))
        .filter(
            RoundClassification.gara_id == gara_id,
            RoundClassification.round_number > 0,
        )
        .scalar()
    )
    if turno is None:
        return []
    return RoundClassification.ordered_for_display(gara_id, turno)


def _stati_per_turno(gara_id: int) -> Dict[int, List[str]]:
    from models.match.models import Match

    stati: Dict[int, List[str]] = defaultdict(list)
    for turno, stato in db.session.query(Match.round_number, Match.status).filter(
        Match.gara_id == gara_id, Match.round_number.isnot(None)
    ):
        stati[turno].append(stato)
    return stati


__all__ = ["aggiorna_classifiche", "classifica_corrente", "turni_con_classifica"]
