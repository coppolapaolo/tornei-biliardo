"""Onboarding obbligatorio (ADR-035).

Pagina dedicata, brevissima, mostrata una volta sola a ogni utente (al primo
login per gli account esistenti — backfill). L'obbligatorietà è imposta
server-side dall'hook ``enforce_onboarding`` in ``app.py``: finché
``onboarding_completed`` è ``False`` l'utente non-admin viene reindirizzato qui.

Step (design V3 §7, riconciliato ADR-033/034):
1. *Dove*: città home (fallback prossimità) + selezione sale (disponibilità).
2. *Cosa*: interessi (drill / match / tornei).
3. *Chi*: nome e cognome, facoltativi. Se un giocatore non registrato si
   chiama così, dopo l'onboarding si propone di riscattarlo (ADR-086).

Tutti i campi sono opt-in; completare la pagina segna l'onboarding come fatto.
"""

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
)
from flask_babel import gettext as _
from flask_login import login_required, current_user

from models.location.sale import sale_attive
from models.user.onboarding_service import OnboardingService, VALID_INTERESTS
from utils.safe_redirect import safe_next_url

onboarding_bp = Blueprint("onboarding", __name__)


@onboarding_bp.route("/onboarding", methods=["GET", "POST"])
@login_required
def onboarding():
    """Mostra (GET) o completa (POST) l'onboarding dell'utente corrente."""
    # Dove stava andando: chi si registra dal link di una gara arriva qui al
    # primo login, e alla fine deve ritrovarsi sulla gara.
    next_url = safe_next_url(request.args.get("next"))

    if request.method == "POST":
        home_city = request.form.get("home_city", "")
        venue_ids = request.form.getlist("venue_ids")
        interests = [
            i for i in request.form.getlist("interests") if i in VALID_INTERESTS
        ]

        utente = OnboardingService.complete_onboarding(
            user_id=current_user.id,
            home_city=home_city,
            venue_ids=venue_ids,
            interests=interests,
            first_name=request.form.get("first_name", ""),
            last_name=request.form.get("last_name", ""),
            home_city_id=request.form.get("home_city_id", type=int),
        )

        flash(_("Tutto pronto! Buon divertimento."), "success")
        # Chi ha già giocato in sala senza account può trovarsi fra i non
        # registrati con il suo nome (ADR-086): prima della dashboard, glieli
        # mostriamo. Nessuno con quel nome, nessun passo in più.
        from models.identita.claim_service import ClaimService

        if ClaimService.omonimi(utente):
            return redirect(url_for("riscatto.omonimi", next=next_url))
        return redirect(next_url or url_for("dashboard.dashboard"))

    active_venues = sale_attive()
    # La città: quella del profilo, oppure — solo se il profilo non ne ha —
    # quella scelta prima di registrarsi sulla home pubblica (cookie della
    # zona, ADR-088), come proposta. Il campo del profilo passa da
    # `citta_dal_modulo`, che collega un nome scritto a mano solo se indica un
    # comune solo: la zona lo risolverebbe al più popoloso degli omonimi, e
    # salvando senza toccare il campo il profilo finirebbe su un comune mai
    # scelto.
    from routes.zona import zona_corrente
    from models.location.zona import ZonaService

    if current_user.home_city or current_user.home_city_id:
        citta_nome, citta_id = ZonaService.citta_dal_modulo(
            current_user.home_city, current_user.home_city_id
        )
    else:
        zona = zona_corrente()
        citta_nome = zona.nome if zona else ""
        citta_id = zona.citta_id if zona else None
    return render_template(
        "onboarding.html",
        active_venues=active_venues,
        valid_interests=VALID_INTERESTS,
        citta_nome=citta_nome or "",
        citta_id=citta_id,
        citta_vive=ZonaService.citta_dove_si_gioca(),
    )
