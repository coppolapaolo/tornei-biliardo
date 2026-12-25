"""
RackService: Rack-level scoring, validation, and match reset logic.

Split from services.py for maintainability (Round 3 P4).
"""

from __future__ import annotations

from typing import Optional

from models.base import db
from models.classification.classifica_di_turno import aggiorna_classifiche
from models.status_enum import MatchStatus
from .models import Match, Rack
from models.transaction.manager import transactional


class RackService:
    """Service per gestione rack con business logic completa."""

    @staticmethod
    @transactional(domain="match")
    def add_rack_result(
        match_id: int,
        rack_number: int,
        winner_id: int,
        reported_by_id: int,
        *,
        confirmed_by_player: bool = False,
        validated_by_admin: bool = False,
        admin_note: Optional[str] = None,
        bypass_validation: bool = False,
    ) -> Rack:
        # Check if rack can be added (match not at max)
        match = db.session.get(Match, match_id)
        if match and not bypass_validation and not match.can_add_rack():
            raise ValueError(
                "Cannot add rack: match has reached maximum and needs validation"
            )

        # Chi ha aperto: dedotto dalla regola della gara e da chi ha vinto i
        # triangoli prima di questo (ADR-056). Resta NULL se il match non c'è
        # o se la deduzione non ha abbastanza storia — e NULL è la risposta
        # onesta: un triangolo di cui non si sa chi l'ha aperto non può essere
        # un break and run.
        break_player_id = match.next_break_player_id if match else None

        rack = Rack(
            match_id=match_id,
            rack_number=rack_number,
            winner_id=winner_id,
            break_player_id=break_player_id,
            reported_by_id=reported_by_id,
            confirmed_by_player=confirmed_by_player,
            validated_by_admin=validated_by_admin,
            admin_note=admin_note,
        )
        db.session.add(rack)

        # Update match scores when rack is added
        if match:
            # Update match scores based on winner
            if winner_id == match.player1_id:
                match.player1_score = (match.player1_score or 0) + 1
            elif winner_id == match.player2_id:
                match.player2_score = (match.player2_score or 0) + 1

            # Transizione soft: se il match è pending, portalo a playing
            if (match.status or MatchStatus.PENDING.value) == MatchStatus.PENDING.value:
                match.status = MatchStatus.PLAYING.value

            db.session.add(match)

        return rack

    @staticmethod
    @transactional(domain="match")
    def add_rack_with_score_update(
        match_id: int,
        winner_id: int,
        reported_by_id: int = 1,
        validated_by_admin: bool = True,
    ) -> dict:
        """Add rack with score update (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.add_rack_with_score_update(
            match_id, winner_id, reported_by_id, validated_by_admin
        )

    @staticmethod
    @transactional(domain="match")
    def set_match_result_direct(
        match_id: int, player1_score: int, player2_score: int, parziale: bool = False
    ) -> None:
        """Set match result directly (delegates to ScoringService)."""
        from .scoring_service import ScoringService

        return ScoringService.set_match_result_direct(
            match_id, player1_score, player2_score, parziale=parziale
        )

    @staticmethod
    @transactional(domain="match")
    def reset_match_complete(match_id: int, auto_assign_table: bool = True) -> None:
        """Reset completo di una partita eliminando tutti i rack.

        Il match viene riportato allo stato appropriato in base all'assegnazione
        del tavolo: PLAYING se ha un tavolo, PENDING altrimenti.

        Semantica del reset (ADR-026): correzione score, pair preservato.
        Il `PlayerEncounter` del pair NON viene toccato — gli stessi due
        giocatori torneranno a giocare lo stesso match. Per liberare il pair
        usare `AdvancedRoundManager.cancel_round`, che ha semantica distinta
        e cleanup dedicata via `delete_round_encounters`.

        For Trio matches, delegates to TrioScoringService.reset() which handles
        TrioRack deletion and trio-specific state reset.

        Args:
            match_id: ID of the match to reset.
            auto_assign_table: B17. When True (default), if the match ends up
                without a table, try to grab a free one from the gara so the
                match jumps directly to PLAYING. Callers like
                ``TableAssignmentService.reassign_table(..., None)`` that
                deliberately want to leave the match without a table must
                pass ``auto_assign_table=False``.
        """
        match = db.session.get(Match, match_id)
        if not match:
            raise ValueError(f"Match {match_id} non trovato")

        if match.is_bye:
            raise ValueError("Non puoi resettare una partita bye!")

        # Match riaperto: annulla i delta di rating applicati (revert).
        # No-op se non c'era history. Va emesso PRIMA del reset trio (che fa
        # early-return) per coprire anche i trio match.
        from .state_service import MatchStateService

        MatchStateService.emit_reopened_event(match)

        # Handle Trio matches separately via TrioScoringService
        if match.is_trio and match.trio_match:
            from .trio_scoring_service import TrioScoringService

            TrioScoringService.reset(match.trio_match.id)
            return

        # Regular match reset: elimina tutti i rack
        existing_racks = Rack.query.filter_by(match_id=match_id).all()
        for rack in existing_racks:
            db.session.delete(rack)

        # PlayerEncounter preserved by design (ADR-026): stessi due rigiocano
        # lo stesso match, il pair resta "incontrato" per l'anti-rematch.

        # Reset match scores
        match.player1_score, match.player2_score = match.start_scores
        match.winner_id = None
        # Il limite di tempo (ADR-077): la partita si rigioca, quindi non è
        # più interrotta, e il conto alla rovescia ripartirà quando
        # ricomincia (acchito o «Avvia partita»).
        match.closed_on_time = False
        match.timer_started_at = None

        # Reset player confirmations
        match.player1_confirmed = False
        match.player2_confirmed = False
        match.player1_confirmed_at = None
        match.player2_confirmed_at = None

        # Stato intelligente basato su table_assignment:
        # - Se ha tavolo assegnato → PLAYING (pronto per essere giocato)
        # - Se non ha tavolo → PENDING (in attesa di assegnazione)
        if match.table_assignment:
            match.status = MatchStatus.PLAYING.value
        else:
            match.status = MatchStatus.PENDING.value
        if match.gara_id:
            aggiorna_classifiche(match.gara_id, match.round_number)

        # Qui c'era un `if hasattr(match, "validated_by_admin"):
        # match.validated_by_admin = False`. Su `Match` quella colonna non
        # esiste (vive su `Rack`), quindi la guardia era falsa e il blocco non
        # è mai stato eseguito — tranne, per caso, su un'istanza a cui
        # qualcun altro avesse appena appiccicato l'attributo nella stessa
        # sessione. Il reset della validazione è la riga qui sopra, che
        # riporta lo stato a PLAYING o PENDING.

        # Clear forfeit flags on inscriptions for both players
        # This allows the player to continue competing after match reset
        from models.competition.models import Inscription

        for player_id in [match.player1_id, match.player2_id]:
            if player_id:  # player2_id could be None for bye matches
                inscription = (
                    db.session.query(Inscription)
                    .filter_by(
                        user_id=player_id, gara_id=match.gara_id, is_forfeit=True
                    )
                    .first()
                )
                if inscription:
                    inscription.is_forfeit = False
                    inscription.forfeit_at = None

        db.session.add(match)

        # B17: if match is back to PENDING (no table) and there's a free table
        # in the gara, auto-assign it so the match jumps directly to PLAYING.
        # Skipped when the caller explicitly wants the match to stay without
        # a table (e.g. table removal via reassign_table(None)).
        if auto_assign_table and match.status == MatchStatus.PENDING.value:
            from .table_assignment_service import TableAssignmentService

            db.session.flush()
            TableAssignmentService.assign_available_tables(match.gara_id)

    @staticmethod
    @transactional(domain="match")
    def remove_rack_admin(rack_id: int) -> dict:
        """Rimuove un rack e aggiorna il punteggio del match (admin).

        Returns:
            Dict con stato aggiornato del match
        """
        rack = db.session.get(Rack, rack_id)
        if rack is None:
            raise ValueError("Rack non trovato")
        match = rack.match

        # Salva il vincitore per aggiornare il punteggio
        winner_id = rack.winner_id

        # Rimuovi il rack
        db.session.delete(rack)

        # Aggiorna il punteggio del match
        if winner_id == match.player1_id:
            match.player1_score = max(0, match.player1_score - 1)
        elif winner_id == match.player2_id:
            match.player2_score = max(0, match.player2_score - 1)
        else:
            raise ValueError(
                f"Rack winner {winner_id} is neither player1 ({match.player1_id}) "
                f"nor player2 ({match.player2_id})"
            )

        # ADR-027: usa match.distance_config per rispettare override per turno.
        distance = match.distance_config
        should_clear_winner = False
        if distance.is_race_to_racks:
            winning_score = distance.get_winning_racks()
            if max(match.player1_score, match.player2_score) < winning_score:
                should_clear_winner = True
        else:  # esatto numero
            if (match.player1_score + match.player2_score) < distance.score_limit:
                should_clear_winner = True

        # «Chiusa» sono tutte e due le chiusure. Fino al 2026-11-10 qui si
        # guardava solo `CLOSED_UNILATERALLY`: una partita confermata dai due
        # giocatori restava «conclusa» sul 4-3, senza vincitore e con l'ELO
        # del risultato di prima.
        era_chiusa = MatchStatus.is_finished(match.status)

        if should_clear_winner:
            match.winner_id = None
            match.reset_confirmations()
            # Se era chiusa, torna in corso (to_playing emette il revert dei
            # rating centralmente).
            if era_chiusa:
                from .match_service import MatchService

                MatchService.to_playing(match.id)
        elif era_chiusa:
            # Il triangolo tolto era del perdente: 5-3 diventa 5-2, il
            # vincitore non cambia e la partita resta chiusa. Ma l'ELO è a
            # triangoli (ADR-052), quindi il delta di prima non vale più: si
            # annulla e si riapplica con gli stessi due mattoni della
            # correzione del direttore (`MatchCorrectionService`). La
            # richiude il direttore, che è chi ha appena messo mano al
            # punteggio: da qui è agli atti.
            from .state_service import MatchStateService

            MatchStateService.to_playing(match.id)
            MatchStateService.to_completed(match.id, closed_by_director=True)

        return {
            "success": True,
            "message": "Rack rimosso (Admin)",
            "player1_score": match.player1_score,
            "player2_score": match.player2_score,
            "status": match.status,
        }

    @staticmethod
    @transactional(domain="match")
    def validate_rack_admin(rack_id: int) -> None:
        """Valida un rack (admin)."""
        rack = db.session.get(Rack, rack_id)
        if rack is None:
            raise ValueError("Rack non trovato")

        # Valida il rack
        rack.validated_by_admin = True
        rack.confirmed_by_player = (
            True  # Automaticamente confermato se validato dall'admin
        )

    @staticmethod
    @transactional(domain="match")
    def remove_last_rack(match_id: int) -> Optional[Rack]:
        last = (
            Rack.query.filter_by(match_id=match_id, is_deleted=False)
            .order_by(Rack.rack_number.desc())
            .first()
        )
        if last:
            db.session.delete(last)
        return last
