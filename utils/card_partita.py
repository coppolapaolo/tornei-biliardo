# utils/card_partita.py
"""I rifiuti e l'evento live comuni agli stepper della card del direttore.

Tre endpoint segnano dalla card — la partita a due (`punteggio_partita`), il
trio (`trio_punteggio`) e il set in corso di una partita a set
(`set_punteggio`) — e devono rifiutare le stesse cose con gli stessi codici:
una partita chiusa si cambia solo con la correzione o dal segnapunti (409),
un turno bloccato non si tocca (409), un tocco partito da un punteggio che nel
frattempo e' cambiato non lo riscrive (409). Nascondere gli stepper non basta: e' la
route che rifiuta (rilievo della revisione automatica sulla PR #349).
"""

from __future__ import annotations

from typing import Optional, Sequence

from flask import jsonify, request
from flask_babel import gettext as _

from models.status_enum import MatchStatus
from models.live_event import emit_gara_event


def rifiuto_punteggio_card(match, messaggio_chiusa: Optional[str] = None):
    """La risposta JSON di rifiuto, o `None` se la card puo' segnare."""
    from models.competition.round_manager import AdvancedRoundManager

    if MatchStatus.is_finished(match.status):
        errore = messaggio_chiusa or _(
            "La partita è chiusa: si cambia con «Correggi il risultato»."
        )
        return jsonify({"success": False, "error": str(errore)}), 409
    consentito, motivo = AdvancedRoundManager.can_modify_match(match.id)
    if not consentito:
        return jsonify({"success": False, "error": str(motivo)}), 409
    return None


def rifiuto_punteggio_superato(attuali: Sequence[int]):
    """La risposta JSON se il tocco parte da un punteggio superato, o `None`.

    La card manda il punteggio intero, non un incremento: se intanto un
    giocatore ha segnato dal telefono, scriverlo cancellerebbe il suo triangolo
    (gara di prova del 27/12/2026). Per questo dice in `da` («3,1») da quale
    punteggio e' partita, e col rifiuto riceve in `punti` quello vero. Senza
    `da`, una pagina aperta da prima dell'aggiornamento, si segna come allora.
    """
    partenza = request.form.get("da")
    if partenza is None or partenza == ",".join(str(p) for p in attuali):
        return None
    errore = _(
        "Il punteggio è cambiato nel frattempo: ora è %(punteggio)s. "
        "Se serve, ripeti il tocco.",
        punteggio="-".join(str(p) for p in attuali),
    )
    return (
        jsonify({"success": False, "error": errore, "punti": list(attuali)}),
        409,
    )


def rifiuto_del_dominio(errore: Exception):
    """Un rifiuto del servizio in JSON: 409 per un conflitto, 400 altrimenti.

    Le card distinguono solo due casi — «non si puo' piu'» e «punteggio non
    valido» — come `punteggio_partita`: un `ValidationError` qui e' un 400, non
    il 422 della tassonomia generale.
    """
    from models.exceptions import ConflictError

    stato = 409 if isinstance(errore, ConflictError) else 400
    return jsonify({"success": False, "error": str(errore)}), stato


def annuncia_punteggio(match, autore_id: int, **extra) -> None:
    """L'evento live del punteggio, con `autore`.

    La pagina di chi ha toccato lo riceve come tutte, e grazie ad `autore` non
    si ricarica per un fatto che la card ha gia' mostrato. Alla chiusura
    l'evento e' `match_completed`, e li' la pagina si ricarica comunque: il
    tavolo passa a un'altra partita.
    """

    if not match.gara_id:
        return
    emit_gara_event(
        match.gara_id,
        (
            "match_completed"
            if MatchStatus.is_finished(match.status)
            else "match_updated"
        ),
        {
            "match_id": match.id,
            "player1_score": match.player1_score,
            "player2_score": match.player2_score,
            "winner_id": match.winner_id,
            "autore": autore_id,
            **extra,
        },
    )


__all__ = [
    "annuncia_punteggio",
    "rifiuto_del_dominio",
    "rifiuto_punteggio_card",
    "rifiuto_punteggio_superato",
]
