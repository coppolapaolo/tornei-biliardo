"""Chi dirige corregge il vantaggio di partenza di una partita (ADR-131).

Il vantaggio calcolato è una stima. Finché non si è segnato niente il direttore
lo cambia, e la storia della gara tiene il valore di prima, quello nuovo e chi
l'ha cambiato. Dopo il primo triangolo no: cambierebbe una partita già in corso.
"""

from __future__ import annotations

from typing import Any, Optional

from flask_babel import gettext as _

from models.base import db
from models.exceptions import ConflictError, NotFoundError, ValidationError
from models.transaction.manager import transactional

from .models import Match


class VantaggioService:
    @staticmethod
    @transactional(domain="match")
    def correggi(
        match_id: int, player_id: Optional[int], triangoli: int, autore: Any
    ) -> Match:
        """``player_id`` parte da ``triangoli``; zero toglie il vantaggio.

        Raises:
            NotFoundError: la partita non esiste.
            ConflictError: la partita non ha questo handicap, o è cominciata.
            ValidationError: giocatore o numero non validi.
        """
        from models.competition.round_manager import AdvancedRoundManager
        from models.storia.service import StoriaModificheService

        match = db.session.get(Match, match_id)
        if match is None:
            raise NotFoundError(_("Partita non trovata."))
        consentito, motivo = AdvancedRoundManager.can_modify_match(match_id)
        if not consentito:
            raise ConflictError(str(motivo))
        if not match.head_start_editable:
            raise ConflictError(
                _("Il vantaggio si cambia solo prima del primo triangolo.")
            )
        # Con tutti i triangoli di vantaggio si vincerebbe anche perdendoli.
        massimo = match.effective_distance - 1
        if not 0 <= triangoli <= massimo:
            raise ValidationError(
                _("Il vantaggio va da 0 a %(max)s triangoli.", max=massimo)
            )
        if triangoli and player_id not in (match.player1_id, match.player2_id):
            raise ValidationError(_("Scegli chi dei due parte in vantaggio."))

        prima = _in_storia(match)
        match.player1_handicap = triangoli if player_id == match.player1_id else 0
        match.player2_handicap = triangoli if player_id == match.player2_id else 0
        match.player1_score, match.player2_score = match.start_scores
        StoriaModificheService.registra(
            cambi={"vantaggio": (prima, _in_storia(match))},
            gara_id=match.gara_id,
            autore=autore,
        )
        return match


def _in_storia(match: Any) -> str:
    """Il vantaggio dei due, `id:triangoli`, come i punti dello spareggio."""
    return ",".join(
        f"{chi}:{n}"
        for chi, n in zip((match.player1_id, match.player2_id), match.start_scores)
    )
