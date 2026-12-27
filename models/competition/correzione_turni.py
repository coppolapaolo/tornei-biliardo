"""Dove arriva la correzione di un risultato, turno per turno (SPECIFICHE.md,
«Correggere un risultato»).

Azzerare e correggere non sono la stessa domanda. Azzerare riapre la partita, e
in un turno superato lascerebbe un buco sotto turni già giocati: lo decide
`AdvancedRoundManager.can_modify_match`, che si ferma al turno corrente.
Correggere va da un risultato chiuso a un altro risultato chiuso, con la sua
traccia: un dato sbagliato non deve restare sbagliato perché il turno dopo è
partito. Gli abbinamenti già fatti restano quelli.

Il limite è ciò che il turno dopo ha **già preso** da quel risultato e che
nessun ricalcolo può ridare: nel tabellone chi è passato, nei gironi chi si è
qualificato.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from flask_babel import gettext as _

from models.base import db
from models.matchmaking.configuration import BRACKET_STRATEGIES, MatchmakingStrategy


@dataclass(frozen=True)
class PerimetroCorrezione:
    """Se in un turno si corregge, e che cosa resta fermo."""

    consentita: bool
    #: Perché no: testo per chi si vede rifiutare la correzione.
    motivo: str = ""
    #: Il turno dopo è già partito: la classifica cambia, gli abbinamenti no.
    turno_superato: bool = False
    #: Chi ha vinto è già passato al turno dopo: si corregge solo il punteggio.
    vincitore_fissato: bool = False


def negata(motivo: Any) -> PerimetroCorrezione:
    return PerimetroCorrezione(consentita=False, motivo=str(motivo))


def perimetro_correzione(gara: Any, round_number: int) -> PerimetroCorrezione:
    """Cosa si può correggere nelle partite chiuse di questo turno."""
    from models.competition.fase_finale_service import e_della_fase_finale
    from models.competition.round_manager import AdvancedRoundManager, RoundLockStatus

    motivo = AdvancedRoundManager.motivo_risultati_fermi(gara)
    if motivo:
        return negata(motivo)

    stato = AdvancedRoundManager.get_round_lock_status(gara.id, round_number)
    if stato == RoundLockStatus.UNLOCKED:
        return PerimetroCorrezione(consentita=True)

    if gara.matchmaking_strategy in BRACKET_STRATEGIES or e_della_fase_finale(
        gara, round_number
    ):
        return PerimetroCorrezione(
            consentita=True, turno_superato=True, vincitore_fissato=True
        )
    if _fase_finale_partita(gara):
        return negata(
            _(
                "La fase finale è già partita con i qualificati dei gironi. Per "
                "correggere un girone annulla prima l'avvio della fase finale."
            )
        )
    return PerimetroCorrezione(consentita=True, turno_superato=True)


def _fase_finale_partita(gara: Any) -> bool:
    from models.competition.fase_finale_service import e_della_fase_finale
    from models.match.models import Match

    if gara.matchmaking_strategy != MatchmakingStrategy.ROUND_ROBIN.value:
        return False
    ultimo = (
        db.session.query(db.func.max(Match.round_number))
        .filter(Match.gara_id == gara.id)
        .scalar()
    )
    return e_della_fase_finale(gara, ultimo)


__all__ = ["PerimetroCorrezione", "negata", "perimetro_correzione"]
