# routes/player/giudizio.py
"""Il giudizio dopo la gara (ADR-091): la pagina, il voto, la segnalazione.

La pagina è la tavola «Gara3» del progetto dell'accoglienza: il piazzamento di
chi guarda, il giudizio, chi ha organizzato e «La gara non si è giocata». Chi
apre una gara conclusa che può giudicare e non ha ancora giudicato ci arriva
dalla pagina della gara (`admin.competition.gara_detail`); la croce riporta
alla pagina della gara con `?giudizio=dopo`.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from flask import flash, redirect, render_template, request, url_for
from flask_babel import _
from flask_login import current_user, login_required

from models import db
from models.competition.models import Gara
from models.exceptions import DomainError
from models.giudizio.models import EtichettaGiudizio
from models.giudizio.regole import VOTO_MASSIMO, VOTO_MINIMO
from models.giudizio.service import (
    GiudizioService,
    da_giudicare,
    giudizio_di,
    organizzatori_della_gara,
    voto_di_chi_organizza,
)
from utils import player_only

from . import player_bp


def _alla_gara(gara_id: int, **extra: Any):
    return redirect(url_for("admin.competition.gara_detail", gara_id=gara_id, **extra))


def piazzamento_di(gara: Gara, user_id: int) -> Optional[Dict[str, Any]]:
    """Posto, giocatori in classifica, vittorie e differenza rack di chi guarda.

    Dalla classifica dell'ultimo turno, la stessa su cui la chiusura della
    gara scrive le posizioni finali (`SpareggioService.apply_final_positions`).
    None se il giocatore non c'è: la pagina allora non mostra i tre numeri.
    """
    from models.classification.models import RoundClassification
    from models.competition.spareggio_service import SpareggioService

    righe = RoundClassification.ordered_for_display(
        gara.id, SpareggioService.effective_final_round(gara)
    )
    mia = next((r for r in righe if r.user_id == user_id), None)
    if mia is None:
        return None
    # La posizione mostrata, non `position`: a pari merito si mostra la più
    # alta del gruppo e lo si dice (SPECIFICHE.md, «Come si mostra il pari
    # merito»). `position` è quella col sorteggio, che decide ma non si mostra.
    posto = mia.posizione_mostrata
    return {
        "posto": posto,
        "pari_merito": any(
            r.user_id != user_id and r.posizione_mostrata == posto for r in righe
        ),
        "giocatori": len(righe),
        "vittorie": mia.matches_won or 0,
        "rack": mia.rack_difference or 0,
    }


@player_bp.route("/gara/<int:gara_id>/giudizio")
@login_required
@player_only
def giudizio_gara(gara_id: int):
    """La pagina del giudizio. Chi non può (o ha già) giudicato va alla gara."""
    from models.organizzatore.garanzia import puo_contestare

    gara = db.get_or_404(Gara, gara_id)
    giudica = da_giudicare(gara, current_user)
    # Sulla gara di chi non è ancora garante «non ho giocato» lo dice ogni
    # iscritto, anche chi non ha giocato una partita e quindi non vota
    # (ADR-093): per lui la pagina ha solo quel comando.
    solo_contestazione = (
        not giudica
        and puo_contestare(gara, current_user)
        and giudizio_di(gara.id, current_user.id) is None
    )
    if not (giudica or solo_contestazione):
        return _alla_gara(gara_id)

    organizzatori = organizzatori_della_gara(gara)
    organizzatore = organizzatori[0] if organizzatori else None
    return render_template(
        "player/giudizio_gara.html",
        gara=gara,
        piazzamento=piazzamento_di(gara, current_user.id),
        organizzatore=organizzatore,
        voto_organizzatore=(
            voto_di_chi_organizza(organizzatore.id) if organizzatore else None
        ),
        etichette=list(EtichettaGiudizio),
        voti=range(VOTO_MINIMO, VOTO_MASSIMO + 1),
        solo_contestazione=solo_contestazione,
    )


@player_bp.route("/gara/<int:gara_id>/giudizio", methods=["POST"])
@login_required
@player_only
def giudica_gara(gara_id: int):
    """Registra voto ed etichette, poi torna alla gara."""
    db.get_or_404(Gara, gara_id)
    try:
        GiudizioService.giudica(
            gara_id,
            current_user.id,
            request.form.get("voto"),
            request.form.getlist("etichette"),
        )
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(url_for("player.giudizio_gara", gara_id=gara_id))
    flash(_("Grazie: il tuo giudizio è registrato."), "success")
    return _alla_gara(gara_id)


@player_bp.route("/gara/<int:gara_id>/non-giocata", methods=["POST"])
@login_required
@player_only
def segnala_gara_non_giocata(gara_id: int):
    """Registra «la gara non si è giocata» (la conferma la chiede la pagina)."""
    gara = db.get_or_404(Gara, gara_id)
    try:
        GiudizioService.segnala_non_giocata(gara_id, current_user.id)
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(url_for("player.giudizio_gara", gara_id=gara_id))
    # Dal 2026-12-20 non avvisa più l'amministratore: la contestazione agisce
    # da sola, e il messaggio dice che cosa fa (ADR-093).
    if gara.attende_garanzia:
        flash(
            _(
                "Registrato: le tue partite di questa gara non contano più "
                "né per l'ELO né nel tuo profilo."
            ),
            "success",
        )
    else:
        flash(_("Segnalazione registrata."), "success")
    return _alla_gara(gara_id, giudizio="dopo")
