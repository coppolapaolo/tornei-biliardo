"""
MatchService: Business logic and state machine facade for Match lifecycle.

Split from services.py for maintainability (Round 3 P4).
"""

from __future__ import annotations

from typing import List, Optional, Dict, Any, TYPE_CHECKING
from datetime import datetime

from flask_babel import gettext as _

if TYPE_CHECKING:
    from datetime import date, time
    from zoneinfo import ZoneInfo

    from models.shared.operation_result import OperationResult

from models.base import db, utc_now
from models.classification.classifica_di_turno import aggiorna_classifiche
from models.status_enum import MatchStatus
from .models import Match, Rack, TrioMatch
from models.transaction.manager import transactional


def _orario(testo: str) -> "time":
    from datetime import time

    try:
        ore, minuti = testo.split(":")[:2]
        return time(int(ore), int(minuti))
    except (ValueError, IndexError):
        raise ValueError(f"Formato ora non valido: {testo}")


def orari_della_partita(
    data_gara: "date",
    ora_gara: Optional["time"],
    inizio: Optional[str],
    fine: Optional[str],
    inizio_attuale: Optional[datetime],
    tz: "ZoneInfo",
) -> "tuple[Optional[datetime], Optional[datetime]]":
    """Inizio e fine in UTC da due orari «HH:MM» digitati nel fuso `tz`.

    Il giorno si deduce, **nell'ora di chi scrive**:

    - l'inizio è il giorno della gara, o quello dopo se l'orario viene prima
      dell'ora d'inizio della gara (la serata passa la mezzanotte);
    - la fine è il giorno dell'inizio, o quello dopo se non viene dopo
      l'inizio. Senza un inizio nuovo vale quello già salvato, riportato
      nell'ora locale prima del confronto: un inizio in UTC confrontato con
      una fine locale sbaglierebbe giorno attorno alla mezzanotte.

    Torna `None` per ciò che non è stato dato.
    """
    from datetime import time, timedelta

    from utils.local_time import to_local_naive, to_utc_naive

    ora_gara = ora_gara or time(0, 0)
    inizio_locale = None
    if inizio:
        ora_inizio = _orario(inizio)
        giorno = data_gara + timedelta(days=1) if ora_inizio < ora_gara else data_gara
        inizio_locale = datetime.combine(giorno, ora_inizio)

    fine_locale = None
    if fine:
        ora_fine = _orario(fine)
        riferimento = inizio_locale
        if riferimento is None and inizio_attuale is not None:
            riferimento = to_local_naive(inizio_attuale, tz)
        if riferimento is not None:
            giorno, confronto = riferimento.date(), riferimento.time()
        else:
            giorno, confronto = data_gara, ora_gara
        if ora_fine <= confronto:
            giorno += timedelta(days=1)
        fine_locale = datetime.combine(giorno, ora_fine)

    return (
        to_utc_naive(inizio_locale, tz) if inizio_locale else None,
        to_utc_naive(fine_locale, tz) if fine_locale else None,
    )


class MatchService:
    """Operazioni di business sui Match + state machine facade."""

    # -----------------------------
    # CREAZIONE / QUERY DI SUPPORTO
    # -----------------------------
    @staticmethod
    @transactional(domain="match")
    def create_match(
        gara_id: int,
        round_number: int,
        player1_id: int,
        player2_id: Optional[int] = None,
        is_bye: bool = False,
    ) -> Match:
        """Crea un match. Imposta lo stato iniziale a 'pending'."""
        # Get gara to fetch the distance
        from models.competition.models import Gara

        gara = db.session.get(Gara, gara_id)
        if not gara:
            raise ValueError(f"Gara {gara_id} not found")

        match = Match(
            gara_id=gara_id,
            round_number=round_number,
            player1_id=player1_id,
            player2_id=player2_id,
            is_bye=is_bye,
            status=MatchStatus.PENDING.value,
            match_distance=gara.distance,
        )
        db.session.add(match)
        return match

    @staticmethod
    def get_matches_by_gara(gara_id: int) -> List[Match]:
        return Match.query.filter_by(gara_id=gara_id).all()

    @staticmethod
    @transactional(domain="match")
    def create_trio_match(match_id: int, player3_id: int) -> TrioMatch:
        """Crea l'entità TrioMatch e marca il match come trio (compat)."""
        trio = TrioMatch(match_id=match_id, waiting_player_id=player3_id)
        db.session.add(trio)
        match = db.session.get(Match, match_id)
        if match is not None:
            match.is_trio = True  # compat con modello esistente
            db.session.add(match)
        return trio

    # -----------------------------
    # STATE MACHINE FACADE
    # Delegates to MatchStateService
    # -----------------------------
    @staticmethod
    def to_playing(match_id: int) -> Match:
        """pending/completed → playing (delegates to MatchStateService)."""
        from .state_service import MatchStateService

        return MatchStateService.to_playing(match_id)

    @staticmethod
    def to_completed(match_id: int, closed_by_director: bool = False) -> Match:
        """playing → completed (delegates to MatchStateService)."""
        from .state_service import MatchStateService

        return MatchStateService.to_completed(
            match_id, closed_by_director=closed_by_director
        )

    @staticmethod
    @transactional(domain="match")
    def update_times(
        match_id: int,
        start_time_str: Optional[str] = None,
        end_time_str: Optional[str] = None,
        tz: Optional["ZoneInfo"] = None,
    ) -> Match:
        """Aggiorna inizio e fine della partita da due orari «HH:MM».

        Gli orari sono quelli che il direttore legge e digita, cioè nel **suo**
        fuso (ADR-043): il giorno si deduce dalla gara (`orari_della_partita`)
        e sul DB vanno in UTC, come li scrive `utc_now()` quando la partita
        parte.

        Raises:
            ValueError: partita assente, senza gara, o orario malformato.
        """
        from utils.local_time import resolve_timezone

        match = db.session.get(Match, match_id)
        if not match:
            raise ValueError(f"Match {match_id} non trovato")

        gara = match.gara
        if not gara:
            raise ValueError(
                "Match senza gara associata non supportato per update_times"
            )

        inizio, fine = orari_della_partita(
            data_gara=gara.date,
            ora_gara=gara.time,
            inizio=start_time_str,
            fine=end_time_str,
            inizio_attuale=match.started_at,
            tz=tz or resolve_timezone(),
        )
        if inizio is not None:
            match.started_at = inizio
        if fine is not None:
            match.ended_at = fine

        db.session.add(match)
        return match

    @staticmethod
    def add_rack_to_completed_match(
        match_id: int,
        rack_number: int,
        winner_id: int,
        modifier_id: int,
    ) -> "OperationResult":
        """
        Add a rack to a completed match (admin function).

        Args:
            match_id: ID of the match
            rack_number: Rack number to add
            winner_id: ID of the winner of this rack
            modifier_id: ID of the admin making the modification

        Returns:
            OperationResult indicating success or failure
        """
        from models.shared.operation_result import OperationResult, OperationType
        from .rack_service import RackService

        match = db.session.get(Match, match_id)
        if not match:
            return OperationResult(
                success=False,
                operation_type=OperationType.RESULT_PROCESSING,
                data={},
                errors=["Match not found"],
                warnings=[],
                execution_time_ms=0.0,
                affected_domains=["match"],
            )

        # Check if match is locked
        if match.is_locked or match.round_locked:
            return OperationResult(
                success=False,
                operation_type=OperationType.RESULT_PROCESSING,
                data={},
                errors=["Match is locked and cannot be modified"],
                warnings=[],
                execution_time_ms=0.0,
                affected_domains=["match"],
            )

        # Add the rack
        try:
            RackService.add_rack_result(
                match_id=match_id,
                rack_number=rack_number,
                winner_id=winner_id,
                reported_by_id=modifier_id,
                validated_by_admin=True,
                admin_note=f"Added by admin {modifier_id}",
            )

            return OperationResult.success_result(
                operation_type=OperationType.RESULT_PROCESSING,
                data={
                    "match_id": match_id,
                    "rack_number": rack_number,
                    "winner_id": winner_id,
                    "modifier_id": modifier_id,
                },
                execution_time_ms=0.0,
                affected_domains=["match"],
            )

        except Exception as e:
            return OperationResult(
                success=False,
                operation_type=OperationType.RESULT_PROCESSING,
                data={},
                errors=[str(e)],
                warnings=[],
                execution_time_ms=0.0,
                affected_domains=["match"],
            )

    @staticmethod
    @transactional(domain="match")
    def admin_unlock_match(
        match_id: int,
        admin_id: int,
        unlock_reason: str,
    ) -> "OperationResult":
        """
        Admin override to unlock a match for modifications.

        Args:
            match_id: ID of the match to unlock
            admin_id: ID of the admin performing the unlock
            unlock_reason: Reason for unlocking

        Returns:
            OperationResult indicating success or failure
        """
        from models.shared.operation_result import OperationResult, OperationType

        match = db.session.get(Match, match_id)
        if not match:
            return OperationResult(
                success=False,
                operation_type=OperationType.RESULT_PROCESSING,
                data={},
                errors=["Match not found"],
                warnings=[],
                execution_time_ms=0.0,
                affected_domains=["match"],
            )

        # Unlock the match
        match.is_locked = False
        match.round_locked = False
        db.session.add(match)

        return OperationResult.success_result(
            operation_type=OperationType.RESULT_PROCESSING,
            data={
                "match_id": match_id,
                "admin_id": admin_id,
                "unlock_reason": unlock_reason,
                "was_locked": True,
            },
            execution_time_ms=0.0,
            affected_domains=["match"],
        )

    @staticmethod
    def apply_batch_corrections(
        gara_id: int,
        corrections: List[Dict[str, Any]],
        admin_id: int,
    ) -> "OperationResult":
        """
        Apply batch corrections to multiple matches.

        Args:
            gara_id: ID of the tournament
            corrections: List of correction dictionaries
            admin_id: ID of the admin performing corrections

        Returns:
            OperationResult with batch correction results
        """
        from models.shared.operation_result import OperationResult, OperationType
        from .rack_service import RackService

        results = []
        errors = []

        for correction in corrections:
            try:
                match_id = correction["match_id"]
                correction_type = correction["correction_type"]
                new_winner_score = correction["new_winner_score"]
                new_loser_score = correction["new_loser_score"]
                reason = correction.get("reason", "Batch correction")

                match = db.session.get(Match, match_id)
                if not match:
                    error_msg = f"Match {match_id} not found"
                    errors.append(error_msg)
                    results.append(
                        {
                            "match_id": match_id,
                            "success": False,
                            "error": error_msg,
                        }
                    )
                    continue

                if match.gara_id != gara_id:
                    error_msg = (
                        f"Match {match_id} does not belong to specified tournament"
                    )
                    errors.append(error_msg)
                    results.append(
                        {
                            "match_id": match_id,
                            "success": False,
                            "error": error_msg,
                        }
                    )
                    continue

                # Apply score correction
                if correction_type == "score_adjustment":
                    # Use existing method to set the result
                    RackService.set_match_result_direct(
                        match_id=match_id,
                        player1_score=new_winner_score,
                        player2_score=new_loser_score,
                    )

                    results.append(
                        {
                            "match_id": match_id,
                            "success": True,
                            "correction_type": correction_type,
                            "new_scores": {
                                "winner": new_winner_score,
                                "loser": new_loser_score,
                            },
                            "reason": reason,
                            "admin_id": admin_id,
                        }
                    )
                else:
                    # Tipo di correzione sconosciuto: senza questo ramo la
                    # correzione veniva silenziosamente saltata e overall_success
                    # restava True (l'admin credeva di aver applicato la modifica).
                    error_msg = (
                        f"Match {match_id}: tipo di correzione sconosciuto "
                        f"'{correction_type}', nessuna modifica applicata"
                    )
                    errors.append(error_msg)
                    results.append(
                        {
                            "match_id": match_id,
                            "success": False,
                            "error": error_msg,
                        }
                    )

            except Exception as e:
                error_msg = str(e)
                errors.append(error_msg)
                results.append(
                    {
                        "match_id": correction.get("match_id", "unknown"),
                        "success": False,
                        "error": error_msg,
                    }
                )

        # Determine overall success
        overall_success = len(errors) == 0

        if overall_success:
            return OperationResult.success_result(
                operation_type=OperationType.RESULT_PROCESSING,
                data={
                    "corrections_applied": len(results),
                    "results": results,
                    "admin_id": admin_id,
                },
                execution_time_ms=0.0,
                affected_domains=["match", "competition"],
            )
        else:
            return OperationResult(
                success=False,
                operation_type=OperationType.RESULT_PROCESSING,
                data={"results": results},
                errors=errors,
                warnings=[],
                execution_time_ms=0.0,
                affected_domains=["match", "competition"],
            )

    # ---------------------------------------
    # SIMPLIFIED UX - Delegates to ScoringService
    # ---------------------------------------
    @staticmethod
    def add_rack_for_player(
        match_id: int,
        user_id: int,
        winner_id: int,
        authoritative: bool = False,
    ) -> Rack:
        """Add a rack won by specified player (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.add_rack_for_player(
            match_id, user_id, winner_id, authoritative=authoritative
        )

    @staticmethod
    def remove_rack_for_player(match_id: int, user_id: int, player_id: int) -> None:
        """Remove last rack won by specified player (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.remove_rack_for_player(match_id, user_id, player_id)

    @staticmethod
    def register_lag(
        match_id: int, lag_winner_id: int, first_break_player_id: int
    ) -> None:
        """Esito dell'acchito (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.register_lag(
            match_id, lag_winner_id, first_break_player_id
        )

    @staticmethod
    @transactional(domain="match")
    def avvia_partita(match_id: int, user: Any) -> Match:
        """«Avvia partita»: fa partire il conto alla rovescia (ADR-077).

        Con la regola «apre il primo giocatore» non c'è un acchito da cui
        farlo partire: lo premono i due giocatori dal segnapunti o il
        direttore dalla card. Premere di nuovo non sposta l'inizio.

        Raises:
            NotFoundError: la partita non esiste.
            PermissionDeniedError: chi preme non gioca la partita e non dirige
                la gara.
            ValidationError: la partita non ha un limite di tempo.
            ConflictError: la partita è già chiusa.
        """
        from models.exceptions import (
            ConflictError,
            NotFoundError,
            PermissionDeniedError,
            ValidationError,
        )
        from models.match import tempo
        from models.user.permissions import PermissionChecker

        match = db.session.get(Match, match_id)
        if match is None:
            raise NotFoundError(_("Partita non trovata."))
        user_id = getattr(user, "id", None)
        dirige = bool(
            match.gara_id
            and PermissionChecker.can_manage_competition(user, match.gara_id)
        )
        if not match.is_player(user_id) and not dirige:
            raise PermissionDeniedError(
                _("Possono avviarla i due giocatori o chi dirige la gara.")
            )
        if MatchStatus.is_finished(match.status):
            raise ConflictError(_("La partita è già chiusa."))
        if not tempo.ha_limite(match):
            raise ValidationError(_("Questa partita non ha un limite di tempo."))
        if not tempo.in_gioco(match):
            raise ConflictError(
                _("La partita non è ancora cominciata: aspetta il tavolo.")
            )
        if tempo.avvia_conto_alla_rovescia(match):
            tempo.evento_live(match, autore_id=user_id)
        return match

    @staticmethod
    @transactional(domain="match")
    def interrompi_partita(
        match_id: int, user: Any, chi_passa_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """«Interrompi partita»: il direttore chiude a tempo (ADR-077).

        Chiude sul punteggio maturato: chi è avanti vince, a parità pareggio
        fuori dal tabellone; nel tabellone il pari vuole `chi_passa_id`. La
        partita porta `closed_on_time` e si completa come una validazione del
        direttore: tavolo liberato e riassegnato, avanzamento del turno.

        Raises:
            NotFoundError, PermissionDeniedError (non dirige la gara),
            ValidationError (non interrompibile, o chi passa mancante o
            estraneo).
        """
        from models.exceptions import (
            NotFoundError,
            PermissionDeniedError,
            ValidationError,
        )
        from models.match import chiusura
        from models.user.permissions import PermissionChecker

        from .validation_service import MatchValidationService

        match = db.session.get(Match, match_id)
        if match is None:
            raise NotFoundError(_("Partita non trovata."))
        if not (
            match.gara_id
            and PermissionChecker.can_manage_competition(user, match.gara_id)
        ):
            raise PermissionDeniedError(
                _("Interrompe la partita solo chi dirige la gara.")
            )
        motivo = chiusura.motivo_non_interrompibile(match)
        if motivo is not None:
            raise ValidationError(str(motivo))

        # Già alla distanza (aspetta solo una conferma): si chiude come
        # sempre, senza il segno — il segno vuol dire «prima della distanza».
        if match.is_at_distance:
            return MatchValidationService.validate_and_complete(match_id)

        esito = chiusura.esito(match)
        vincitore = esito.vincitore_id
        if esito.serve_chi_passa:
            if not match.is_player(chi_passa_id):
                raise ValidationError(_("È pari: scegli chi passa il turno."))
            vincitore = chi_passa_id
        match.winner_id = vincitore
        match.closed_on_time = True
        return MatchValidationService.validate_and_complete(match_id)

    @staticmethod
    def toggle_run_out(match_id: int, rack_id: int) -> dict:
        """Marca/smarca un triangolo come runout (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.toggle_run_out(match_id, rack_id)

    @staticmethod
    @transactional(domain="match")
    def confirm_match_result(match_id: int, user_id: int) -> Match:
        """
        Confirm match result by a player (new UX).

        Uses BaseMatchMixin.confirm_result() method.
        When both players confirm, the match is completed and table is reassigned.

        Args:
            match_id: ID of the match
            user_id: ID of player confirming

        Returns:
            The updated Match object

        Raises:
            ValueError: If user not in match or match not ready
        """
        match = db.session.get(Match, match_id)
        if match is None:
            raise ValueError("Match non trovato")

        if not match.is_ready_for_validation():
            raise ValueError("Match is not ready for validation")

        # Con la seconda firma la partita si chiude e il tavolo passa alla
        # partita in attesa: lo fa `Match._complete_match_after_confirmation`,
        # che vale per ogni strada che firma, non solo per questa.
        match.confirm_result(user_id)

        return match

    @staticmethod
    @transactional(domain="match")
    def reject_match_result(match_id: int, user_id: int) -> Match:
        """
        Reject match result - removes last rack (new UX).

        Uses BaseMatchMixin.reject_result() method.

        Args:
            match_id: ID of the match
            user_id: ID of player rejecting

        Returns:
            The updated Match object

        Raises:
            ValueError: If user not in match or match not ready
        """
        match = db.session.get(Match, match_id)
        if match is None:
            raise ValueError("Match non trovato")

        if not match.is_ready_for_validation():
            raise ValueError("Match is not ready for validation")

        match.reject_result(user_id)
        return match

    @staticmethod
    def forfeit_match(match_id: int, user_id: int) -> Match:
        """Forfeit match (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.forfeit_match(match_id, user_id)

    # ---------------------------------------
    # MULTI-SET MATCH OPERATIONS
    # ---------------------------------------
    @staticmethod
    @transactional(domain="match")
    def start_next_set(match_id: int):
        """Start the next set in a multi-set match.

        Creates a new Set record and transitions it to 'playing' status.
        If no sets exist yet, creates the first set.

        Args:
            match_id: ID of the match

        Returns:
            The newly created Set

        Raises:
            ValueError: If match not found, not multi-set, or match already complete
        """
        from .set_models import Set

        match = db.session.get(Match, match_id)
        if not match:
            raise ValueError(f"Match {match_id} non trovato")

        if not match.is_multi_set:
            raise ValueError("Match non è configurato come multi-set")

        # Check if match is already complete
        match_winning_sets = match.match_distance or 1
        if match.distance_config.is_race_to_sets:
            if (
                match.player1_score >= match_winning_sets
                or match.player2_score >= match_winning_sets
            ):
                raise ValueError("Match già completato")
        else:
            total_sets = match.player1_score + match.player2_score
            if total_sets >= match_winning_sets:
                raise ValueError("Match già completato")

        # Check if current set is complete or doesn't exist
        current_set = match.get_current_set()
        if current_set and current_set.status == MatchStatus.PLAYING.value:
            raise ValueError(f"Set {current_set.set_number} ancora in corso")

        # Determine next set number
        existing_sets = match.sets or []
        next_set_number = len(existing_sets) + 1

        # Triangoli per set e modalità: quelli fissati sulla partita (ADR-075),
        # che comprendono l'override del turno. Qui si rileggeva la gara, e il
        # cambio per turno andava perso sui set.
        gara = match.gara
        set_distance = match.set_distance or (gara.distance if gara else 5)

        # Create new set
        new_set = Set(
            match_id=match_id,
            set_number=next_set_number,
            distance=set_distance,
            is_race_to=match.effective_is_race_to,
            status="playing",
            started_at=utc_now(),
        )
        db.session.add(new_set)

        # Update match current set number
        match.current_set_number = next_set_number

        # Ensure match is in playing status
        if match.status == MatchStatus.PENDING.value:
            match.status = MatchStatus.PLAYING.value

        db.session.add(match)

        return new_set

    @staticmethod
    @transactional(domain="match")
    def add_rack_to_current_set(match_id: int, winner_id: int):
        """Add a rack to the current set in a multi-set match.

        Args:
            match_id: ID of the match
            winner_id: ID of player who won the rack

        Returns:
            The newly created SetRack

        Raises:
            ValueError: If match not found, not multi-set, no active set, or
                winner invalid
        """
        match = db.session.get(Match, match_id)
        if not match:
            raise ValueError(f"Match {match_id} non trovato")

        if not match.is_multi_set:
            raise ValueError("Match non è configurato come multi-set")

        current_set = match.get_current_set()
        if not current_set:
            raise ValueError("Nessun set attivo. Inizia un nuovo set.")

        if current_set.status != MatchStatus.PLAYING.value:
            raise ValueError(f"Set {current_set.set_number} non è in corso")

        # Use Set's add_rack_result method which handles score updates and completion
        rack = current_set.add_rack_result(winner_id=winner_id)

        # Note: Set.add_rack_result calls _check_set_completion which calls
        # match.complete_set() when the set is won, updating match scores

        return rack

    @staticmethod
    @transactional(domain="match")
    def set_current_set_racks(match_id: int, player1_racks: int, player2_racks: int):
        """Porta il set in corso a `player1_racks`–`player2_racks`.

        E' il gesto degli stepper della card del direttore: un tocco cambia un
        numero di uno. Un triangolo in meno toglie **l'ultimo vinto da quel
        giocatore** (non l'ultimo del set, che puo' essere dell'altro) e
        ricompatta la numerazione; uno in piu' passa da `Set.add_rack_result`,
        che chiude il set alla sua distanza e la partita ai set.

        Returns:
            Il set su cui si e' segnato.

        Raises:
            ValidationError: non e' una partita a set, o il punteggio supera la
                distanza del set.
            ConflictError: il set non e' in corso (va iniziato il prossimo).
        """
        from flask_babel import gettext as _

        from models.exceptions import ConflictError, ValidationError

        from .set_models import SetRack

        match = db.session.get(Match, match_id)
        if match is None or not match.is_multi_set:
            raise ValidationError(_("Questa non è una partita a set."))
        corrente = match.get_current_set()
        if corrente is None or corrente.status != MatchStatus.PLAYING.value:
            raise ConflictError(_("Il set non è in corso: inizia il prossimo."))

        distanza = corrente.distance
        if player1_racks < 0 or player2_racks < 0:
            raise ValidationError(_("Punteggio non valido."))
        if corrente.is_race_to:
            fuori = player1_racks > distanza or player2_racks > distanza
            fuori = fuori or (player1_racks == distanza and player2_racks == distanza)
        else:
            fuori = player1_racks + player2_racks > distanza
        if fuori:
            raise ValidationError(
                _("Il set si gioca al %(n)s: il punteggio va oltre.", n=distanza)
            )

        lati = [
            (match.player1_id, "player1_racks", player1_racks),
            (match.player2_id, "player2_racks", player2_racks),
        ]
        # Prima si tolgono i triangoli in piu'.
        for giocatore_id, campo, obiettivo in lati:
            while getattr(corrente, campo) > obiettivo:
                ultimo = (
                    SetRack.query.filter_by(set_id=corrente.id, winner_id=giocatore_id)
                    .order_by(SetRack.rack_number.desc())
                    .first()
                )
                if ultimo is None:
                    setattr(corrente, campo, obiettivo)
                    break
                numero = ultimo.rack_number
                db.session.delete(ultimo)
                db.session.flush()
                dopo = (
                    SetRack.query.filter(
                        SetRack.set_id == corrente.id, SetRack.rack_number > numero
                    )
                    .order_by(SetRack.rack_number.asc())
                    .all()
                )
                for rack in dopo:
                    rack.rack_number -= 1
                    db.session.flush()
                setattr(corrente, campo, getattr(corrente, campo) - 1)

        # Poi quelli che mancano, per ultimo il lato che chiude il set: se lo
        # chiudesse prima, l'altro troverebbe il set gia' finito.
        def chiude(lato) -> bool:
            return corrente.is_race_to and lato[2] >= distanza

        for giocatore_id, campo, obiettivo in sorted(lati, key=chiude):
            while (
                getattr(corrente, campo) < obiettivo
                and corrente.status == MatchStatus.PLAYING.value
            ):
                corrente.add_rack_result(winner_id=giocatore_id)
                db.session.flush()

        db.session.add(corrente)
        db.session.add(match)
        return corrente

    @staticmethod
    @transactional(domain="match")
    def remove_rack_from_current_set(match_id: int) -> None:
        """Remove the last rack from the current set in a multi-set match.

        Args:
            match_id: ID of the match

        Raises:
            ValueError: If match not found, not multi-set, or no racks to remove
        """
        from .set_models import SetRack

        match = db.session.get(Match, match_id)
        if not match:
            raise ValueError(f"Match {match_id} non trovato")

        if not match.is_multi_set:
            raise ValueError("Match non è configurato come multi-set")

        current_set = match.get_current_set()
        if not current_set:
            raise ValueError("Nessun set attivo")

        # Find last rack in current set
        last_rack = (
            SetRack.query.filter_by(set_id=current_set.id)
            .order_by(SetRack.rack_number.desc())
            .first()
        )

        if not last_rack:
            raise ValueError("Nessun rack da rimuovere")

        # Update set scores
        if last_rack.winner_id == match.player1_id:
            current_set.player1_racks = max(0, current_set.player1_racks - 1)
        else:
            current_set.player2_racks = max(0, current_set.player2_racks - 1)

        # If set was completed, reopen it
        if current_set.status == MatchStatus.CLOSED_UNILATERALLY.value:
            current_set.status = MatchStatus.PLAYING.value
            current_set.winner_id = None
            current_set.completed_at = None

            # Also need to decrement match set scores
            if last_rack.winner_id == match.player1_id:
                match.player1_score = max(0, match.player1_score - 1)
            else:
                match.player2_score = max(0, match.player2_score - 1)

            # If match was completed, reopen it
            if match.status == MatchStatus.CLOSED_UNILATERALLY.value:
                match.status = MatchStatus.PLAYING.value
                match.winner_id = None
                if match.gara_id:
                    aggiorna_classifiche(match.gara_id, match.round_number)

        # Delete the rack
        db.session.delete(last_rack)
        db.session.add(current_set)
        db.session.add(match)
