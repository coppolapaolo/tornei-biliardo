# routes/admin/competition/categorie.py
"""Elenco categorie della competizione e categoria degli iscritti (ADR-049).

Le regole — finestra di modifica, permessi, doppioni — stanno tutte in
``CategoriaService``: qui c'è solo la traduzione fra richiesta e servizio.

Due forme diverse, per due gesti diversi:

- **assegnare** è JSON, perché il combo salva sul posto mentre si scende
  l'elenco degli iscritti. Con una gara da 32 persone il salvataggio a form
  significherebbe 32 ricariche che riportano ogni volta in cima alla pagina;
- **gestire l'elenco** (rinomina, disattiva, elimina) resta form + redirect:
  sono gesti rari e di riparazione, e il messaggio di errore conta più della
  fluidità.

Il combo manda un **nome**, non un id: è ciò che rende «definire l'elenco» e
«assegnare» un gesto solo. Chi organizza scrive «B» sul primo iscritto e la
categoria nasce lì; sul secondo la trova già in tendina.
"""

from flask import jsonify, request, url_for
from flask_babel import _, ngettext
from flask_login import current_user, login_required

from models import db, Gara, Inscription
from models.categoria.listino import ListinoService, quota_dal_testo
from models.categoria.service import CategoriaService
from models.exceptions import DomainError, http_status_for_exception
from utils import gara_manager_required
from utils.safe_redirect import safe_next_url
from utils.route_helpers import get_or_ajax_404, handle_service_action

from . import competition_bp


def _back_to_gara(gara_id: int) -> str:
    """Dove tornare: la pagina da cui si e' partiti, altrimenti la gara.

    I fogli di squadre e categorie stanno sia nella pagina della gara sia in
    «Impostazioni gara»: chi invia un form da li' manda `next` (con l'ancora
    che riapre il foglio). Solo percorsi interni (`safe_next_url`).
    """
    return safe_next_url(request.form.get("next")) or url_for(
        "admin.competition.gara_detail", gara_id=gara_id
    )


def avviso_senza_categoria(gara) -> str:
    """L'avviso da mostrare prima di avviare il primo turno, o "" se non serve.

    Vive qui e non nel template perché lo usano in due: la pagina, che lo
    stampa al caricamento, e l'endpoint di assegnazione, che lo **ricompone a
    ogni salvataggio**. Il campo salva senza ricaricare, quindi un conteggio
    calcolato una volta sola resterebbe fermo a com'era all'apertura: si
    assegnavano le categorie, si andava ad avviare il turno e l'app diceva
    ancora che mancavano — finché non si ricaricava la pagina.

    Il plurale si risolve qui, dove il numero è noto: comporlo in JavaScript
    darebbe «1 iscritti non hanno».
    """
    from models.competition.models import Inscription
    from models.categoria.service import CategoriaService

    if not gara.effective_has_handicap:
        return ""

    if gara.handicap_in_triangoli:
        # Qui non è un avviso ma un blocco: lo dice prima ciò che
        # `handicap_triangoli.verifica_avvio` direbbe dopo.
        mancanze = CategoriaService.mancanze_per_il_vantaggio(gara)
        if not mancanze:
            return ""
        return _(
            "Il turno non partirà: l'handicap in triangoli si calcola dalle "
            "categorie. %(mancanze)s",
            mancanze=" ".join(mancanze),
        )

    senza = CategoriaService.count_senza_categoria(gara.id)
    if not senza:
        return ""

    totale = Inscription.query.filter(
        Inscription.gara_id == gara.id,
        Inscription.is_withdrawn.is_(False),
        Inscription.is_waitlist.is_(False),
    ).count()

    return ngettext(
        "%(num)s iscritto su %(tot)s non ha una categoria: le sue partite non "
        "conteranno per l'Elo. Una categoria data a gara avviata vale per le "
        "partite dei turni successivi.",
        "%(num)s iscritti su %(tot)s non hanno una categoria: le loro partite "
        "non conteranno per l'Elo. Una categoria data a gara avviata vale per "
        "le partite dei turni successivi.",
        senza,
        # `num` lo lega flask_babel dal conteggio: passarlo di nuovo qui
        # solleva «got multiple values for argument 'num'».
        tot=totale,
    )


# ── Assegnazione: JSON, salvataggio sul posto ────────────────────────────


@competition_bp.route(
    "/<int:gara_id>/inscription/<int:inscription_id>/categoria", methods=["POST"]
)
@login_required
@gara_manager_required
def set_inscription_categoria(gara_id: int, inscription_id: int):
    """Assegna la categoria di un iscritto dal nome, creandola se manca.

    Body JSON: ``{"name": "B"}``. Nome vuoto = togli la categoria.

    Risponde 409 quando il primo turno è già partito: da lì in poi le
    categorie hanno già deciso quali partite contano per l'Elo, e cambiarle
    darebbe un rating che non corrisponde più a ciò che si vede.
    """
    gara = get_or_ajax_404(Gara, gara_id, "Gara")
    inscription = get_or_ajax_404(Inscription, inscription_id, "Iscrizione")

    payload = request.get_json(silent=True) or {}
    name = payload.get("name", "")

    try:
        categoria = CategoriaService.set_inscription_categoria_by_name(
            gara, inscription, name, actor=current_user
        )
    except DomainError as exc:
        return (
            jsonify({"success": False, "error": str(exc)}),
            http_status_for_exception(exc),
        )

    return jsonify(
        {
            "success": True,
            "categoria": (
                {"id": categoria.id, "name": categoria.name} if categoria else None
            ),
            # L'elenco aggiornato: il combo appena usato può aver creato una
            # voce nuova, e le altre righe devono trovarla in tendina senza
            # che la pagina venga ricaricata.
            "elenco": [c.name for c in CategoriaService.list_for_gara(gara)],
            "senza_categoria": CategoriaService.count_senza_categoria(gara.id),
            # Ricomposto qui a ogni salvataggio: la pagina non si ricarica, e
            # l'avviso di avvio turno deve dire il vero adesso, non com'era
            # all'apertura.
            "avviso_senza_categoria": avviso_senza_categoria(gara),
        }
    )


# ── Gestione dell'elenco: form + redirect ────────────────────────────────


@competition_bp.route(
    "/<int:gara_id>/categorie/<int:categoria_id>/rename", methods=["POST"]
)
@login_required
@gara_manager_required
def rename_categoria(gara_id: int, categoria_id: int):
    """Rinomina una voce e ne cambia quota e livello, se il foglio li porta.

    La quota è del listino (ADR-079), il livello dell'handicap in triangoli
    (ADR-095). Si leggono prima di toccare il nome: un valore sbagliato deve
    lasciare la voce com'era, non rinominata a metà.
    """
    gara = db.get_or_404(Gara, gara_id)
    porta_quota = "entry_fee" in request.form
    porta_livello = "livello" in request.form

    def aggiorna():
        quota = quota_dal_testo(request.form.get("entry_fee"))
        livello = CategoriaService.livello_dal_testo(request.form.get("livello"))
        CategoriaService.rename(
            gara, categoria_id, request.form.get("name", ""), current_user
        )
        if porta_quota:
            ListinoService.imposta_quota(categoria_id, quota, current_user)
        if porta_livello:
            CategoriaService.imposta_livello(gara, categoria_id, livello, current_user)

    return handle_service_action(
        action=aggiorna,
        redirect_url=_back_to_gara(gara_id),
        success_message=(
            _("Categoria aggiornata")
            if porta_quota or porta_livello
            else _("Categoria rinominata")
        ),
        error_prefix=None,
    )


@competition_bp.route(
    "/<int:gara_id>/categorie/<int:categoria_id>/toggle", methods=["POST"]
)
@login_required
@gara_manager_required
def toggle_categoria(gara_id: int, categoria_id: int):
    """Toglie (o rimette) una categoria dalle scelte, senza toccare lo storico."""
    gara = db.get_or_404(Gara, gara_id)
    attiva = request.form.get("active") == "1"

    return handle_service_action(
        action=lambda: CategoriaService.set_active(
            gara, categoria_id, attiva, current_user
        ),
        redirect_url=_back_to_gara(gara_id),
        success_message=(
            _("Categoria riattivata") if attiva else _("Categoria disattivata")
        ),
        error_prefix=None,
    )


@competition_bp.route(
    "/<int:gara_id>/categorie/<int:categoria_id>/delete", methods=["POST"]
)
@login_required
@gara_manager_required
def delete_categoria(gara_id: int, categoria_id: int):
    """Cancella una voce inutilizzata: è il rimedio al refuso appena creato."""
    gara = db.get_or_404(Gara, gara_id)

    return handle_service_action(
        action=lambda: CategoriaService.elimina(gara, categoria_id, current_user),
        redirect_url=_back_to_gara(gara_id),
        success_message=_("Categoria eliminata"),
        error_prefix=None,
    )
