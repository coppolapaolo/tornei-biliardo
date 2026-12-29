"""Gli avvisi sul telefono: dispositivi, scelte, apertura (ADR-114)."""

from flask import (
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_babel import gettext as _
from flask_login import current_user, login_required

from models.exceptions import ValidationError
from models.individual_match.avvisi import tratti_da_scegliere, trova_tratto
from models.notification.push_kinds import GRUPPI
from models.notification.push_models import CriterioEsclusione
from models.notification.push_sending import Avviso, push_attivo, spedisci_prova
from models.notification.push_service import PushService
from models.notification.services import NotificationService
from utils.rate_limiter import limiter

from . import player_bp

#: Quale dispositivo è questo browser: lo sa la sessione, così all'uscita si
#: smette di avvisare chi se ne va.
CHIAVE_DISPOSITIVO = "push_dispositivo_id"


def dimentica_questo_dispositivo(user_id: int) -> None:
    """Questo browser non riceve più gli avvisi di ``user_id``."""
    dispositivo_id = session.pop(CHIAVE_DISPOSITIVO, None)
    if dispositivo_id is not None:
        PushService.dimentica(user_id, dispositivo_id)


@player_bp.route("/notifications/avvisi")
@login_required
def avvisi():
    """Quali avvisi ricevere sul telefono, e l'interruttore di questo."""
    if not push_attivo():
        return redirect(url_for("player.notifications"))
    return render_template(
        "player/avvisi.html",
        gruppi=GRUPPI,
        tratti=tratti_da_scegliere(current_user.id),
        esclusioni=PushService.esclusioni(current_user.id),
    )


@player_bp.route("/notifications/avvisi/scelta", methods=["POST"])
@login_required
def scegli_avviso():
    """Toglie o rimette un gruppo di avvisi o un tratto delle sfide."""
    dati = request.get_json(silent=True)
    dati = dati if isinstance(dati, dict) else {}
    valore, voluto = str(dati.get("valore") or ""), dati.get("voluto")
    try:
        criterio = CriterioEsclusione(dati.get("criterio"))
    except ValueError:
        criterio = None
    if (
        criterio is None
        or not isinstance(voluto, bool)
        or not _si_puo_scegliere(criterio, valore)
    ):
        return jsonify({"success": False, "error": _("Scelta non valida.")}), 400
    PushService.scegli(current_user.id, criterio, valore, voluto)
    return jsonify({"success": True})


def _si_puo_scegliere(criterio: CriterioEsclusione, valore: str) -> bool:
    if criterio is CriterioEsclusione.GRUPPO:
        return any(gruppo.chiave == valore for gruppo in GRUPPI)
    return trova_tratto(criterio, valore) is not None


@player_bp.route("/notifications/dispositivo", methods=["POST"])
@login_required
@limiter.limit("20/minute")
def registra_dispositivo():
    """Il browser ha avuto il permesso: da ora riceve gli avvisi."""
    dati = request.get_json(silent=True)
    dati = dati if isinstance(dati, dict) else {}
    chiavi = dati.get("keys")
    chiavi = chiavi if isinstance(chiavi, dict) else {}
    try:
        dispositivo = PushService.registra(
            current_user.id,
            endpoint=str(dati.get("endpoint") or ""),
            p256dh=str(chiavi.get("p256dh") or ""),
            auth=str(chiavi.get("auth") or ""),
        )
    except ValidationError as errore:
        return jsonify({"success": False, "error": str(errore)}), 400
    session[CHIAVE_DISPOSITIVO] = dispositivo.id
    return jsonify({"success": True})


@player_bp.route("/notifications/dispositivo/dimentica", methods=["POST"])
@login_required
def dimentica_dispositivo():
    """Spegne gli avvisi su questo browser."""
    dimentica_questo_dispositivo(current_user.id)
    return jsonify({"success": True})


@player_bp.route("/notifications/avvisi/prova", methods=["POST"])
@login_required
@limiter.limit("5/minute")
def prova_avviso():
    """Manda un avviso di prova ai dispositivi di chi lo chiede."""
    arrivati = spedisci_prova(
        current_user.id,
        Avviso(
            titolo=_("Gli avvisi funzionano"),
            testo=_("Quando qualcuno ti sfida lo saprai così."),
            url=url_for("player.avvisi"),
            segno="prova",
        ),
    )
    if not arrivati:
        errore = _("L'avviso non è partito. Spegni e riaccendi gli avvisi qui.")
        return jsonify({"success": False, "error": errore}), 502
    return jsonify({"success": True, "message": _("Avviso spedito.")})


@player_bp.route("/notifications/<int:notification_id>/apri")
@login_required
def apri_notifica(notification_id: int):
    """Toccato l'avviso: la notifica è letta, e si va dove porta.

    È un GET che scrive, perché un avviso sa solo aprire un indirizzo.
    Ripeterlo non cambia niente. La notifica di un altro — sul telefono è
    entrato qualcun altro — porta all'elenco delle proprie.
    """
    notifica = NotificationService.mark_notification_read(
        notification_id, current_user.id
    )
    if notifica is None or not notifica.action_url:
        return redirect(url_for("player.notifications"))
    if notifica.get_related_entities().get("tratti"):
        # La pagina della proposta chiede se si vogliono altri avvisi così.
        return redirect(f"{notifica.action_url}?da=avviso")
    return redirect(notifica.action_url)
