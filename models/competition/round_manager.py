"""
Module: models/competition/round_manager.py
Purpose: Advanced round management with locking and state control
"""

from __future__ import annotations

from typing import Dict, Any, Optional, Tuple
from enum import Enum

from flask_babel import lazy_gettext as _, ngettext

from models.base import db
from models.competition.models import Gara
from models.exceptions import NotFoundError
from models.match.models import Match, MatchCorrectionKind
from models.match.traccia_risultato import lascia_traccia
from models.status_enum import GaraStatus, MatchStatus
from models.classification.models import RoundClassification
from models.storia.service import StoriaModificheService
from models.tiebreaker.models import Tiebreaker, TiebreakerStatus
from models.transaction.manager import transactional


class RoundLockStatus(Enum):
    """Round lock status for advanced management."""

    UNLOCKED = "unlocked"
    LOCKED = "locked"


class AdvancedRoundManager:
    """Advanced round management with locking and modification control."""

    @staticmethod
    def get_round_lock_status(gara_id: int, round_number: int) -> RoundLockStatus:
        """Determine the lock status of a specific round.

        Business Rule: Match modification is allowed based on strategy behavior
        configured in models/matchmaking/configuration.py (StrategyBehaviorConfig).

        Strategies with supports_round_locking=True (Amalfi, Round-Robin, Elimination):
        - Only the current active round (highest with matches) is unlocked
        - Past rounds are locked to maintain historical integrity

        Strategies with supports_round_locking=False (Random):
        - ALL rounds are unlocked (matches can be played in any order)
        - This is because Random creates all rounds at startup
        """
        gara = db.session.get(Gara, gara_id)
        if not gara:
            raise ValueError(str(_("Gara %(id)s non trovata", id=gara_id)))

        # Return special lock status for non-playing gare (with reason encoded)
        if gara.status != GaraStatus.PLAYING.value:
            # Return LOCKED but caller can check gara.status for reason
            return RoundLockStatus.LOCKED

        # Check strategy behavior for round locking support
        # Uses gara.supports_round_locking() which delegates to StrategyBehaviorConfig
        if not gara.supports_round_locking():
            return RoundLockStatus.UNLOCKED

        # Strategies with round locking: only the active round is unlocked
        # Find the highest round that has matches (the actual active round)
        highest_round_with_matches = (
            db.session.query(db.func.max(Match.round_number))
            .filter(Match.gara_id == gara_id)
            .scalar()
        ) or 0

        # The active round is the highest round with matches
        # This is what should be unlocked
        active_round = highest_round_with_matches

        # Fallback: if gara.current_round is higher (shouldn't happen normally),
        # use it instead
        if gara.current_round > active_round:
            active_round = gara.current_round

        # Unlock only the active round
        if round_number == active_round:
            return RoundLockStatus.UNLOCKED

        return RoundLockStatus.LOCKED

    @staticmethod
    def _messaggio_turno_bloccato() -> str:
        # Il messaggio dice anche **come uscirne**: un turno superato non si
        # riapre, ma un punteggio sbagliato si corregge (`correzione_turni`).
        # Senza la seconda frase chi legge sa solo di non poter fare quel che
        # voleva, e la partita resta lì (issue #90).
        return str(
            _(
                "Il turno successivo è già iniziato: questa partita non si "
                "riapre più. Se il punteggio è sbagliato, il direttore lo "
                "cambia con «Correggi il risultato»."
            )
        )

    @staticmethod
    def motivo_turno_superato(match: Match) -> Optional[str]:
        """Perché la partita sta in un turno ormai superato, o `None`.

        Il ritiro ha piu' strade: il direttore dal menu della partita, il
        giocatore dal suo telefono, il trio da una parte e dall'altra. Dal
        2026-09-13 un turno superato non si tocca da nessuna di queste, e la
        domanda sta qui perche' ognuna la faccia allo stesso modo.

        Guarda solo le gare in corso. Fuori, lo stato della gara ha i suoi
        rifiuti; e `get_round_lock_status` risponde LOCKED a qualunque gara non
        in corso, che per il ritiro vorrebbe dire un motivo sbagliato.
        """
        if not match.gara_id:
            return None
        gara = db.session.get(Gara, match.gara_id)
        if gara is None or gara.status != GaraStatus.PLAYING.value:
            return None
        stato = AdvancedRoundManager.get_round_lock_status(
            match.gara_id, match.round_number
        )
        if stato == RoundLockStatus.LOCKED:
            return AdvancedRoundManager._messaggio_turno_bloccato()
        return None

    @staticmethod
    def can_modify_match(match_id: int) -> Tuple[bool, str]:
        """Check if a match can be modified based on round locking rules."""
        match = db.session.get(Match, match_id)
        if not match:
            return False, str(_("Partita non trovata"))

        # Handle matches without gara (standalone)
        if not match.gara_id:
            return True, ""  # Standalone matches are always modifiable

        gara = db.session.get(Gara, match.gara_id)
        if not gara:
            return False, str(_("Gara non trovata"))

        # Prima lo stato della gara e lo spareggio: dicono di più del turno.
        blocked_reason = AdvancedRoundManager.motivo_risultati_fermi(gara)
        if blocked_reason:
            return False, blocked_reason

        lock_status = AdvancedRoundManager.get_round_lock_status(
            match.gara_id, match.round_number
        )

        if lock_status == RoundLockStatus.LOCKED:
            return False, AdvancedRoundManager._messaggio_turno_bloccato()

        return True, ""

    @staticmethod
    def motivo_risultati_fermi(gara: Gara) -> Optional[str]:
        """Perché nella gara non si tocca nessun risultato, o `None`.

        Vale per chi azzera e per chi corregge: la gara non è in corso, o uno
        spareggio l'ha già certificata. Qualsiasi tiebreaker in stato !=
        CANCELLED ferma i risultati (ADR-026): il direttore deve prima
        annullare lo spareggio.
        """
        motivo = AdvancedRoundManager._status_blocks_modification(gara)
        if motivo:
            return motivo
        if AdvancedRoundManager._gara_has_active_tiebreaker(gara.id):
            return str(
                _(
                    "Gara certificata da spareggio: annulla prima lo "
                    "spareggio per modificare le partite"
                )
            )
        return None

    @staticmethod
    def _status_blocks_modification(gara: Gara) -> Optional[str]:
        """Motivo per cui lo stato della gara vieta di toccare i match, o None.

        Unica fonte per `can_modify_match` (reset singolo) e `cancel_round`
        (cancellazione turno): finché il controllo viveva solo nel primo,
        durante lo spareggio il director non poteva resettare un match ma
        poteva cancellare il turno che lo conteneva — e `cancel_round`
        funzionava perfino a gara conclusa.

        `AWAITING_SSR` ha un messaggio dedicato: ADR-026 tratta lo spareggio
        come certificazione dei risultati. La via d'uscita è concludere lo
        spareggio (Termina Gara), non riaprire la gara — non esiste una
        transizione `awaiting_ssr → playing`.
        """
        if gara.status == GaraStatus.PLAYING.value:
            return None
        if gara.status == GaraStatus.AWAITING_SSR.value:
            return str(
                _(
                    "Gara in fase di spareggio (SSR): concludi lo spareggio "
                    "prima di modificare i risultati"
                )
            )
        if gara.status == GaraStatus.COMPLETED.value:
            return str(_("La gara è già completata"))
        if gara.status == GaraStatus.INSCRIPTION.value:
            return str(_("La gara è ancora in fase di iscrizione"))
        return str(_("La gara non è in corso (stato: %(status)s)", status=gara.status))

    @staticmethod
    def _gara_has_active_tiebreaker(gara_id: int) -> bool:
        """True se la gara ha almeno un `Tiebreaker` non-CANCELLED.

        Implementa la semantica ADR-026 "SSR certifica i risultati":
        finché esiste uno spareggio non annullato, i match non possono
        essere modificati né il round cancellato. Usato sia da
        `can_modify_match` (single-match reset) che da `cancel_round`
        (round cancellation) per coerenza.

        Scope del blocco:
        - `Tiebreaker.gara_id == gara_id` — spareggio di gara (SSR/rally)
        - `Tiebreaker.campionato_id == gara.campionato_id` se la gara
          appartiene a un campionato — spareggio campionato-level
          (playoff match fra gare) ancora non annullato: modificare
          un match della gara sottostante invaliderebbe la ranking che
          ha portato al playoff
        """
        gara = db.session.get(Gara, gara_id)
        if not gara:
            return False

        filters = [Tiebreaker.gara_id == gara_id]
        if gara.campionato_id is not None:
            filters.append(Tiebreaker.campionato_id == gara.campionato_id)

        return (
            db.session.query(Tiebreaker.id)
            .filter(
                db.or_(*filters),
                Tiebreaker.status != TiebreakerStatus.CANCELLED.value,
            )
            .first()
            is not None
        )

    @staticmethod
    @transactional(domain="competition")
    def reset_match_with_validation(
        match_id: int, gara_id: Optional[int] = None, *, autore_id: int
    ) -> Tuple[bool, str]:
        """Reset a match with validation, classification updates and round progression.

        ``gara_id``: la gara su cui chi chiama ha verificato il permesso. Se è
        indicata, la partita deve appartenerle: altrimenti è «non trovata»
        (``NotFoundError``), come per un id inesistente.

        ``autore_id``: chi azzera. Se la partita aveva un punteggio, resta
        scritto nella traccia insieme al suo nome (ADR-103).

        Business Rules:
        - Validates round locking: blocked if subsequent rounds exist
        - Recalculates all classifications for affected rounds
        - Updates round progression (may decrement current_round)
        - Respects table_assignment for match state

        Returns:
            Tuple[bool, str]: (success, message)
                success=False if round is locked or error occurs
                message contains reason for failure or success confirmation

        Use Case 8 Requirement:
            Match modification blocked when subsequent rounds exist
            to maintain tournament integrity.
        """
        from models.match.services import RackService

        match = db.session.get(Match, match_id)
        if not match:
            return False, str(_("Partita non trovata"))
        if gara_id is not None and match.gara_id != gara_id:
            raise NotFoundError(str(_("Partita non trovata in questa gara")))

        # Always validate modification permission (no override)
        can_modify, reason = AdvancedRoundManager.can_modify_match(match_id)
        if not can_modify:
            return False, reason

        if match.has_scored_racks or MatchStatus.is_finished(match.status):
            lascia_traccia(match, autore_id, tipo=MatchCorrectionKind.AZZERAMENTO)

        # Reset the match (e la classifica del suo turno, ADR-097)
        RackService.reset_match_complete(match_id)

        # Update round progression if needed
        AdvancedRoundManager._update_round_progression_after_reset(
            match.gara_id, match.round_number
        )

        # Transaction managed by @transactional decorator
        return True, str(_("Partita azzerata"))

    @staticmethod
    @transactional(domain="competition")
    def cancel_round(
        gara_id: int, round_number: int, autore: Any = None
    ) -> Tuple[bool, str]:
        """Cancel an entire round with proper validation.

        Business Rules:
        - Can only cancel current round or future rounds
        - Cannot cancel if matches have partial results
        - Deletes all matches and racks in the round
        - Recalculates classifications for previous rounds

        Returns:
            Tuple[bool, str]: (success, message)
        """
        gara = db.session.get(Gara, gara_id)
        if not gara:
            return False, str(_("Gara non trovata"))

        # Stesso gate di stato di can_modify_match: cancellare un turno è una
        # modifica dei risultati a tutti gli effetti, e senza questo controllo
        # era la scorciatoia per aggirare il blocco sul reset single-match.
        blocked_reason = AdvancedRoundManager._status_blocks_modification(gara)
        if blocked_reason:
            return False, blocked_reason

        # ADR-026: uno spareggio attivo certifica la gara. cancel_round
        # cancellerebbe tutti i match del round — incoerente con il blocco
        # del reset single-match. Il director deve annullare lo spareggio
        # prima di poter cancellare qualsiasi round.
        if AdvancedRoundManager._gara_has_active_tiebreaker(gara.id):
            return (
                False,
                str(
                    _(
                        "Gara certificata da spareggio: annulla prima lo "
                        "spareggio per cancellare il turno"
                    )
                ),
            )

        # Only allow canceling the current round or higher
        if round_number < gara.current_round:
            return False, str(
                _("Non puoi cancellare un turno precedente a quello corrente")
            )

        # Get all matches in the round
        round_matches = Match.query.filter_by(
            gara_id=gara_id, round_number=round_number
        ).all()

        if not round_matches:
            return False, str(
                _("Nessuna partita nel turno %(turno)s", turno=round_number)
            )

        # Check if any matches have partial results (ADR-026 extended scope).
        # A match "has partial results" only when at least one player has won
        # a rack (score > 0). Both `None` and `0` mean "no result": `None` for
        # never-played matches (column nullable until first flush), `0` for
        # reset matches (reset_match_complete zeroes scores, preserving pair
        # per ADR-026). Previous check `is not None` incorrectly blocked
        # cancel_round on reset matches, which reset_match_complete had
        # worked around by pre-cleaning encounters — a workaround removed
        # by ADR-026.
        # Bye matches are excluded: whatever the bye carries in
        # `player1_score` is a persistence convention for the classification
        # machinery, not a user-entered result. Conceptually the bye is always
        # "in initial state" (no racks to play), so it does not count as a
        # partial result.
        # Dal 2026-08-23 quel punteggio è `0` (SPECIFICHE.md righe 64 e 71, era
        # `round_distance`), quindi un bye non supererebbe comunque il test
        # `has_scored_racks`. L'esclusione esplicita resta perché la ragione non è il
        # valore ma la natura del bye: regge anche per la variante con
        # challenge, dove il punteggio torna a essere diverso da zero.
        # Walkovers (2-player forfeit, trio walkover) remain included — they
        # represent human actions (iscritto forfeit) and must be reset
        # deliberately before round cancellation.
        matches_with_results = [
            m for m in round_matches if not m.is_bye and m.has_scored_racks
        ]
        if matches_with_results:
            return (
                False,
                str(
                    _(
                        "Alcune partite hanno già risultati parziali: azzerale "
                        "prima di cancellare il turno."
                    )
                ),
            )

        StoriaModificheService.registra_turno_annullato(gara_id, round_number, autore)

        # Delete all matches in the round
        from models.match.avvisi_turno import dimentica_i_turni
        from models.match.state_service import MatchStateService

        dimentica_i_turni(gara_id, [round_number])

        for match in round_matches:
            # Annulla i delta di rating PRIMA di eliminare il match (le righe
            # match_rating_history cascano col match, ma l'Elo applicato no).
            # Di norma è un no-op: cancel_round richiede match senza risultati,
            # quindi già resettati → history già annullata al reset. Difensivo
            # per i casi in cui un match rated finisse qui senza reset.
            MatchStateService.emit_reopened_event(match)

            # Delete associated racks first (bulk delete via query)
            from models.match.models import Rack

            Rack.query.filter_by(match_id=match.id).delete()
            db.session.delete(match)

        # Delete classifications for this round
        RoundClassification.query.filter_by(
            gara_id=gara_id, round_number=round_number
        ).delete()

        # Delete PlayerEncounters for this round to maintain anti-rematch consistency
        from models.classification.models import PlayerEncounter

        PlayerEncounter.delete_round_encounters(gara_id, round_number)

        # Update gara current round if we cancelled the current round
        if round_number == gara.current_round:
            gara.current_round = max(0, round_number - 1)

            # Update gara status if going back to round 0
            if gara.current_round == 0:
                gara.status = GaraStatus.INSCRIPTION.value

                # Gara di playoff: gli inviti chiusi dall'avvio tornano in attesa.
                if gara.playoff_config_id:
                    from models.playoff.services import PlayoffService

                    PlayoffService.riapri_inviti_all_annullo(gara)

        # Transaction managed by @transactional decorator
        return True, str(_("Turno %(turno)s cancellato", turno=round_number))

    @staticmethod
    @transactional(domain="competition")
    def bulk_reset_round_matches(
        gara_id: int, round_number: int, *, autore_id: int
    ) -> Tuple[bool, str, Dict[str, int]]:
        """Reset all matches in a round with statistics."""
        gara = db.session.get(Gara, gara_id)
        if not gara:
            return False, str(_("Gara non trovata")), {}

        # Senza questo controllo il bulk falliva comunque, ma un match alla
        # volta: il director leggeva "N errori" invece del motivo reale.
        blocked_reason = AdvancedRoundManager._status_blocks_modification(gara)
        if blocked_reason:
            return False, blocked_reason, {"reset_count": 0, "error_count": 0}

        # Tutte le partite concluse del turno: chiuse dal direttore **e**
        # chiuse dai due giocatori, che fino al 2026-11-10 restavano fuori.
        # La X no: nasce conclusa, ma non c'è niente da rigiocare e il reset
        # della partita la rifiuta — contarla voleva dire «errori: 1» a ogni
        # turno dispari. Resta com'è; la toglie solo `cancel_round`.
        completed_matches = Match.query.filter(
            Match.gara_id == gara_id,
            Match.round_number == round_number,
            Match.status.in_(MatchStatus.finished_values()),
            Match.is_bye == False,  # noqa: E712
        ).all()

        if not completed_matches:
            return (
                False,
                str(
                    _(
                        "Nessuna partita conclusa nel turno %(turno)s",
                        turno=round_number,
                    )
                ),
                {},
            )

        reset_count = 0
        error_count = 0
        errors = []

        for match in completed_matches:
            try:
                success, message = AdvancedRoundManager.reset_match_with_validation(
                    match.id, autore_id=autore_id
                )
                if success:
                    reset_count += 1
                else:
                    error_count += 1
                    errors.append(f"Match {match.id}: {message}")
            except Exception as e:
                # Inner @transactional rolls back the savepoint;
                # we record the error and continue with remaining matches
                error_count += 1
                errors.append(f"Match {match.id}: {str(e)}")

        # Update gara status if all matches were reset
        if reset_count > 0:
            # Recalculate round progression
            AdvancedRoundManager._update_round_progression_after_reset(
                gara_id, round_number
            )

        # Transaction managed by @transactional decorator

        stats = {
            "reset_count": reset_count,
            "error_count": error_count,
            "total_matches": len(completed_matches),
        }

        if error_count == 0:
            messaggio = ngettext(
                "%(num)d partita azzerata.",
                "Tutte le %(num)d partite azzerate.",
                reset_count,
            )
            return True, messaggio, stats
        messaggio = ngettext(
            "%(num)d partita azzerata, errori: %(errori)d.",
            "%(num)d partite azzerate, errori: %(errori)d.",
            reset_count,
            errori=error_count,
        )
        return False, messaggio, stats

    @staticmethod
    def get_round_modification_summary(gara_id: int) -> Dict[int, Dict[str, Any]]:
        """Get a summary of which rounds can be modified and their status."""
        gara = db.session.get(Gara, gara_id)
        if not gara:
            return {}

        rounds_summary = {}

        # Get all rounds with matches
        rounds_with_matches = (
            db.session.query(Match.round_number)
            .filter_by(gara_id=gara_id)
            .distinct()
            .all()
        )

        for (round_number,) in rounds_with_matches:
            lock_status = AdvancedRoundManager.get_round_lock_status(
                gara_id, round_number
            )

            # Get round matches
            round_matches = Match.query.filter_by(
                gara_id=gara_id, round_number=round_number
            ).all()

            # Count both COMPLETED and VALIDATED as finished
            completed_matches = [
                m
                for m in round_matches
                if m.status
                in [
                    MatchStatus.CLOSED_UNILATERALLY.value,
                    MatchStatus.CONFIRMED_BY_BOTH.value,
                ]
            ]
            pending_matches = [
                m for m in round_matches if m.status == MatchStatus.PENDING.value
            ]

            # Check if matches can be modified
            modifiable_matches = []
            for match in round_matches:
                can_modify, _motivo = AdvancedRoundManager.can_modify_match(match.id)
                if can_modify:
                    modifiable_matches.append(match.id)

            rounds_summary[round_number] = {
                "lock_status": lock_status.value,
                "total_matches": len(round_matches),
                "completed_matches": len(completed_matches),
                "pending_matches": len(pending_matches),
                "modifiable_matches": len(modifiable_matches),
                "can_cancel_round": lock_status != RoundLockStatus.LOCKED,
                "can_bulk_reset": len(completed_matches) > 0
                and lock_status != RoundLockStatus.LOCKED,
            }

        return rounds_summary

    @staticmethod
    def _update_round_progression_after_reset(
        gara_id: int, affected_round: int
    ) -> None:
        """Update round progression after match resets.

        Important: current_round should represent the HIGHEST round with matches
        (the active round), NOT the last fully completed round.

        This function:
        1. Does NOT delete subsequent rounds (they may have been started intentionally)
        2. Sets current_round to the highest round that has matches
        """
        gara = db.session.get(Gara, gara_id)
        if not gara:
            return

        # Find the highest round that has matches
        # This is the "active round" - the one being played
        highest_round_with_matches = (
            db.session.query(db.func.max(Match.round_number))
            .filter(Match.gara_id == gara_id)
            .scalar()
        ) or 0

        # Set current_round to the highest round with matches
        # This ensures the active round stays unlocked for modifications
        if highest_round_with_matches > 0:
            gara.current_round = highest_round_with_matches
        # Note: We do NOT automatically delete subsequent rounds.
        # If a director started round 2, it should stay even if round 1 is modified.
