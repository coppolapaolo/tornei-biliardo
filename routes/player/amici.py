# routes/player/amici.py
"""Gli amici di un giocatore: la pagina, le richieste, le risposte (ADR-122)."""

from typing import Callable

from flask import render_template, request, url_for
from flask_babel import _
from flask_login import current_user, login_required

from models.player.amici import pagina_amici
from models.user.amicizia_service import AmiciziaService, Rapporto
from utils import player_only
from utils.route_helpers import handle_service_action
from utils.safe_redirect import safe_next_url

from . import player_bp


@player_bp.route("/amici")
@login_required
@player_only
def amici():
    """«I tuoi amici»: richieste, amici, suggerimenti e ricerca per nome."""
    pagina = pagina_amici(current_user.id)
    cercato = request.args.get("cerca")
    gia_in_pagina = {u.id for u in pagina.amici + pagina.da_valutare + pagina.chieste}
    return render_template(
        "player/amici.html",
        pagina=pagina,
        cercato=cercato,
        trovati=AmiciziaService.cerca(
            cercato or "", escludi=gia_in_pagina | {current_user.id}
        ),
    )


@player_bp.route("/amici/chiedi", methods=["POST"])
@login_required
@player_only
def chiedi_amicizia():
    return _esegui(
        AmiciziaService.chiedi,
        lambda rapporto: (
            _("Adesso siete amici.")
            if rapporto is Rapporto.AMICI
            else _("Richiesta inviata.")
        ),
    )


@player_bp.route("/amici/accetta", methods=["POST"])
@login_required
@player_only
def accetta_amicizia():
    return _esegui(AmiciziaService.accetta, lambda _esito: _("Adesso siete amici."))


@player_bp.route("/amici/rifiuta", methods=["POST"])
@login_required
@player_only
def rifiuta_amicizia():
    return _esegui(
        AmiciziaService.rifiuta,
        lambda _esito: _("Richiesta rifiutata. Chi l'ha mandata non viene avvisato."),
    )


@player_bp.route("/amici/togli", methods=["POST"])
@login_required
@player_only
def togli_amico():
    return _esegui(
        AmiciziaService.togli,
        lambda _esito: _("Non siete più amici. L'altra persona non viene avvisata."),
    )


def _esegui(azione: Callable, messaggio: Callable):
    """Fa ``azione`` sulla persona del modulo e torna alla pagina di partenza."""
    altro_id = request.form.get("user_id", type=int) or 0
    return handle_service_action(
        action=lambda: azione(current_user.id, altro_id),
        redirect_url=safe_next_url(request.form.get("next")) or url_for("player.amici"),
        success_message=messaggio,
        error_prefix=None,
    )
