"""Player availability and discovery routes for individual matches.

Consolidated home of the player-availability surface (location string +
billiard-hall venue) and player discovery. Previously this lived as a
separate, partly-broken set of routes on the ``player`` blueprint
(``routes/player/proposals.py``); it was unified here onto
``AvailabilityService`` as the single source of truth.

See docs/adr/ADR-032-availability-surface-consolidation.md.
"""

from flask import render_template, request, redirect, url_for, flash
from flask_babel import _
from flask_login import current_user

from models.base import db
from models.exceptions import ValidationError
from models.individual_match.availability_service import AvailabilityService
from models.location.models import BilliardHall
from models.location.sale import sale_attive
from models.location.zona import RAGGI_KM, ZonaService
from models.sfide.trovare import Mostra, settimana, trova
from models.statistiche.domanda import Domanda
from models.user.permissions import RoleRequirement
from utils.route_helpers import ajax_error, ajax_success, is_ajax_request

from ..zona import zona_corrente
from . import individual_match_bp

_TRUTHY = ("true", "on", "1")


def _wants_json() -> bool:
    """True when the caller expects a JSON response (AJAX or JSON body)."""
    return is_ajax_request() or request.is_json


def _form_bool(data, key: str, default: bool = False) -> bool:
    """Parse a checkbox/boolean field from form or JSON data."""
    raw = data.get(key)
    if raw is None:
        return default
    return str(raw).lower() in _TRUTHY


def _form_day_ints(data, key: str) -> list[int]:
    """Parse a multi-value day field (form getlist or JSON list) to ints."""
    if hasattr(data, "getlist"):
        values = data.getlist(key)
    else:
        values = data.get(key) or []
    return [int(d) for d in values if str(d).isdigit()]


def _fascia_scritta(data) -> str:
    """La fascia oraria: due orologi nella pagina, una riga sola via JSON."""
    dalle, alle = data.get("dalle") or "", data.get("alle") or ""
    if dalle or alle:
        return f"{dalle}-{alle}"
    return (data.get("preferred_times") or "").strip()


@individual_match_bp.route("/availability")
@RoleRequirement.player_or_director_required
def manage_availability():
    """Manage player availability (billiard-hall venues, ADR-033)."""
    preferences = AvailabilityService.get_user_availability_preferences(current_user.id)
    active_venues = sale_attive()

    return render_template(
        "individual_match/availability.html",
        venues=preferences["venues"],
        active_venues=active_venues,
        settimana=settimana(),
    )


@individual_match_bp.route("/availability/venue", methods=["POST"])
@RoleRequirement.player_or_director_required
def set_venue_availability():
    """Set or update availability for a specific billiard hall (venue)."""
    data = request.get_json() if request.is_json else request.form

    venue_id = data.get("venue_id")
    try:
        venue_id = int(venue_id) if venue_id not in (None, "") else None
    except (TypeError, ValueError):
        venue_id = None

    # Unchecked HTML checkboxes are omitted from the POST body, so a missing
    # value means "not available" (matches the form's switch semantics).
    is_available = _form_bool(data, "is_available", default=False)
    preferred_times = _fascia_scritta(data)
    day_ints = _form_day_ints(data, "available_days")

    if not venue_id:
        return _availability_error(
            _("Devi selezionare una sala"),
            redirect_endpoint="individual_match.manage_availability",
        )

    try:
        AvailabilityService.set_venue_availability(
            user_id=current_user.id,
            billiard_hall_id=venue_id,
            is_available=is_available,
            available_days=day_ints or None,
            preferred_times=preferred_times or None,
        )
    except ValidationError as errore:
        # Una fascia oraria che non si capisce: si dice, non si scarta (#216).
        return _availability_error(
            str(errore),
            redirect_endpoint="individual_match.manage_availability",
        )

    venue = db.session.get(BilliardHall, venue_id)
    venue_name = venue.name if venue else _("Sala #%(id)s", id=venue_id)

    if _wants_json():
        return ajax_success()

    flash(_("Disponibilità aggiornata per %(loc)s", loc=venue_name), "success")
    return redirect(url_for("individual_match.manage_availability"))


@individual_match_bp.route(
    "/availability/venue/<int:availability_id>/remove", methods=["POST"]
)
@RoleRequirement.player_or_director_required
def remove_venue_availability(availability_id):
    """Delete a venue-based availability record owned by the current user."""
    removed = AvailabilityService.remove_venue_availability(
        user_id=current_user.id, availability_id=availability_id
    )
    return _availability_remove_response(removed)


@individual_match_bp.route("/availability/discover")
@RoleRequirement.player_or_director_required
def discover_players():
    """«Trova un avversario»: chi gioca nella zona di chi legge (ADR-088)."""
    zona = zona_corrente()
    return render_template(
        "individual_match/discover_players.html",
        ricerca=trova(
            Domanda.di(current_user.id),
            zona,
            Mostra.da_valore(request.args.get("mostra")),
            request.args.get("q", ""),
        ),
        scelte=list(Mostra),
        settimana=settimana(),
        zona=zona,
        raggi=RAGGI_KM,
        citta_vive=ZonaService.citta_dove_si_gioca(),
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _availability_error(message: str, redirect_endpoint: str):
    """Return a JSON 400 or a flashed redirect depending on the request type."""
    if _wants_json():
        return ajax_error(message)
    flash(message, "danger")
    return redirect(url_for(redirect_endpoint))


def _availability_remove_response(removed: bool):
    """Shared response for the two remove endpoints."""
    if not removed:
        if _wants_json():
            return ajax_error(_("Record non trovato"), status=404)
        flash(_("Disponibilità non trovata"), "warning")
        return redirect(url_for("individual_match.manage_availability"))

    if _wants_json():
        return ajax_success()
    flash(_("Disponibilità rimossa"), "success")
    return redirect(url_for("individual_match.manage_availability"))
