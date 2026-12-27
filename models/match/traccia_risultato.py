"""La traccia di un risultato cambiato: correzione o azzeramento (ADR-101, ADR-103).

Chi cambia un risultato chiuso scrive una riga `MatchCorrection` **prima** di
toccare la partita, da un posto solo: `lascia_traccia` fotografa turno,
giocatori e punteggio di allora. La riga vale da sola, perché la partita può
sparire dopo: annullare l'avvio di un turno la cancella.
"""

from __future__ import annotations

from typing import Iterable, Optional, Tuple

from models.base import db
from models.status_enum import GaraStatus

from .models import Match, MatchCorrection, MatchCorrectionKind


def dettaglio_set(coppie: Iterable[Tuple[int, int]]) -> Optional[str]:
    """I set come si leggono: «4–1 · 2–4 · 1–4». Nessun set, nessun dettaglio."""
    testo = " · ".join(f"{a}–{b}" for a, b in coppie)
    return testo or None


def lascia_traccia(
    match: Match,
    autore_id: int,
    *,
    tipo: str = MatchCorrectionKind.CORREZIONE,
    note: Optional[str] = None,
    dopo: Tuple[Optional[int], ...] = (None, None),
    dettaglio_dopo: Optional[str] = None,
) -> MatchCorrection:
    """Scrive com'era il risultato e, se c'è, come diventa.

    `dopo` ha un punteggio per giocatore: tre nel trio. Un azzeramento non ne
    ha, perché la partita si rigioca.
    """
    trio = match.trio_match if match.is_trio else None
    prima = (
        trio.player_racks_list if trio else (match.player1_score, match.player2_score)
    )
    giocatori = trio.player_ids if trio else (match.player1_id, match.player2_id)
    set_giocati = sorted(match.sets, key=lambda s: s.set_number)
    traccia = MatchCorrection(
        kind=tipo,
        match_id=match.id,
        gara_id=match.gara_id,
        round_number=match.round_number,
        player1_id=giocatori[0],
        player2_id=giocatori[1],
        player3_id=giocatori[2] if trio else None,
        corrected_by_id=autore_id,
        previous_player1_score=prima[0],
        previous_player2_score=prima[1],
        previous_player3_score=prima[2] if trio else None,
        previous_status=match.status,
        previous_detail=dettaglio_set(
            (s.player1_racks, s.player2_racks) for s in set_giocati
        ),
        new_player1_score=dopo[0],
        new_player2_score=dopo[1],
        new_player3_score=dopo[2] if len(dopo) > 2 else None,
        new_detail=dettaglio_dopo,
        a_gara_conclusa=(
            match.gara is not None and match.gara.status == GaraStatus.COMPLETED.value
        ),
        note=(note or "").strip() or None,
    )
    db.session.add(traccia)
    return traccia


__all__ = ["dettaglio_set", "lascia_traccia"]
