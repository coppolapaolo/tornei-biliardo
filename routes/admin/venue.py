# routes/admin/venue.py
"""Venue management blueprint for admin interface."""

import os
from collections import defaultdict
from typing import Any, Dict, Optional, cast

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_babel import gettext as _
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from models import BilliardHall
from models.base import db, utc_now
from models.kpi.calendario import oggi
from models.kpi.sale import conti_delle_sale
from models.location import gestione, scheda, unione
from models.location.sale import sale_attive, verifica_nome_e_citta
from models.location.services import LocationService
from models.statistiche.domanda import Periodo
from models.statistiche.pagina_sala import pagina_sala
from models.user.models import User, VenueManagerRequest
from utils import admin_required, venue_editor_required, venue_manager_required
from utils.image_upload import estensione_ammessa, salva_immagine_ridimensionata
from utils.route_helpers import handle_service_action, safe_json_error

# Venue management blueprint
venue_bp = Blueprint("venue", __name__)


#: Le voci della scheda scritte come testo libero.
CAMPI_DI_TESTO = (
    "name",
    "address",
    "city",
    "postal_code",
    "phone",
    "email",
    "website",
    "business_hours",
)
#: Le voci che sono numeri, e come si leggono.
CAMPI_NUMERICI = {
    "number_of_tables": int,
    "hourly_rate": float,
    "latitude": float,
    "longitude": float,
}


def _scheda_dal_modulo() -> Dict[str, Any]:
    """Le voci della scheda che il modulo ha mandato; None se vuote.

    Un numero malformato è un errore, non un campo vuoto: un refuso nella
    latitudine cancellerebbe in silenzio la posizione della sala.
    """

    def testo(campo: str) -> Optional[str]:
        return request.form[campo].strip() or None

    dati: Dict[str, Any] = {c: testo(c) for c in CAMPI_DI_TESTO if c in request.form}
    if "name" in dati and not dati["name"]:
        raise ValueError(_("Il nome della sala è obbligatorio"))
    for campo, numero in CAMPI_NUMERICI.items():
        if campo in request.form:
            scritto = testo(campo)
            try:
                dati[campo] = numero(scritto) if scritto else None
            except ValueError:
                raise ValueError(
                    _("Valore numerico non valido (tavoli, tariffa o coordinate).")
                )
    for elenco, campo in (("table_types", "table_types"), ("servizi", "amenities")):
        if campo in request.form:
            voci = request.form[campo].split(",")
            dati[elenco] = [v.strip() for v in voci if v.strip()]
    return dati


def _chi() -> User:
    return cast(User, current_user)


@venue_bp.route("/venues")
@login_required
def venues_list():
    """Le sale: con statistiche e comandi per l'admin, da sfogliare per gli altri."""
    gestori = gestione.gestori_per_sala()
    if not current_user.is_admin:
        return render_template(
            "player/venues.html", venues=sale_attive(), gestori=gestori
        )

    venues = BilliardHall.query.order_by(
        BilliardHall.is_active.desc(), BilliardHall.name
    ).all()
    conti = conti_delle_sale()
    richieste = defaultdict(list)
    for richiesta in gestione.richieste_in_attesa():
        richieste[richiesta.venue_id].append(richiesta)
    return render_template(
        "admin/venues_list.html",
        venues_with_stats=[
            {
                "venue": venue,
                "conto": conti[venue.id],
                "manager": gestori.get(venue.id),
                "pending_requests": richieste[venue.id],
            }
            for venue in venues
        ],
    )


@venue_bp.route("/venues/<int:venue_id>")
@login_required
def venue_detail(venue_id):
    """La scheda di una sala; chi la gestisce ha anche i comandi."""
    venue = db.get_or_404(BilliardHall, venue_id)
    if not venue.is_active and not current_user.is_admin:
        abort(404)

    gestisce = current_user.can_manage_venue(venue_id)
    puo_correggere = current_user.can_edit_venue(venue_id)
    contesto: Dict[str, Any] = {
        "venue": venue,
        "conto": conti_delle_sale()[venue_id],
        "manager": gestione.gestore_di(venue_id),
        "can_edit": puo_correggere,
        "mia_richiesta": gestione.richiesta_in_attesa_di(current_user.id, venue_id),
        "richieste": gestione.richieste_in_attesa(venue_id) if gestisce else [],
        "ultima_modifica": scheda.ultima_modifica(venue_id),
        # Per intero solo a chi cura la scheda: fra i valori di prima può
        # esserci un telefono che qualcuno ha tolto apposta.
        "storia": scheda.storia_della_scheda(venue_id) if puo_correggere else None,
    }
    if gestisce:
        return render_template("admin/venue_detail.html", **contesto)
    return render_template("player/venue_detail.html", **contesto)


@venue_bp.route("/venues/<int:venue_id>/come-va")
@venue_manager_required
def come_va(venue_id):
    """Chi gioca nella sala, quando e dove: solo per chi la gestisce."""
    periodo = Periodo.da_valore(request.args.get("periodo"))
    venue = db.get_or_404(BilliardHall, venue_id)
    return render_template(
        "admin/venue_come_va.html",
        venue=venue,
        periodo=periodo,
        periodi=list(Periodo),
        pagina=pagina_sala(venue, periodo, oggi()),
    )


@venue_bp.route("/venues/new", methods=["GET", "POST"])
@admin_required
def create_venue():
    """Crea nuova sala biliardo"""
    if request.method == "POST":
        try:
            dati = _scheda_dal_modulo()
            if not dati.get("name"):
                raise ValueError(_("Il nome della sala è obbligatorio"))
            if not dati.get("number_of_tables"):
                raise ValueError(_("Il numero di tavoli è obbligatorio"))
            verifica_nome_e_citta(dati["name"], dati.get("city"))
            dati["amenities"] = dati.pop("servizi", None)
            venue = LocationService.create_billiard_hall(**dati)
        except ValueError as e:
            flash(str(e), "error")
        else:
            flash(_("Sala aggiunta."), "success")
            return redirect(url_for("admin.venue.venue_detail", venue_id=venue.id))

    return render_template("admin/venue_form.html", venue=None)


@venue_bp.route("/venues/<int:venue_id>/edit", methods=["GET", "POST"])
@venue_editor_required
def edit_venue(venue_id):
    """Corregge la scheda di una sala."""
    venue = db.get_or_404(BilliardHall, venue_id)

    if request.method == "POST":
        try:
            LocationService.update_billiard_hall(
                venue_id, autore=_chi(), **_scheda_dal_modulo()
            )
        except ValueError as e:
            flash(str(e), "error")
        else:
            flash(_("Scheda aggiornata."), "success")
            return redirect(url_for("admin.venue.venue_detail", venue_id=venue_id))

    return render_template("admin/venue_form.html", venue=venue)


@venue_bp.route("/venues/<int:venue_id>/delete", methods=["POST"])
@admin_required
def delete_venue(venue_id):
    """Disattiva sala biliardo (soft delete)"""
    return handle_service_action(
        action=lambda: LocationService.set_venue_active(venue_id, False, _chi()),
        redirect_url=url_for("admin.venue.venues_list"),
        success_message="Sala biliardo disattivata.",
        error_prefix=None,
    )


@venue_bp.route("/venues/<int:venue_id>/activate", methods=["POST"])
@admin_required
def activate_venue(venue_id):
    """Attiva sala biliardo"""
    return handle_service_action(
        action=lambda: LocationService.set_venue_active(venue_id, True, _chi()),
        redirect_url=url_for("admin.venue.venues_list"),
        success_message="Sala biliardo attivata.",
        error_prefix=None,
    )


@venue_bp.route("/venues/<int:venue_id>/unisci")
@admin_required
def merge_venue_page(venue_id):
    """Unire un doppione a un'altra sala, o cancellare una sala mai usata.

    Con ``in`` nell'indirizzo la sala che resta è scelta, e la pagina mostra
    che cosa si sposta prima di confermare.
    """
    venue = db.get_or_404(BilliardHall, venue_id)
    altre = unione.altre_sale(venue)
    scelta = request.args.get("in", type=int)
    return render_template(
        "admin/venue_unisci.html",
        venue=venue,
        altre=altre,
        resta=next((s for s in altre if s.id == scelta), None),
        usi={uso.value: quanti for uso, quanti in unione.usi_della_sala(venue).items()},
        conti=conti_delle_sale(),
        gestori=gestione.gestori_per_sala(),
    )


@venue_bp.route("/venues/<int:venue_id>/unisci", methods=["POST"])
@admin_required
def merge_venue(venue_id):
    """Unisce la sala a quella scelta. Non si annulla."""
    doppione = db.get_or_404(BilliardHall, venue_id).name
    resta_id = request.form.get("resta_id", type=int) or abort(400)
    return handle_service_action(
        action=lambda: unione.unisci(venue_id, resta_id, _chi()),
        redirect_url=url_for("admin.venue.venues_list"),
        success_message=lambda resta: _(
            "«%(doppione)s» unita a «%(resta)s».", doppione=doppione, resta=resta.name
        ),
        error_prefix=None,
    )


@venue_bp.route("/venues/<int:venue_id>/cancella", methods=["POST"])
@admin_required
def remove_venue(venue_id):
    """Cancella davvero una sala a cui non si appoggia niente."""
    return handle_service_action(
        action=lambda: unione.cancella(venue_id, _chi()),
        redirect_url=url_for("admin.venue.venues_list"),
        success_message=lambda nome: _("Sala «%(nome)s» cancellata.", nome=nome),
        error_prefix=None,
    )


@venue_bp.route("/venues/<int:venue_id>/toggle", methods=["POST"])
@admin_required
def toggle_venue_status(venue_id):
    """API AJAX per cambiare stato venue (is_active o verified)"""
    data = request.get_json()
    field = data.get("field") if data else None
    raw_value = data.get("value") if data else None

    if field not in ["is_active", "verified"]:
        return jsonify({"success": False, "message": "Campo non valido"}), 400

    # Coercizione esplicita a bool: la colonna e' Boolean e una stringa
    # ('false') o None passati cosi' com'erano finivano in TypeError al
    # commit (500) o NULL nel campo.
    if isinstance(raw_value, bool):
        value = raw_value
    elif isinstance(raw_value, str) and raw_value.strip().lower() in ("true", "1"):
        value = True
    elif isinstance(raw_value, str) and raw_value.strip().lower() in ("false", "0"):
        value = False
    else:
        # Solo true/false espliciti: una stringa qualsiasi ("maybe") NON deve
        # diventare False e disattivare la sala.
        return jsonify({"success": False, "message": "Valore non valido"}), 400

    try:
        if field == "is_active":
            venue = LocationService.set_venue_active(venue_id, value, _chi())
            message = f"Sala '{venue.name}' {'attivata' if value else 'disattivata'}."
        else:
            venue = LocationService.set_venue_verified(venue_id, value, _chi())
            message = (
                f"Sala '{venue.name}' {'verificata' if value else 'non verificata'}."
            )

        return jsonify({"success": True, "message": message})

    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 404
    except Exception as e:
        return safe_json_error(e, "toggling venue status")


@venue_bp.route("/venues/<int:venue_id>/table_numbers", methods=["POST"])
@venue_manager_required
def update_table_numbers(venue_id):
    """Aggiorna numerazione tavoli"""
    table_numbers = request.form.get("table_numbers", "")

    return handle_service_action(
        action=lambda: LocationService.update_venue_table_numbers(
            venue_id, table_numbers, _chi()
        ),
        redirect_url=url_for("admin.venue.venue_detail", venue_id=venue_id),
        success_message=_("Numerazione dei tavoli aggiornata."),
        error_prefix=None,
    )


@venue_bp.route("/venues/<int:venue_id>/photo", methods=["POST"])
@venue_manager_required
def upload_photo(venue_id):
    """Carica foto per la sala biliardo"""
    db.get_or_404(BilliardHall, venue_id)  # 404 se la venue non esiste

    if "photo" not in request.files:
        flash(_("Nessuna foto selezionata"), "error")
        return redirect(url_for("admin.venue.venue_detail", venue_id=venue_id))

    file = request.files["photo"]
    if file.filename == "":
        flash(_("Nessuna foto selezionata"), "error")
        return redirect(url_for("admin.venue.venue_detail", venue_id=venue_id))

    if file and _allowed_file(file.filename):
        try:
            filename = secure_filename(
                f"venue_{venue_id}_{utc_now().strftime('%Y%m%d_%H%M%S')}"
                f"_{file.filename}"
            )

            # Use centralized image path management
            from utils.image_paths import ImagePathManager

            # Create upload directory if it doesn't exist
            ImagePathManager.ensure_venue_upload_dir()
            upload_dir = ImagePathManager.get_venue_upload_dir()

            file_path = os.path.join(upload_dir, filename)

            # Resize and optimize image (file I/O — not DB-related)
            _resize_and_save_image(file, file_path)

            # Update venue photo in DB via service
            venue_db_path = ImagePathManager.get_venue_db_path(filename)
            LocationService.update_venue_photo(venue_id, venue_db_path, _chi())

            flash(_("Foto caricata."), "success")
        except Exception as e:
            flash(f"Errore nel caricamento foto: {e}", "error")
    else:
        flash(_("Formato file non supportato. Usa JPG, PNG o GIF."), "error")

    return redirect(url_for("admin.venue.venue_detail", venue_id=venue_id))


@venue_bp.route("/venues/names")
@admin_required
def venue_names_api():
    """API per i nomi delle venue (per la datalist delle location esistenti)."""
    venues = sale_attive()
    venue_names = [venue.name for venue in venues]

    return jsonify(venue_names)


def _resize_and_save_image(file, save_path, max_size=(400, 300), quality=80):
    """Ridimensiona e salva. Il lavoro vero sta in `utils.image_upload`.

    Resta qui come nome storico perché è quello che le route di questo modulo
    usano; la funzione condivisa serve anche alle locandine della vetrina
    (issue #235), che vogliono le stesse attenzioni con misure diverse.
    """
    salva_immagine_ridimensionata(file, save_path, max_size=max_size, quality=quality)


def _allowed_file(filename):
    """Check if file extension is allowed"""
    return estensione_ammessa(filename)


# ────────────────────────────────────────────────────────────────────────────────
# CHI GESTISCE LA SALA (ADR-102)
# ────────────────────────────────────────────────────────────────────────────────


@venue_bp.route("/manager-requests")
@admin_required
def venue_manager_requests():
    """Le richieste in attesa di un gestore che non risponde."""
    return render_template(
        "admin/venue_manager_requests.html", requests=gestione.richieste_in_attesa()
    )


@venue_bp.route("/manager-requests/<int:request_id>/process", methods=["POST"])
@login_required
def process_venue_manager_request(request_id):
    """Passa la sala a chi l'ha chiesta, o rifiuta.

    Risponde chi la gestisce, o l'amministratore: lo controlla `rispondi`.
    """
    richiesta = db.get_or_404(VenueManagerRequest, request_id)
    azione = request.form.get("action")
    if azione not in ("approve", "reject"):
        abort(400)
    accetta = azione == "approve"
    return handle_service_action(
        action=lambda: gestione.rispondi(
            request_id, _chi(), accetta, request.form.get("admin_notes")
        ),
        redirect_url=url_for("admin.venue.venue_detail", venue_id=richiesta.venue_id),
        success_message=(
            _("Ora la gestisce %(nome)s.", nome=richiesta.user.username)
            if accetta
            else _("Richiesta rifiutata.")
        ),
        error_prefix=None,
    )


@venue_bp.route("/venues/<int:venue_id>/revoke-manager", methods=["POST"])
@venue_manager_required
def revoke_venue_manager(venue_id):
    """Il gestore lascia la sala, o l'amministratore gliela toglie."""
    return handle_service_action(
        action=lambda: gestione.togli_gestore(venue_id, _chi()),
        redirect_url=url_for("admin.venue.venue_detail", venue_id=venue_id),
        success_message=_("La sala non ha più un gestore."),
        error_prefix=None,
    )
