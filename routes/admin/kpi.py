"""Le pagine dei KPI dell'amministratore (ADR-100)."""

from __future__ import annotations

from flask import Blueprint, render_template
from flask_login import login_required

from models.kpi.misure import (
    GIORNI_PER_COMINCIARE,
    GIORNI_PER_UNA_TAPPA,
    SETTIMANE_DI_RITORNO,
)
from models.kpi.pagina import pagina_kpi
from models.kpi.zone import PERSONE_PER_SETTIMANA, SETTIMANE_BUONE
from utils import admin_required

kpi_bp = Blueprint("kpi", __name__)


@kpi_bp.route("/")
@login_required
@admin_required
def index():
    """Come vivono le community, in poche domande."""
    return render_template(
        "admin/kpi.html",
        kpi=pagina_kpi(),
        giorni_per_cominciare=GIORNI_PER_COMINCIARE,
        giorni_per_una_tappa=GIORNI_PER_UNA_TAPPA,
        settimane_di_ritorno=SETTIMANE_DI_RITORNO,
        persone_per_settimana=PERSONE_PER_SETTIMANA,
        settimane_buone=SETTIMANE_BUONE,
    )


@kpi_bp.route("/performance")
@login_required
@admin_required
def performance():
    """Quanto costa calcolare le classifiche a richiesta (ADR-037)."""
    from models.gamification.community_leaderboard_service import (
        CommunityLeaderboardService,
    )

    return render_template(
        "admin/kpi_performance.html",
        perf=CommunityLeaderboardService.performance_stats(),
    )
