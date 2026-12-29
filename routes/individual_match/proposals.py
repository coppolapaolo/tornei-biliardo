"""Proposal CRUD and lifecycle routes for individual matches."""

from typing import Any, Mapping, Optional, Sequence

from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
    jsonify,
)
import logging

from flask_babel import gettext as _
from flask_login import current_user
from datetime import timedelta

from models.base import db
from models.individual_match.avvisi import Tratto, scelte_sulla_proposta
from models.individual_match.services import MatchProposalService
from models.individual_match.models import MatchProposal, ProposalType
from models.individual_match.pending_confirmation import PendingConfirmationError
from models.match.break_rules import DEFAULT_BREAK_RULE, DEFAULT_START_RULE
from models.notification.push_service import PushService
from models.status_enum import Discipline
from models.user.models import User
from models.user.permissions import RoleRequirement
from utils.local_time import parse_local_datetime
from utils.route_helpers import safe_json_error
from utils.safe_redirect import safe_next_url

from . import individual_match_bp
from .scored import player_director_or_scorer
from .pending import pending_confirmation_response

logger = logging.getLogger(__name__)


@individual_match_bp.route("/proposals")
@RoleRequirement.player_or_director_required
def proposal_list():
    """List match proposals for current user."""
    try:
        proposals_data = MatchProposalService.get_user_proposals(current_user.id)
        return render_template("individual_match/proposals.html", **proposals_data)
    except Exception as e:
        logger.error("Error loading proposals: %s", e, exc_info=True)
        flash(_("Errore interno del server"), "danger")
        return redirect(url_for("individual_match.dashboard"))


@individual_match_bp.route("/proposals/<int:proposal_id>")
@RoleRequirement.player_or_director_required
def proposal_detail(proposal_id):
    """View individual match proposal details."""
    try:
        proposal = db.get_or_404(MatchProposal, proposal_id)

        # Check if user has access to this proposal
        user_id = current_user.id
        has_access = (
            proposal.proposer_id == user_id
            or any(inv.invited_user_id == user_id for inv in proposal.invitations)
            or proposal.proposal_type.value == "open"
        )

        if not has_access:
            flash(_("Accesso negato a questa proposta."), "danger")
            return redirect(url_for("individual_match.proposal_list"))

        return render_template(
            "individual_match/proposal_detail.html",
            proposal=proposal,
            tratti_avviso=_tratti_avviso(proposal),
            esclusioni=PushService.esclusioni(user_id),
        )
    except Exception as e:
        logger.error("Error loading proposal: %s", e, exc_info=True)
        flash(_("Errore interno del server"), "danger")
        return redirect(url_for("individual_match.proposal_list"))


def _tratti_avviso(proposal: MatchProposal) -> list[Tratto]:
    """Cosa si può togliere dagli avvisi, se la pagina è stata aperta da uno."""
    if request.args.get("da") != "avviso" or proposal.proposer_id == current_user.id:
        return []
    return scelte_sulla_proposta(proposal, current_user.id)


@individual_match_bp.route("/players/search")
@player_director_or_scorer
def search_players():
    """Search for players by username for direct invitations.

    Query params:
        q: Search query (min 2 chars)
        limit: Max results (default 10)

    Returns JSON array of matching players: a chi non è ancora
    registrato (ADR-085) una proposta non si manda.
    Excludes the current user.
    """
    query = request.args.get("q", "").strip()
    limit = request.args.get("limit", 10, type=int)

    if len(query) < 2:
        return jsonify([])

    # Search by username, exclude current user and soft-deleted users
    users = (
        User.query.filter(
            User.username.ilike(f"%{query}%"),
            User.id != current_user.id,
            User.deleted_at.is_(None),
        )
        .order_by(User.username)
        .all()
    )

    # Per la partita di altri due no (ADR-084): i giocatori non l'hanno chiesta,
    # e chi segna sceglie chi ha davanti al tavolo.
    from models.individual_match.scored_match_service import ScoredMatchService

    # I giocatori non registrati (ADR-085) li trova solo chi segna la partita
    # di altri due: una sfida normale non la riceverebbero.
    ambito = request.args.get("ambito")
    if ambito == "altri_due" and ScoredMatchService.can_score(current_user):
        eligible_users = users[:limit]
    elif ambito == "sfida":
        # L'avvio rapido (ADR-085, emendamento del 2026-10-18): anche i non
        # registrati, perché la sfida nasce già in corso e non va accettata.
        # La proposta no: da un non registrato una risposta non arriva.
        from models.individual_match.quick_match_service import QuickMatchService

        eligible_users = [u for u in users if QuickMatchService.can_be_opponent(u)][
            :limit
        ]
    else:
        eligible_users = [u for u in users if not u.is_placeholder][:limit]

    return jsonify(
        [
            {
                "id": u.id,
                "username": u.username,
                "avatar_url": u.avatar_url if hasattr(u, "avatar_url") else None,
                "is_placeholder": bool(u.is_placeholder),
            }
            for u in eligible_users
        ]
    )


@individual_match_bp.route("/players/opponents")
@RoleRequirement.player_or_director_required
def get_opponents():
    """Get all players the current user has played against.

    Includes opponents from individual matches, gare, and campionati.
    Returns players ordered alphabetically by username.

    Returns JSON array for use in TomSelect dropdown.
    """
    from models.individual_match.statistics_service import (
        IndividualMatchStatisticsService,
    )

    opponents = IndividualMatchStatisticsService.get_eligible_opponents(current_user.id)

    return jsonify(
        [
            {
                "id": u.id,
                "username": u.username,
            }
            for u in opponents
        ]
    )


def _modulo_della_proposta(
    valori: Mapping[str, Any],
    invitati: Sequence[User] = (),
    rivincita_con: Optional[User] = None,
) -> str:
    """Il modulo «Nuova proposta», coi valori da cui partire.

    Sono quelli della partita da rigiocare, oppure quelli appena inviati: un
    errore non deve costare a chi compila tutto quello che ha scritto.
    """
    from models.location.sale import elenco_per_i_moduli

    return render_template(
        "individual_match/create_proposal.html",
        sale=elenco_per_i_moduli(),
        valori=valori,
        invitati=[{"id": u.id, "username": u.username} for u in invitati],
        rematch_opponent=rivincita_con,
    )


def _intero(data: Mapping[str, Any], campo: str, predefinito: int) -> int:
    """Un numero del modulo, con un errore che si capisce se non lo è."""
    try:
        return int(data.get(campo, predefinito))
    except (TypeError, ValueError) as exc:
        raise ValueError(_("La distanza deve essere un numero.")) from exc


@individual_match_bp.route("/proposals/create", methods=["GET", "POST"])
@RoleRequirement.player_or_director_required
def create_proposal():
    """Create new match proposal."""
    if request.method == "GET":
        avversario = db.session.get(User, request.args.get("opponent_id", 0, type=int))
        return _modulo_della_proposta(
            request.args,
            invitati=[avversario] if avversario else [],
            rivincita_con=avversario if request.args.get("rematch") == "true" else None,
        )

    try:
        data = request.get_json() if request.is_json else request.form

        # Parse scheduled time. data.get + guard: l'indicizzazione diretta
        # sollevava KeyError (non coperto da except ValueError) → 500.
        #
        # `parse_local_datetime` e non `fromisoformat`: il campo è un
        # `<input type="datetime-local">`, quindi arriva in **ora italiana**,
        # mentre il DB tiene i naive come UTC e `|datetime_local` ci somma il
        # fuso in lettura. Salvandolo grezzo, una proposta per le 21:00 veniva
        # mostrata a entrambi i giocatori come le 23:00.
        scheduled_at_str = data.get("scheduled_at")
        if not scheduled_at_str:
            raise ValueError(_("Manca la data della sfida."))
        scheduled_at = parse_local_datetime(scheduled_at_str)
        if scheduled_at is None:
            raise ValueError(_("La data della sfida non è valida."))

        # Calculate expiration (default 1 hour before match)
        expires_hours = int(data.get("expires_hours", 1))
        if expires_hours == 0:
            # "Never" expires (set to 1 year in future) for immediate matches
            expires_at = scheduled_at + timedelta(days=365)
        else:
            expires_at = scheduled_at - timedelta(hours=expires_hours)

        # Convert proposal_type string to enum
        proposal_type_str = data.get("proposal_type", "open")
        proposal_type = (
            ProposalType.DIRECT if proposal_type_str == "direct" else ProposalType.OPEN
        )

        # Una sala dell'elenco diventa il collegamento; un testo libero resta.
        location = data["location"].strip() if data.get("location") else ""
        billiard_hall_id = None
        if location:
            from models.location.sale import trova_sala

            sala = trova_sala(location)
            if sala:
                location, billiard_hall_id = sala.name, sala.id

        # Parse match format (single, multi, free)
        match_format = data.get("match_format", "single")

        # Determine distance and multi-set configuration based on format
        if match_format == "free":
            # Free format: no distance limit
            distance = None
            is_multi_set = False
            match_distance = None
            is_race_to = True  # Default, not used for free format
        elif match_format == "multi":
            # Multi-set format
            distance = _intero(data, "set_distance", 5)  # Racks per set
            is_multi_set = True
            match_distance = _intero(data, "match_distance", 3)  # Sets to win
            is_race_to = True  # Sets are always race-to
        else:
            # Single-set format (default)
            distance = _intero(data, "distance", 5)
            is_multi_set = False
            match_distance = None
            is_race_to = data.get("is_race_to", "true").lower() == "true"

        proposal_data = {
            "proposer_id": current_user.id,
            "proposal_type": proposal_type,
            "location": location,
            "billiard_hall_id": billiard_hall_id,  # FK to BilliardHall (if found)
            "scheduled_at": scheduled_at,
            "expires_at": expires_at,
            "discipline": data.get("discipline", Discipline.EIGHT_BALL.value),
            "distance": distance,
            "is_race_to": is_race_to,
            "is_multi_set": is_multi_set,
            "match_distance": match_distance,
            "break_rule": data.get("break_rule", DEFAULT_BREAK_RULE.value),
            "start_rule": data.get("start_rule", DEFAULT_START_RULE.value),
            "description": data.get("description"),
            "match_description": data.get("match_description"),
            "invited_user_ids": (
                [int(uid) for uid in data.getlist("invited_user_ids")]
                if hasattr(data, "getlist")
                else data.get("invited_user_ids", [])
            ),
        }

        proposal = MatchProposalService.create_proposal(**proposal_data)

        if request.is_json:
            return jsonify(
                {
                    "success": True,
                    "proposal_id": proposal.id,
                    "message": "Match proposal created successfully",
                }
            )
        else:
            flash(_("Proposta di sfida creata con successo!"), "success")
            return redirect(
                url_for("individual_match.proposal_detail", proposal_id=proposal.id)
            )

    except PendingConfirmationError as exc:
        return pending_confirmation_response(
            exc, url_for("individual_match.create_proposal")
        )
    except ValueError as e:
        error_msg = str(e)
        if request.is_json:
            return jsonify({"success": False, "error": error_msg}), 400
        else:
            flash(error_msg, "danger")
            invitati = User.query.filter(
                User.id.in_(request.form.getlist("invited_user_ids", type=int))
            ).all()
            return _modulo_della_proposta(request.form, invitati=invitati)


@individual_match_bp.route("/proposals/<int:proposal_id>/accept", methods=["POST"])
@RoleRequirement.player_or_director_required
def accept_proposal(proposal_id):
    """Accept a match proposal."""
    try:
        individual_match = MatchProposalService.accept_proposal(
            proposal_id, current_user.id
        )

        if request.is_json:
            return jsonify(
                {
                    "success": True,
                    "match_id": individual_match.id,
                    "message": "Proposal accepted successfully",
                }
            )
        else:
            flash(_("Proposta accettata con successo!"), "success")
            return redirect(
                url_for("individual_match.match_detail", match_id=individual_match.id)
            )

    except PendingConfirmationError as exc:
        # Chiuse le pendenti si torna alla proposta, da accettare di nuovo.
        return pending_confirmation_response(
            exc, url_for("individual_match.proposal_detail", proposal_id=proposal_id)
        )
    except ValueError as e:
        error_msg = str(e)
        if request.is_json:
            return jsonify({"success": False, "error": error_msg}), 400
        else:
            flash(error_msg, "danger")
            return redirect(
                url_for("individual_match.proposal_detail", proposal_id=proposal_id)
            )


@individual_match_bp.route("/proposals/<int:proposal_id>/cancel", methods=["POST"])
@RoleRequirement.player_or_director_required
def cancel_proposal(proposal_id):
    """Cancel a match proposal (proposer only)."""
    try:
        MatchProposalService.cancel_proposal(proposal_id, current_user.id)

        if request.is_json:
            return jsonify(
                {"success": True, "message": "Proposal cancelled successfully"}
            )
        else:
            flash(_("Proposta annullata con successo!"), "success")
            return redirect(url_for("individual_match.proposal_list"))

    except ValueError as e:
        error_msg = str(e)
        if request.is_json:
            return jsonify({"success": False, "error": error_msg}), 400
        else:
            flash(error_msg, "danger")
            return redirect(
                url_for("individual_match.proposal_detail", proposal_id=proposal_id)
            )


@individual_match_bp.route("/proposals/<int:proposal_id>/delete", methods=["POST"])
@RoleRequirement.player_or_director_required
def delete_proposal(proposal_id):
    """Cancella davvero la proposta: la riga sparisce (solo il proponente).

    Distinta da `cancel_proposal`, che la lascia dov'è marcandola annullata.
    """
    from models.exceptions import DomainError, http_status_for_exception

    try:
        MatchProposalService.delete_proposal(proposal_id, current_user.id)
    except (DomainError, ValueError) as exc:
        stato = http_status_for_exception(exc) if isinstance(exc, DomainError) else 400
        if request.is_json:
            return jsonify({"success": False, "error": str(exc)}), stato
        flash(str(exc), "danger")
        return redirect(
            url_for("individual_match.proposal_detail", proposal_id=proposal_id)
        )

    if request.is_json:
        return jsonify({"success": True})

    flash(_("Proposta cancellata."), "success")
    return redirect(url_for("individual_match.proposal_list"))


@individual_match_bp.route("/proposals/<int:proposal_id>/decline", methods=["POST"])
@RoleRequirement.player_or_director_required
def decline_proposal(proposal_id):
    """Decline a direct match proposal invitation."""
    try:
        # NB: reject_proposal(proposal_id, user_id) — gestisce sia il rifiuto di
        # un invito pendente sia la "dis-accettazione". (Era erroneamente
        # MatchProposalService.reject_invitation, inesistente → 500.)
        MatchProposalService.reject_proposal(proposal_id, current_user.id)

        if request.is_json:
            return jsonify({"success": True, "message": "Proposta rifiutata"})
        else:
            flash(_("Proposta rifiutata."), "info")
            return redirect(
                safe_next_url(request.form.get("next"))
                or url_for("individual_match.proposal_list")
            )

    except Exception as e:
        if request.is_json:
            return safe_json_error(e, "declining proposal")
        else:
            flash(_("Errore interno del server"), "danger")
            return redirect(
                url_for("individual_match.proposal_detail", proposal_id=proposal_id)
            )
