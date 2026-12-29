"""Dashboard, statistics, availability, and admin views for individual matches."""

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
from sqlalchemy import select

from models.base import db
from models.individual_match.services import IndividualMatchService
from models.sfide.riepilogo import riepilogo_di
from models.sfide.testa_a_testa import testa_a_testa as confronto_con
from models.statistiche.domanda import Domanda
from models.user.models import User
from models.user.permissions import RoleRequirement
from utils import admin_required
from utils.route_helpers import torna_alla_sezione

from . import individual_match_bp

logger = logging.getLogger(__name__)


@individual_match_bp.route("/")
@RoleRequirement.player_or_director_required
def dashboard():
    """Individual match dashboard for current user."""
    try:
        return render_template(
            "individual_match/dashboard.html",
            r=riepilogo_di(current_user, Domanda.di(current_user.id)),
        )
    except Exception as e:
        logger.error("Error loading dashboard: %s", e, exc_info=True)
        flash(_("Errore interno del server"), "danger")
        return redirect(url_for("dashboard.dashboard"))


@individual_match_bp.route("/testa_a_testa/<int:user_id>")
@RoleRequirement.player_or_director_required
def testa_a_testa(user_id: int):
    """Le partite fra chi legge e un avversario."""
    altro = db.first_or_404(
        select(User).where(User.id == user_id, User.id != current_user.id)
    )
    return render_template(
        "individual_match/testa_a_testa.html",
        t=confronto_con(altro, Domanda.di(current_user.id)),
    )


@individual_match_bp.route("/statistics")
@RoleRequirement.player_or_director_required
def user_statistics():
    """Il vecchio indirizzo: ora sfide e gare si leggono insieme (ADR-111)."""
    return redirect(url_for("player.statistiche", sezione="partite"))


# Availability and player-discovery routes live in availability.py
# (consolidated onto AvailabilityService — see ADR-032).


# Admin routes
@individual_match_bp.route("/admin/overview")
@admin_required
def admin_overview():
    """Admin overview of all individual matches."""
    try:
        overview_data = IndividualMatchService.get_admin_overview()
        return render_template("individual_match/admin_overview.html", **overview_data)
    except Exception as e:
        logger.error("Error loading admin overview: %s", e, exc_info=True)
        flash(_("Errore interno del server"), "danger")
        return redirect(url_for("dashboard.dashboard"))


# Error handlers
def _puo_aprire_le_sfide() -> bool:
    """L'amministratore no: non gioca (`player_or_director_required`)."""
    return current_user.is_authenticated and not current_user.is_admin


@individual_match_bp.errorhandler(404)
def individual_match_not_found(error):
    """Handle 404 errors in individual match blueprint."""
    if request.is_json:
        return jsonify({"success": False, "error": _("Risorsa non trovata.")}), 404
    return torna_alla_sezione(
        404,
        _("Risorsa non trovata."),
        "individual_match.dashboard",
        puo_aprirla=_puo_aprire_le_sfide(),
    )


@individual_match_bp.errorhandler(403)
def individual_match_access_denied(error):
    """Handle 403 errors in individual match blueprint."""
    if request.is_json:
        return jsonify({"success": False, "error": _("Accesso negato.")}), 403
    return torna_alla_sezione(
        403,
        _("Accesso negato."),
        "individual_match.dashboard",
        puo_aprirla=_puo_aprire_le_sfide(),
    )
