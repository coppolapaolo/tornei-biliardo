"""Proposal CRUD and lifecycle routes for individual matches."""

from typing import Any, Dict, Mapping, Optional, Sequence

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

from models.base import db
from models.individual_match.avvisi import Tratto, scelte_sulla_proposta
from models.individual_match.services import MatchProposalService
from models.individual_match.models import MatchProposal, ProposalType
from models.individual_match.pending_confirmation import PendingConfirmationError
from models.individual_match.proposal_service import scadenza_della_proposta
from models.individual_match.quick_match_service import QuickMatchService
from models.notification.push_service import PushService
from models.sfide.appuntamento import di_una_proposta
from models.sfide.proporre import giorni_dichiarati, modulo_di, valori_per_un_altra_data
from models.sfide.proposte import proposte_di
from models.statistiche.domanda import Domanda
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
        proposte = proposte_di(Domanda.di(current_user.id))
        return render_template("individual_match/proposals.html", p=proposte)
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
            appuntamento=di_una_proposta(proposal, Domanda.di(user_id)),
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

    from models.individual_match.scored_match_service import ScoredMatchService

    ambito = request.args.get("ambito")
    if ambito == "altri_due" and ScoredMatchService.can_score(current_user):
        # La partita di altri due (ADR-084): chi segna sceglie chi ha davanti
        # al tavolo, anche non registrato (ADR-085).
        trovati = users
    else:
        # Anche all'avvio rapido un non registrato si può scegliere: la sfida
        # nasce già in corso. Una proposta no: non saprebbe rispondere.
        trovati = [
            u
            for u in users
            if QuickMatchService.can_be_opponent(u)
            and (ambito == "sfida" or not u.is_placeholder)
        ]
    trovati = trovati[:limit]
    giorni = giorni_dichiarati([u.id for u in trovati])

    return jsonify(
        [
            {
                "id": u.id,
                "username": u.username,
                "avatar_url": u.avatar_url if hasattr(u, "avatar_url") else None,
                "is_placeholder": bool(u.is_placeholder),
                "giorni": sorted(giorni[u.id]),
            }
            for u in trovati
        ]
    )


def _modulo_della_proposta(
    valori: Mapping[str, Any],
    invitati: Sequence[User] = (),
    rivincita_con: Optional[User] = None,
) -> str:
    """Il modulo «Fissa una sfida», coi valori da cui partire.

    Sono quelli della partita da rigiocare, oppure quelli appena inviati: un
    errore non deve costare a chi compila tutto quello che ha scritto. Con
    ``altra_data`` il modulo risponde a un invito, e a chi va lo dice quello.
    """
    from models.location.sale import elenco_per_i_moduli

    invito = _invito_a_cui_rispondo(valori.get("altra_data"))
    if invito is not None:
        invitati = [invito.proposer]
    gioco = {k: v for k, v in _come_si_gioca(valori).items() if v is not None}
    modulo = modulo_di(Domanda.di(current_user.id), invitati, gioco)
    return render_template(
        "individual_match/create_proposal.html",
        modulo=modulo,
        defaults=modulo.gioco,
        sale=elenco_per_i_moduli(),
        valori=valori,
        rematch_opponent=rivincita_con,
        invito=invito,
    )


def _invito_a_cui_rispondo(proposal_id: Any) -> Optional[MatchProposal]:
    """La proposta a cui si risponde «Altra data», se si può ancora farlo."""
    if not proposal_id:
        return None
    proposta = db.session.get(MatchProposal, int(proposal_id))
    if proposta is None or not proposta.can_be_accepted_by(current_user.id):
        return None
    return proposta if proposta.proposal_type == ProposalType.DIRECT else None


def _come_si_gioca(data: Mapping[str, Any]) -> Dict[str, Any]:
    """I campi di «A cosa giocate», ``None`` quelli che il modulo non manda."""
    distanza = data.get("distance")
    if data.get("match_format") == "multi":
        # La rivincita chiama così i triangoli per set.
        distanza = data.get("set_distance") or distanza
    race_to = data.get("is_race_to")
    return {
        "location": data.get("location"),
        "discipline": data.get("discipline") or None,
        "match_format": data.get("match_format") or None,
        "distance": distanza or None,
        "match_distance": data.get("match_distance") or None,
        "is_race_to": None if race_to is None else str(race_to).lower() == "true",
        "break_rule": data.get("break_rule") or None,
        "start_rule": data.get("start_rule") or None,
    }


@individual_match_bp.route("/proposals/create", methods=["GET", "POST"])
@RoleRequirement.player_or_director_required
def create_proposal():
    """Create new match proposal."""
    if request.method == "GET" and request.args.get("altra_data"):
        invito = _invito_a_cui_rispondo(request.args.get("altra_data", type=int))
        if invito is None:
            flash(_("A questo invito non si può più rispondere."), "warning")
            return redirect(url_for("individual_match.proposal_list"))
        return _modulo_della_proposta(
            valori_per_un_altra_data(invito, Domanda.di(current_user.id))
        )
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

        expires_at = scadenza_della_proposta(
            scheduled_at, int(data.get("expires_hours", 1))
        )

        # Convert proposal_type string to enum
        proposal_type_str = data.get("proposal_type", "open")
        proposal_type = (
            ProposalType.DIRECT if proposal_type_str == "direct" else ProposalType.OPEN
        )

        gioco = QuickMatchService.resolve_settings(
            QuickMatchService.SYSTEM_DEFAULTS, _come_si_gioca(data)
        )

        termini = {
            "location": gioco["location"],
            "billiard_hall_id": gioco["billiard_hall_id"],
            "scheduled_at": scheduled_at,
            "expires_at": expires_at,
            "discipline": gioco["discipline"],
            "distance": gioco["distance"],
            "is_race_to": gioco["is_race_to"],
            "is_multi_set": gioco["is_multi_set"],
            "match_distance": gioco["match_distance"],
            "break_rule": gioco["break_rule"],
            "start_rule": gioco["start_rule"],
            "description": data.get("description"),
            "match_description": data.get("match_description"),
        }

        if data.get("altra_data"):
            proposal = MatchProposalService.propose_another_date(
                int(data["altra_data"]), current_user.id, **termini
            )
        else:
            proposal = MatchProposalService.create_proposal(
                proposer_id=current_user.id,
                proposal_type=proposal_type,
                invited_user_ids=(
                    [int(uid) for uid in data.getlist("invited_user_ids")]
                    if hasattr(data, "getlist")
                    else data.get("invited_user_ids", [])
                ),
                **termini,
            )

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
            exc,
            url_for(
                "individual_match.create_proposal", altra_data=data.get("altra_data")
            ),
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
