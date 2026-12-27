"""I percorsi di scoperta: la pagina, e quali proporre in home (ADR-107)."""

from __future__ import annotations

from flask import render_template, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from models.percorsi.service import PercorsiService, avanzamenti, percorsi_nascosti
from utils import player_only
from utils.route_helpers import handle_service_action

from . import player_bp


@player_bp.route("/percorsi")
@login_required
@player_only
def percorsi():
    """Tutti i percorsi, con le tappe fatte e quelle da fare."""
    return render_template(
        "player/percorsi.html",
        avanzamenti=avanzamenti(current_user.id),
        nascosti=percorsi_nascosti(current_user),
    )


@player_bp.route("/percorsi/<codice>/nascondi", methods=["POST"])
@login_required
@player_only
def nascondi_percorso(codice: str):
    """«Non mi interessa», dalla scheda in home."""
    return handle_service_action(
        action=lambda: PercorsiService.nascondi(current_user.id, codice),
        redirect_url=url_for("dashboard.dashboard"),
        success_message=_("Non te lo proponiamo più. Lo ritrovi in Profilo, Percorsi."),
        error_prefix=None,
    )


@player_bp.route("/percorsi/<codice>/riprendi", methods=["POST"])
@login_required
@player_only
def riprendi_percorso(codice: str):
    """Rimette in home un percorso nascosto."""
    return handle_service_action(
        action=lambda: PercorsiService.riprendi(current_user.id, codice),
        redirect_url=url_for("player.percorsi"),
        success_message=_("Tornerà nella home."),
        error_prefix=None,
    )
