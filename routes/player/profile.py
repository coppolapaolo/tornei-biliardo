# routes/player/profile.py
"""User profile display and editing routes.

Privacy, account deletion, and export routes have been split into:
- privacy.py: Privacy settings and hide/show routes
- account.py: Account deletion
- exports.py: CSV and GDPR data export
"""

from typing import Optional

from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash,
)
from flask_login import login_required, current_user, login_user
from flask_babel import gettext as _

from models import db, Gara, Inscription
from models.certificazione import VISTA_PREDEFINITA, Vista
from models.percorsi.comunita import per_la_community
from models.player.history_service import PlayerHistoryService
from models.player.visibility_service import PlayerVisibilityService
from models.statistiche.domanda import Domanda, Periodo
from models.statistiche.pagina import pagina_panoramica
from models.statistiche.pubblica import Visibile, pagina_pubblica
from models.status_enum import GaraStatus
from models.user.amicizia_service import AmiciziaService, Rapporto
from models.user.models import User
from models.user.permission_service import UserPermissionService
from models.user.privacy_service import PrivacyService
from models.user.services import UserService
from utils import player_only
from utils.route_helpers import handle_service_action

from . import player_bp

#: Le gare che stanno nello storico e non più fra le iscrizioni aperte.
GARA_FINITA = (GaraStatus.COMPLETED.value, GaraStatus.CANCELLED.value)

# ============ PROFILO UTENTE E GESTIONE ACCOUNT ============


def _conto_organizzatore(user_id: int):
    """Gare dirette, non disputate e voto di chi organizza (ADR-091).

    Non dipende dalle impostazioni di privacy: è la reputazione di chi
    organizza gare aperte a tutti, e ai giocatori serve proprio per decidere
    se iscriversi. La sezione compare solo a chi ha organizzato qualcosa.
    """
    from models.giudizio.service import conto_di_chi_organizza

    return conto_di_chi_organizza(user_id)


def _esami_certificati(user_id: int) -> list:
    """Gli esami sostenuti davanti a un esaminatore, dal più recente (US-P9)."""
    from models.challenge.training_service import TrainingHistoryService

    storia = TrainingHistoryService.get_exam_history(user_id)
    return [esame for esame in storia if esame["is_certified"]]


@player_bp.route("/profile")
@login_required
@player_only
def profile():
    """Il proprio profilo: chi sei, le impostazioni, e la porta alle statistiche."""
    in_corso = (
        Inscription.query.filter_by(user_id=current_user.id)
        .join(Gara)
        .filter(Gara.status.notin_(GARA_FINITA))
        .order_by(Gara.date.desc())
        .all()
    )
    domanda = Domanda.di(current_user.id, Periodo.DODICI_MESI, VISTA_PREDEFINITA)
    return render_template(
        "player/profile.html",
        user=current_user,
        riassunto=pagina_panoramica(domanda),
        inscriptions=in_corso,
        esami=_esami_certificati(current_user.id),
        richieste_di_amicizia=AmiciziaService.richieste_da_valutare(current_user.id),
        conto_organizzatore=_conto_organizzatore(current_user.id),
        community=per_la_community(current_user.id),
    )


@player_bp.route("/ruoli")
@login_required
@player_only
def roles():
    """«I tuoi ruoli»: cosa sei, cosa puoi chiedere, cosa stai aspettando.

    Una pagina sua e non un riquadro del profilo: il profilo racconta come si
    gioca, questa dice che cosa si è. È anche il posto dove si diventa
    istruttore, con lo stesso percorso di «Diventa esaminatore» (ADR-069).
    """
    from models.user.role_enum import GrantableRole
    from models.user.role_grant_service import GRANT_POLICY, RoleGrantService
    from models.user.roles_view import build_roles_view

    user = db.session.get(User, current_user.id)
    if user is None:
        flash(_("Utente non trovato"), "danger")
        return redirect(url_for("dashboard.dashboard"))

    # La scuola si mostra a chi insegna o sta chiedendo di farlo: a chiunque
    # altro sarebbe un campo senza risposta a una domanda che non si è fatto.
    istruttore = GrantableRole.INSTRUCTOR
    mostra_scuola = bool(
        user.organization
        or RoleGrantService.has_role(user.id, istruttore)
        or RoleGrantService.get_pending_request(user.id, istruttore)
    )

    return render_template(
        "player/roles.html",
        user=user,
        righe=build_roles_view(user),
        mostra_scuola=mostra_scuola,
        # Chi può concedere un ruolo ha una coda di richieste da valutare, ed è
        # qui che la trova: prima stava solo nel catalogo esercizi, dichiarata
        # per il solo esaminatore (ADR-041, em. del 20/09).
        puo_valutare=any(
            RoleGrantService.can_grant(user, ruolo) for ruolo in GRANT_POLICY
        ),
    )


@player_bp.route("/ruoli/scuola", methods=["POST"])
@login_required
@player_only
def save_organization():
    """Salva (o cancella) la scuola o l'associazione di chi insegna."""
    scuola = (request.form.get("organization") or "").strip()[:120]

    return handle_service_action(
        action=lambda: UserService.update_user(
            current_user.id, organization=scuola or None
        ),
        redirect_url=url_for("player.roles"),
        success_message=_("Salvato."),
        error_prefix=None,
    )


def _amicizia_con(persona: User) -> Optional[Rapporto]:
    """A che punto è l'amicizia con ``persona``, o ``None`` se non è cosa.

    L'anonimo e l'amministratore non hanno amici, e a chi non ha un account
    non si può chiedere.
    """
    if not current_user.is_authenticated or current_user.is_admin:
        return None
    if not AmiciziaService.invitabili([persona.id]):
        return None
    return AmiciziaService.rapporto(current_user.id, persona.id)


@player_bp.route("/profile/<int:user_id>")
def view_profile(user_id):
    """Il profilo di un altro: le sue statistiche, per quanto le mostra."""
    user = db.get_or_404(User, user_id)
    viewer_id = current_user.id if current_user.is_authenticated else None
    if viewer_id == user_id and not current_user.is_admin:
        return redirect(url_for("player.profile"))

    is_admin = current_user.is_authenticated and current_user.is_admin
    sguardo = PrivacyService.sguardo(current_user, user_id)
    visibile = Visibile(
        # La curva racconta anche i risultati: vuole tutti e due i permessi.
        elo=sguardo.vede("statistics") and sguardo.vede("elo"),
        numeri=sguardo.vede("statistics"),
        partite=sguardo.vede("recent_matches"),
        piazzamenti=sguardo.vede("classifications"),
        allenamento=sguardo.vede("challenge_stats"),
    )
    domanda = Domanda.di(
        user_id,
        periodo=Periodo.da_valore(request.args.get("periodo")),
        vista=Vista.da_valore(request.args.get("vista")),
    )
    pagina = pagina_pubblica(
        domanda,
        visibile,
        scelte=lambda voci: PlayerHistoryService.filter_visible_entries(
            user_id=user_id, viewer_id=viewer_id, entries=voci, is_admin=is_admin
        ),
        gare_nascoste=(
            set() if is_admin else PlayerVisibilityService.gare_nascoste(user_id)
        ),
    )
    return render_template(
        "player/profile_pubblico.html",
        user=user,
        sguardo=sguardo,
        visibile=visibile,
        pagina=pagina,
        domanda=domanda,
        periodi=list(Periodo),
        viste=list(Vista),
        amicizia=_amicizia_con(user),
        esami=_esami_certificati(user_id) if visibile.allenamento else [],
        conto_organizzatore=_conto_organizzatore(user_id),
        community=per_la_community(user_id),
    )


#: I campi che la schermata del profilo sa modificare.
#:
#: `squadra` è testo libero e la scrive solo il giocatore (US-1): non produce
#: alcun effetto da sé, serve a precompilare l'iscrizione alle gare che hanno
#: attivato le squadre.
CAMPI_PROFILO = (
    "username",
    "email",
    "phone",
    "home_city",
    "squadra",
    "first_name",
    "last_name",
)


@player_bp.route("/profile/edit", methods=["GET", "POST"])
@login_required
@player_only
def edit_profile():
    """Modifica username, email e telefono dell'utente corrente."""
    if request.method == "POST":
        # Si passano al service **solo i campi che il form ha davvero
        # mandato**. Prima si leggevano tutti con `request.form.get(...) or ""`
        # e si passavano sempre: una richiesta parziale — un form ridotto, una
        # chiamata che tocca il solo telefono, un campo rimosso dal template —
        # arrivava quindi con username ed email a stringa vuota, che il
        # service normalizza a `None`. Risultato: l'utente restava senza nome
        # e senza indirizzo, cioè senza modo di autenticarsi né di recuperare
        # la password. Un campo assente non è un campo svuotato, e le due cose
        # non vanno confuse.
        #
        # Un campo *presente e vuoto* resta invece una cancellazione voluta,
        # per quelli in cui ha senso: telefono, città e squadra sono
        # facoltativi e si tolgono così. Su username ed email il service
        # rifiuta il vuoto, perché lì non è mai un gesto sensato.
        aggiornamenti = {
            campo: request.form[campo].strip()
            for campo in CAMPI_PROFILO
            if campo in request.form
        }
        # La città arriva dal campo con la ricerca (ADR-088): scelta
        # dall'elenco porta anche l'id; un nome scritto a mano prima resta
        # com'è, e vuota la città si toglie.
        if "home_city" in request.form:
            from models.location.zona import ZonaService

            (
                aggiornamenti["home_city"],
                aggiornamenti["home_city_id"],
            ) = ZonaService.citta_dal_modulo(
                request.form["home_city"], request.form.get("home_city_id")
            )

        try:
            user = UserService.update_user(current_user.id, **aggiornamenti)
            # If the email changed, update_user revoked is_verified and queued
            # a verification token. Send the email AFTER the transaction commits
            # (i.e. now, post-@transactional return) to avoid I/O under DB lock.
            if hasattr(user, "_pending_verification_email"):
                from models.user.profile_service import UserProfileService

                UserProfileService.send_pending_verification_email(user)
                flash(
                    _(
                        "Informazioni aggiornate. Abbiamo inviato una "
                        "nuova email di verifica al nuovo indirizzo."
                    ),
                    "success",
                )
            else:
                flash(_("Informazioni aggiornate correttamente."), "success")
            return redirect(url_for("player.profile"))
        except ValueError as e:
            flash(str(e), "error")
        except Exception:
            flash(_("Si è verificato un errore durante l'aggiornamento."), "error")

    # GET o POST fallito → ripresenta il form
    from models.location.zona import ZonaService

    # Un nome scritto a mano che indica un comune solo si mostra già
    # collegato all'elenco: salvando, diventa la città dell'elenco.
    citta_nome, citta_id = ZonaService.citta_dal_modulo(
        current_user.home_city, current_user.home_city_id
    )
    return render_template(
        "player/profile_edit.html",
        user=current_user,
        citta_nome=citta_nome or "",
        citta_id=citta_id,
        citta_vive=ZonaService.citta_dove_si_gioca(),
    )


@player_bp.route("/profile/verify-email", methods=["POST"])
@login_required
@player_only
def request_verification_email():
    """Richiede l'invio di una nuova email di verifica."""
    if current_user.is_verified:
        flash(_("La tua email è già verificata."), "info")
        return redirect(url_for("player.edit_profile"))

    from models.user.profile_service import UserProfileService

    try:
        # Use existing service method to generate token and send email
        if UserProfileService.request_verification_email(current_user):
            flash(
                _("Email di verifica inviata. Controlla la tua casella di posta."),
                "success",
            )
        else:
            flash(_("Impossibile inviare l'email. Riprova più tardi."), "error")
    except Exception as e:
        flash(_("Errore durante l'invio: %(detail)s", detail=str(e)), "error")

    return redirect(url_for("player.edit_profile"))


@player_bp.route("/profile/change_password", methods=["POST"])
@login_required
@player_only
def change_password():
    """Cambia la password dell'utente corrente."""
    current = request.form.get("current_password") or ""
    new = request.form.get("new_password") or ""
    confirm = request.form.get("confirm_password") or ""

    if new != confirm:
        flash(_("La nuova password e la conferma non coincidono."), "error")
        return redirect(url_for("player.profile"))

    ok = UserService.change_password(current_user.id, current, new)
    if ok:
        # La sessione e' legata alla credenziale (`User.get_id()`): cambiata la
        # password, il cookie in corso non vale piu' e al prossimo click si
        # finirebbe alla pagina di login. Si rinnova subito, cosi' chi cambia
        # la **propria** password resta dentro — mentre le altre sessioni
        # aperte altrove, che e' il punto, cadono.
        utente = db.session.get(User, current_user.id)
        if utente is not None:
            login_user(utente)
        flash(_("Password aggiornata correttamente."), "success")
    else:
        flash(_("Password attuale errata o nuova password non valida."), "error")

    return redirect(url_for("player.profile"))


@player_bp.route("/request_director", methods=["POST"])
@login_required
@player_only
def request_director():
    """Richiede la promozione a direttore di gara"""
    return handle_service_action(
        action=lambda: UserPermissionService.request_director_promotion(
            user_id=current_user.id
        ),
        redirect_url=url_for("player.profile"),
        success_message="Richiesta inviata. Sarai contattato dall'amministratore.",
    )
