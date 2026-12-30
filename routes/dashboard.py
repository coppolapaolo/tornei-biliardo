from __future__ import annotations
from flask import Blueprint, render_template, request
from flask_login import login_required, current_user

from models.dashboard.services import DashboardService
from models.competition.services import GaraService
from models.identita.claim_service import ClaimService
from models.kpi.cronaca import Argomento
from models.kpi.oggi import (
    GIORNI_DI_CRONACA,
    GIORNI_DI_CRONACA_AL_MASSIMO,
    pagina_oggi,
)
from utils import admin_required
from utils.activity_feedback_view import claim_activity_feedback_view

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/dashboard", methods=["GET"])
@login_required
def dashboard() -> str:
    """Rotta unica che instrada al wrapper corretto in base al ruolo più alto.
    Priorità: Admin > Director > Player. Supporta ?campionato_id=..."""
    campionato_id = request.args.get("campionato_id", type=int)
    gara_id = request.args.get("gara_id", type=int)

    # Regola difensiva se arrivano entrambi:
    # - se gara è standalone, consideriamo quella e ignoriamo il campionato
    # - se gara NON è standalone, usiamo il suo campionato_id (se non presente)
    if campionato_id and gara_id:
        # Use service layer instead of direct database access
        p = GaraService.get_gara_by_id(gara_id)
        if p is not None:
            if p.campionato_id is None:
                campionato_id = None  # standalone: mostra come gara
            else:
                # gara di campionato: ignora gara, forza campionato_id se manca
                gara_id = None
                campionato_id = campionato_id or p.campionato_id

    if getattr(current_user, "is_admin", False):
        return _oggi()

    # Il blocco «Come stai andando» e' un saluto: si mostra una volta per
    # sessione, al primo ingresso dopo il login, e poi lascia il posto alle
    # cose da fare. Il turno si consuma qui — dentro il ramo che disegna
    # davvero la dashboard, non prima, altrimenti lo brucerebbe anche l'admin,
    # che quel blocco non ce l'ha.
    if getattr(current_user, "is_director", False):
        vm = DashboardService.for_director(
            current_user.id,
            selected_campionato_id=campionato_id,
            selected_gara_id=gara_id,
            with_activity_feedback=claim_activity_feedback_view(current_user.id),
        )
        return render_template("dashboard/director.html", vm=vm)

    vm = DashboardService.for_player(
        current_user.id,
        selected_campionato_id=campionato_id,
        selected_gara_id=gara_id,
        with_activity_feedback=claim_activity_feedback_view(current_user.id),
    )
    return render_template("dashboard/player.html", vm=vm)


def _oggi() -> str:
    """La home dell'amministratore: che cosa succede adesso (ADR-125)."""
    argomento = request.args.get("argomento", type=Argomento)
    giorni = request.args.get("giorni", GIORNI_DI_CRONACA, type=int)
    return render_template(
        "admin/come_va/oggi.html",
        pagina=pagina_oggi(
            current_user,
            ClaimService.da_decidere_per(current_user, solo_destinatario=True),
            argomento,
            giorni,
        ),
        argomento=argomento,
        argomenti=list(Argomento),
        giorni=giorni,
        altri_giorni=min(giorni + 7, GIORNI_DI_CRONACA_AL_MASSIMO),
    )


@dashboard_bp.route("/dashboard/gare", methods=["GET"])
@login_required
@admin_required
def gare() -> str:
    """Tutte le gare e i campionati, per l'amministratore."""
    return render_template("dashboard/admin.html", vm=DashboardService.for_admin())
