"""«Le tue statistiche»: una pagina, una sezione per volta (ADR-111)."""

from __future__ import annotations

from flask import render_template, request
from flask_login import current_user, login_required

from models.certificazione import Vista
from models.statistiche.domanda import MIN_PARTITE, Domanda, Periodo
from models.challenge.vocabulary import CategoryAxis
from models.obiettivo import MAX_ATTIVI, obiettivi_aperti
from models.statistiche.pagina import (
    pagina_allenamento,
    pagina_gare,
    pagina_panoramica,
    pagina_partite,
)
from utils import player_only

from . import player_bp


@player_bp.route("/statistiche")
@login_required
@player_only
def statistiche():
    """Le statistiche di chi le apre. Un parametro sconosciuto vale il predefinito."""
    domanda = Domanda.di(
        current_user.id,
        periodo=Periodo.da_valore(request.args.get("periodo")),
        vista=Vista.da_valore(request.args.get("vista")),
    )
    guscio = dict(domanda=domanda, periodi=list(Periodo), viste=list(Vista))

    sezione = request.args.get("sezione")

    if sezione == "partite":
        return render_template(
            "player/statistiche/partite.html",
            sezione="partite",
            pagina=pagina_partite(domanda),
            min_partite=MIN_PARTITE,
            **guscio,
        )
    if sezione == "gare":
        return render_template(
            "player/statistiche/gare.html",
            sezione="gare",
            pagina=pagina_gare(domanda),
            min_partite=MIN_PARTITE,
            **guscio,
        )
    if sezione == "allenamento":
        in_gesti = request.args.get("asse") == CategoryAxis.GESTO.value
        asse = CategoryAxis.GESTO if in_gesti else CategoryAxis.ABILITA
        return render_template(
            "player/statistiche/allenamento.html",
            sezione="allenamento",
            pagina=pagina_allenamento(domanda, asse),
            obiettivi=obiettivi_aperti(current_user.id),
            max_obiettivi=MAX_ATTIVI,
            **guscio,
        )
    return render_template(
        "player/statistiche/panoramica.html",
        sezione="panoramica",
        pagina=pagina_panoramica(domanda),
        **guscio,
    )
