# routes/admin/campionato.py
"""Campionato management blueprint for admin interface.

Implements:
- Multi-step wizard for campionato creation (ADR-0001)
- Step 1: Base configuration (name, type, playoffs, challenge mode)
- Step 2: Default values for gare (venue, cost, rounds, odd policy)
"""

from flask import (
    Blueprint,
    abort,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
)
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError
from flask_babel import _, ngettext

from models import (
    db,
    Campionato,
)
from models.location.models import BilliardHall
from models.matchmaking.configuration import (
    ETICHETTE_STRATEGIA,
    MatchmakingStrategy,
    OddNumberPolicy,
    get_available_strategies,
)
from models.competition.constants import DEFAULT_DISTANCE
from models.categoria.listino import ListinoService, leggi_dal_modulo
from models.transaction.manager import transactional
from models.status_enum import Discipline, GaraStatus
from utils.indirizzo_pubblico import indirizzo_del_sito
from utils.jinja import opzioni_dispari
from utils import (
    campionato_manager_required,
    admin_required,
    director_or_admin_required,
)
from models.campionato.services import TournamentService
from models.competition.prova_della_x import ProvaDellaXService
from .campionato_form_parser import CampionatoFormParser

# Initialize the TournamentService
campionato_service = TournamentService()

# Campionato management blueprint
campionato_bp = Blueprint("campionato", __name__)

# Session key for wizard data
WIZARD_SESSION_KEY = "campionato_wizard_data"

# Formati selezionabili per un campionato: valore e nome tradotto, nell'ordine
# dei menu. Vengono da `ETICHETTE_STRATEGIA`, la stessa fonte dei menu della
# gara: prima l'elenco era scritto qui, e chiamava «Random» il formato che il
# resto dell'interfaccia chiama «Casuale». Il girone all'italiana è a girone
# unico se il campionato somma i totali, anche a più gironi se è a
# piazzamenti (ADR-080).
CAMPIONATO_TYPES = [
    (strategia.value, nome) for strategia, nome in ETICHETTE_STRATEGIA.items()
]
CAMPIONATO_TYPE_VALUES = {value for value, _label in CAMPIONATO_TYPES}


# =============================================================================
# WIZARD CREAZIONE CAMPIONATO (ADR-0001)
# =============================================================================


def _campionato_negato():
    """La risposta a chi non può ancora creare un campionato, o None.

    La regola sta in `models.organizzatore.prima_gara.puo_creare_un_campionato`
    (ADR-089): l'amministratore e i direttori nominati da un amministratore
    passano come prima, chi il ruolo l'ha preso da sé dopo tre gare
    organizzate.
    """
    from models.organizzatore.prima_gara import puo_creare_un_campionato

    if puo_creare_un_campionato(current_user):
        return None
    flash(
        _(
            "Per creare un campionato servono tre gare organizzate: "
            "intanto puoi organizzare gare singole."
        ),
        "info",
    )
    return redirect(url_for("dashboard.dashboard"))


@campionato_bp.route("/wizard", methods=["GET"])
@login_required
@director_or_admin_required
def wizard_start():
    """Step 1: Mostra il form di configurazione base del campionato.

    Parametri Step 1:
    - name: Nome del campionato
    - planned_gare_count: Numero pianificato di gare (default: 10)
    - campionato_type: Tipo (amalfi/random)
    - challenge_mode: Abilita gli esercizi nelle gare del campionato
    - playoff_elite_enabled: Abilita playoff Elite
    - playoff_elite_participants: Numero partecipanti Elite (default: 6)
    - playoff_academy_enabled: Abilita playoff Academy
    - playoff_academy_participants: Numero partecipanti Academy (default: 6)
    """
    negato = _campionato_negato()
    if negato is not None:
        return negato

    # Clear any previous wizard data
    session.pop(WIZARD_SESSION_KEY, None)

    from models.prova.service import LIMITE_PROVE_ATTIVE, ProvaService

    return render_template(
        "admin/campionato_wizard_step1.html",
        matchmaking_strategies=CAMPIONATO_TYPES,
        prove_attive=len(ProvaService.prove_attive(current_user.id)),
        limite_prove=LIMITE_PROVE_ATTIVE,
    )


@campionato_bp.route("/wizard/step2", methods=["POST"])
@login_required
@director_or_admin_required
def wizard_step2():
    """Step 2: Salva dati Step 1 e mostra form default gare.

    Parametri Step 2:
    - default_venue_id: Sede predefinita (opzionale)
    - default_entry_fee: Quota iscrizione predefinita (opzionale)
    - default_rounds_count: Numero turni predefinito (default: 3)
    - default_odd_policy: Politica numero dispari (bye/trio)
    - default_anti_rematch: Abilita anti-rematch (default: True)
    """
    negato = _campionato_negato()
    if negato is not None:
        return negato

    # Validate Step 1 data
    name = request.form.get("name", "").strip()
    if not name:
        flash(_("Il nome del campionato è obbligatorio"), "error")
        return redirect(url_for("admin.campionato.wizard_start"))

    planned_gare_count = request.form.get("planned_gare_count", "10")
    try:
        planned_gare_count = int(planned_gare_count)
        if planned_gare_count < 1:
            raise ValueError()
    except ValueError:
        flash(_("Il numero di gare deve essere un numero positivo"), "error")
        return redirect(url_for("admin.campionato.wizard_start"))

    campionato_type = request.form.get(
        "campionato_type", MatchmakingStrategy.AMALFI.value
    )
    if campionato_type not in CAMPIONATO_TYPE_VALUES:
        campionato_type = MatchmakingStrategy.AMALFI.value

    # Sommando i totali o a piazzamenti, e il sistema delle serate (ADR-080).
    # Chi propone il tabellone è a piazzamenti: imporlo qui evita che la
    # scelta del sistema e quella del formato possano divergere (il wizard le
    # presenta in due campi distinti). Un valore ignoto ricade su WINS.
    sistemi = CampionatoFormParser.parse_sistemi(request.form, campionato_type)
    classification_system = sistemi["default_classification_system"]

    challenge_mode = "challenge_mode" in request.form

    # Playoff configuration
    playoff_elite_enabled = "playoff_elite_enabled" in request.form
    playoff_elite_participants = 6
    if playoff_elite_enabled:
        try:
            playoff_elite_participants = int(
                request.form.get("playoff_elite_participants", "6")
            )
        except ValueError:
            playoff_elite_participants = 6

    playoff_academy_enabled = "playoff_academy_enabled" in request.form
    playoff_academy_participants = 6
    if playoff_academy_enabled:
        try:
            playoff_academy_participants = int(
                request.form.get("playoff_academy_participants", "6")
            )
        except ValueError:
            playoff_academy_participants = 6

    # Il preset scelto al passo 1 (ADR-082): i suoi playoff portano criteri,
    # peso e regole della finale che il passo 1 non mostra.
    preset_da_applicare = _preset_scelto_al_passo_1()

    # Store Step 1 data in session
    session[WIZARD_SESSION_KEY] = {
        "name": name,
        "planned_gare_count": planned_gare_count,
        "campionato_type": campionato_type,
        "default_classification_system": classification_system,
        "default_gara_classification_system": sistemi[
            "default_gara_classification_system"
        ],
        "challenge_mode": challenge_mode,
        "playoff_elite_enabled": playoff_elite_enabled,
        "playoff_elite_participants": playoff_elite_participants,
        "playoff_academy_enabled": playoff_academy_enabled,
        "playoff_academy_participants": playoff_academy_participants,
        "playoff_dal_preset": _playoff_del_preset(preset_da_applicare),
        # Competizione di prova (ADR-058): la spunta viaggia con il resto del
        # passo 1 e si applica alla creazione.
        "is_prova": CampionatoFormParser.parse_prova(request.form),
    }

    # Get venues for dropdown
    venues = (
        BilliardHall.query.filter_by(is_active=True).order_by(BilliardHall.name).all()
    )

    # Le formule dei dispari compatibili col sistema delle serate, coi nomi
    # che la gara mostrera' poi (unica fonte: utils.jinja). A piazzamenti è
    # quello delle serate, non POSITION (ADR-080).
    sistema_gare = CampionatoFormParser.sistema_delle_serate(sistemi)
    # Col girone all'italiana resta il solo riposo (SPECIFICHE.md, nota del
    # 2026-10-11).
    odd_policies = opzioni_dispari(
        sistema_gare,
        strategy=session[WIZARD_SESSION_KEY].get("campionato_type"),
    )

    return render_template(
        "admin/campionato_wizard_step2.html",
        wizard_data=session[WIZARD_SESSION_KEY],
        venues=venues,
        odd_policies=odd_policies,
        classification_system=classification_system,
        sistema_gare=sistema_gare,
        preset_da_applicare=preset_da_applicare,
    )


def _playoff_del_preset(preset_id):
    """Le configurazioni dei playoff del preset scelto al passo 1, o nessuna.

    Lette con la whitelist di oggi (`payload.leggi`): in sessione finisce solo
    la configurazione, e la creazione la ricontrolla comunque. Un preset che
    dei playoff non sa niente (versione 1) non porta niente: valgono gli
    interruttori del passo 1 così come il direttore li ha lasciati.
    """
    if not preset_id:
        return []
    from models.preset import payload as formato
    from models.preset.service import ConfigPresetService

    preset = ConfigPresetService.get_mio(preset_id, current_user)
    return formato.leggi(preset.kind, preset.dati, preset.schema_version).playoff or []


def _preset_scelto_al_passo_1():
    """Il preset scelto al passo 1, da applicare anche al passo 2 (ADR-082).

    Al passo 1 il preset scrive tipo e sistemi; i valori proposti alle gare
    stanno al passo 2, e la pagina li scrive appena si apre. Un preset che
    non è dell'utente, o non è di campionato, si ignora.
    """
    from models.exceptions import DomainError
    from models.preset.models import TipoPreset
    from models.preset.service import ConfigPresetService

    preset_id = request.form.get("preset_id", type=int)
    if not preset_id:
        return None
    try:
        preset = ConfigPresetService.get_mio(preset_id, current_user)
    except DomainError:
        return None
    return preset.id if preset.kind == TipoPreset.CAMPIONATO.value else None


@campionato_bp.route("/wizard/create", methods=["POST"])
@login_required
@director_or_admin_required
def wizard_create():
    """Crea il campionato con tutti i dati del wizard.

    Combina i dati di Step 1 (dalla sessione) con Step 2 (dal form).
    """
    negato = _campionato_negato()
    if negato is not None:
        return negato

    # Retrieve Step 1 data from session
    wizard_data = session.get(WIZARD_SESSION_KEY)
    if not wizard_data:
        flash(_("Sessione wizard scaduta. Ricomincia la creazione."), "error")
        return redirect(url_for("admin.campionato.wizard_start"))

    # Step 2 default-gare settings (single source shared with edit_campionato)
    try:
        # Il tipo è del passo 1: nel modulo del passo 2 non c'è, e senza
        # passarlo il tabellone salverebbe la casella nascosta (#236).
        settings = CampionatoFormParser.parse_default_settings(
            request.form, wizard_data.get("campionato_type")
        )
        settings.update(CampionatoFormParser.parse_gironi(request.form))
    except ValueError as errore:
        # Il campo ha già min e max nel browser: qui arriva solo un invio
        # costruito a mano, e il passo 2 si raggiunge solo dal passo 1.
        flash(str(errore), "error")
        return redirect(url_for("admin.campionato.wizard_start"))

    # Classification system comes from Step 1 (session)
    classification_system = wizard_data.get("default_classification_system", "WINS")
    sistema_gare = CampionatoFormParser.sistema_delle_serate(
        {
            "default_classification_system": classification_system,
            "default_gara_classification_system": wizard_data.get(
                "default_gara_classification_system"
            ),
        }
    )
    # Le catene degli spareggi del passo 2 (ADR-078), ammesse al sistema
    # delle gare (a piazzamenti, quello delle serate: ADR-080).
    # La catena della classifica generale segue il sistema del campionato:
    # a piazzamenti ha criteri suoi (ADR-080).
    settings.update(
        CampionatoFormParser.parse_catene(
            request.form, sistema_gare, classification_system
        )
    )
    # I punti della classifica a punti, se le gare sono a punti.
    try:
        settings.update(CampionatoFormParser.parse_punti(request.form, sistema_gare))
    except ValueError as errore:
        flash(str(errore), "error")
        return redirect(url_for("admin.campionato.wizard_start"))

    # Il listino delle quote (ADR-079): letto prima di creare, perché una
    # quota sbagliata non lasci un campionato senza il suo listino.
    try:
        voci_listino = leggi_dal_modulo(request.form)
    except ValueError as errore:
        flash(str(errore), "error")
        return redirect(url_for("admin.campionato.wizard_start"))

    # Competizione di prova (ADR-058): stesso campionato, con il flag e la
    # scadenza. Il limite si controlla qui, prima di creare, ed è lo stesso
    # delle gare singole.
    e_prova = bool(wizard_data.get("is_prova"))
    if e_prova:
        from models.exceptions import ConflictError
        from models.prova.service import ProvaService

        try:
            ProvaService.verifica_limite(current_user.id)
        except ConflictError as errore:
            flash(str(errore), "error")
            return redirect(url_for("admin.campionato.wizard_start"))
        settings.update(ProvaService.campi_di_creazione())

    # Create the campionato
    try:
        campionato = _crea_dal_wizard(
            wizard_data, classification_system, settings, voci_listino
        )

        # Clear wizard session
        session.pop(WIZARD_SESSION_KEY, None)

        if e_prova:
            from models.prova.visibility import invalida_ambito

            invalida_ambito()
            flash(
                _(
                    "Prova «%(name)s» creata: solo tu la vedi.",
                    name=wizard_data["name"],
                ),
                "success",
            )
        else:
            flash(
                _(
                    'Campionato "%(name)s" creato con successo!',
                    name=wizard_data["name"],
                ),
                "success",
            )
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato.id)
        )

    except Exception as e:
        flash(_("Errore durante la creazione: %(error)s", error=str(e)), "error")
        return redirect(url_for("admin.campionato.wizard_start"))


@transactional(domain="campionato")
def _crea_dal_wizard(wizard_data, classification_system, settings, voci_listino):
    """Campionato, listino e playoff del wizard, in una transazione sola.

    I playoff possono arrivare da un preset con criteri e regole della finale
    (ADR-082): se uno di questi non passa i controlli della finale, non deve
    restare un campionato a metà, senza i suoi playoff.
    """
    from models.preset.payload import configurazioni_dal_wizard

    campionato = campionato_service.create_campionato_with_director(
        name=wizard_data["name"],
        creator_user_id=current_user.id,
        campionato_type=wizard_data["campionato_type"],
        challenge_mode=wizard_data["challenge_mode"],
        is_active=True,
        planned_gare_count=wizard_data["planned_gare_count"],
        default_classification_system=classification_system,
        default_gara_classification_system=wizard_data.get(
            "default_gara_classification_system"
        ),
        **settings,
    )
    if voci_listino:
        ListinoService.salva(
            campionato_id=campionato.id, voci=voci_listino, nella_storia=False
        )
    # Elite dal primo posto, Academy subito dopo; dal preset, il resto della
    # configurazione di ciascuno.
    for config in configurazioni_dal_wizard(wizard_data):
        campionato_service.create_playoff_config(campionato_id=campionato.id, **config)
    return campionato


@campionato_bp.route("/wizard/cancel", methods=["GET", "POST"])
@login_required
def wizard_cancel():
    """Annulla il wizard e torna alla dashboard."""
    session.pop(WIZARD_SESSION_KEY, None)
    flash(_("Creazione campionato annullata"), "info")
    return redirect(url_for("dashboard.dashboard"))


# =============================================================================
# ROUTE LEGACY (compatibilità con vecchi form)
# =============================================================================


@campionato_bp.route("/create", methods=["POST"])
@login_required
def create_campionato():
    """Crea nuovo campionato (LEGACY - mantiene compatibilità).

    DEPRECATO: Usa /wizard per il nuovo flusso multi-step.
    Questa route è mantenuta per retrocompatibilità con form esistenti.
    """
    if not (current_user.is_admin or current_user.is_director):
        flash(_("Non hai i permessi per creare un campionato."), "error")
        return redirect(url_for("dashboard.dashboard"))
    negato = _campionato_negato()
    if negato is not None:
        return negato

    name = request.form.get("name", "").strip()
    if not name:
        flash(_("Il nome del campionato è obbligatorio"), "error")
        return redirect(url_for("dashboard.dashboard"))

    campionato_type = request.form.get("campionato_type", "amalfi")
    challenge_mode = "challenge_mode" in request.form

    # Deprecated fields (still supported for backwards compatibility)
    without_x = "without_x" in request.form
    final_playoffs = "final_playoffs" in request.form

    # Map without_x to default_odd_policy
    default_odd_policy = (
        OddNumberPolicy.TRIO.value if without_x else OddNumberPolicy.BYE.value
    )

    # Usa il service layer
    campionato_service.create_campionato_with_director(
        name=name,
        creator_user_id=current_user.id,
        campionato_type=campionato_type,
        challenge_mode=challenge_mode,
        is_active=True,
        default_odd_policy=default_odd_policy,
        # Legacy fields (deprecated but still passed for compatibility)
        without_x=without_x,
        final_playoffs=final_playoffs,
    )

    flash(_('Campionato "%(name)s" creato con successo!', name=name), "success")
    return redirect(url_for("dashboard.dashboard"))


@campionato_bp.route("/<int:campionato_id>")
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def campionato_detail(campionato_id):
    """Dettaglio campionato con gare"""
    # Use the service layer instead of direct database access
    campionato_data = campionato_service.get_campionato_detail_data(campionato_id)
    campionato = campionato_data["campionato"]
    gare = campionato_data["gare"]
    candidate_directors = campionato_data["candidate_directors"]

    # Controlla se l'utente può gestire director per questo campionato
    from models.user.models import DirectorAssignment

    can_manage_directors = current_user.is_admin or (
        db.session.query(DirectorAssignment)
        .filter(
            DirectorAssignment.entity_type == "campionato",
            DirectorAssignment.entity_id == campionato.id,
            DirectorAssignment.user_id == current_user.id,
        )
        .first()
        is not None
    )

    # Calcola statistiche avanzate del campionato
    campionato_stats = campionato_service.calculate_campionato_statistics(campionato_id)

    # Calcola classifica generale se ci sono gare completate o gare in corso con tutti i
    # round completati
    general_classification = None
    last_completed_gara_number = None

    # Trova gare completate o gare "playing" ma con tutti i round completati
    eligible_garas = []
    for p in gare:
        if p.status == GaraStatus.COMPLETED.value:
            eligible_garas.append(p)
        elif p.status == GaraStatus.PLAYING.value and p.current_round > p.rounds_count:
            # Gara tecnicamente completata ma non ancora marcata come tale
            eligible_garas.append(p)

    if eligible_garas:
        last_completed_gara_number = max(p.number for p in eligible_garas)
        general_classification = campionato_service.calculate_general_classification(
            campionato_id
        )

    # Get verified venues for location suggestions
    from models.location.models import BilliardHall

    verified_venues = (
        BilliardHall.query.filter_by(is_active=True, verified=True)
        .order_by(BilliardHall.name)
        .all()
    )

    # Playoff feasibility check (for terminate button warning)
    playoff_feasibility = None
    if campionato.has_playoff_configurations() and not campionato.terminated_at:
        playoff_feasibility = campionato_service.check_playoff_feasibility(
            campionato_id
        )

    # Playoff status (for terminated campionati with playoff configs)
    playoff_status = None
    campionato_players = []
    if campionato.terminated_at and campionato.has_playoff_configurations():
        from models.playoff.services import PlayoffService

        # Lazy expiration: check deadlines on page load
        PlayoffService.expire_old_qualifications()

        playoff_status = PlayoffService.get_campionato_playoff_status(campionato_id)

        # Get campionato players for manual add dropdown
        from models.competition.models import Inscription, Gara
        from models.user.models import User

        player_ids = (
            db.session.query(Inscription.user_id)
            .join(Gara)
            .filter(Gara.campionato_id == campionato_id)
            .distinct()
            .all()
        )
        campionato_players = (
            User.query.filter(User.id.in_([pid for (pid,) in player_ids]))
            .order_by(User.username)
            .all()
        )

    # La zona playoff nella classifica generale (canvas 7.1): chi verrebbe
    # invitato, o chi lo e' stato. Senza configurazioni non c'e' zona.
    from models.campionato.esito import (
        campionato_concluso,
        podio_da_classifica,
        vincitori_delle_gare,
    )
    from models.playoff.fase import FasePlayoff, fase_playoff
    from models.playoff.zona import zone_playoff

    # A campionato concluso (canvas «campionato-concluso») la fascia annuncia
    # il campione — il primo della classifica, non il vincitore della finale —
    # e la classifica perde la zona playoff, che non segna più niente.
    concluso = campionato_concluso(campionato)
    zone = (
        zone_playoff(campionato)
        if general_classification
        and campionato.has_playoff_configurations()
        and not concluso
        else []
    )

    return render_template(
        "admin/campionato_detail.html",
        campionato=campionato,
        # Gli esercizi offribili per la X (issue #267): il modale di creazione
        # gara li mostra solo con `odd_number_policy = bye_with_challenge`.
        x_challenges=ProvaDellaXService.esercizi_offribili(),
        gare=gare,
        users=candidate_directors,
        can_manage_directors=can_manage_directors,
        campionato_stats=campionato_stats,
        general_classification=general_classification,
        last_completed_gara_number=last_completed_gara_number,
        zone_playoff=zone,
        verified_venues=verified_venues,
        default_distance=DEFAULT_DISTANCE,
        discipline_choices=Discipline.get_choices(),
        default_discipline=Discipline.NINE_BALL.value,
        # Le formule che la finale dei playoff può scegliere.
        strategie_playoff=CAMPIONATO_TYPES,
        # Nel campionato a piazzamenti il modale «Nuova gara» sceglie il
        # formato della serata (ADR-080): i nomi, e i vincoli di ogni formato
        # che `strategia_gara.js` applica ai menu.
        strategie_gara=CAMPIONATO_TYPES,
        available_strategies=get_available_strategies(),
        playoff_feasibility=playoff_feasibility,
        playoff_status=playoff_status,
        # A che punto sono i playoff: la fascia e gli invitati ne dipendono.
        fase_playoff=fase_playoff(campionato),
        FasePlayoff=FasePlayoff,
        concluso=concluso,
        podio=podio_da_classifica(general_classification) if concluso else [],
        # Chi ha vinto ogni gara conclusa, finale compresa: la stessa query
        # della vetrina.
        vincitori_gare=vincitori_delle_gare(gare),
        campionato_players=campionato_players,
        storia_playoff=_storia_dei_playoff(campionato),
        proposte_inviti=_proposte_inviti(playoff_status),
        # La data con cui il modale «Nuova gara» si presenta: oggi o una
        # settimana dopo l'ultima; in una prova, domani o il giorno dopo
        # l'ultima (ADR-016 vuole le gare in ordine).
        data_proposta_gara=TournamentService.data_proposta_gara(campionato_id),
    )


@campionato_bp.route("/<int:campionato_id>/edit", methods=["GET", "POST"])
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def edit_campionato(campionato_id):
    """Modifica campionato - allineato al wizard di creazione"""
    from models.location.models import BilliardHall

    campionato = db.get_or_404(Campionato, campionato_id)

    if request.method == "POST":
        # Usa il service layer invece del direct database access
        try:
            # Tipo, sistemi e valori proposti alle gare: un modo solo di
            # leggere il modulo, lo stesso di «Salva come preset» (ADR-082).
            configurazione = CampionatoFormParser.parse_configurazione(
                request.form, campionato.campionato_type
            )

            # Il listino delle quote vale per tutte le serate (ADR-079): non è un
            # valore proposto alle gare, è l'elenco delle categorie del
            # campionato, quindi non passa dalla proposta qui sotto: si
            # salva prima, così la sua voce di storia non copre quella dei valori.
            voci_listino = leggi_dal_modulo(request.form)
            if voci_listino is not None:
                ListinoService.salva(
                    campionato_id=campionato_id,
                    voci=voci_listino,
                    autore=current_user,
                    motivo=request.form.get("motivo"),
                )

            from models.storia.service import StoriaModificheService

            voci_prima = {
                v.id for v in StoriaModificheService.voci_del_campionato(campionato_id)
            }
            campionato_service.update_campionato(
                campionato_id=campionato_id,
                autore=current_user,
                motivo=request.form.get("motivo"),
                name=request.form["name"],
                **configurazione,
            )
            flash(_("Campionato aggiornato: la modifica resta nella sua storia."))

            # Il campionato propone, la gara decide (ADR-075): se è cambiato un
            # valore proposto e ci sono gare da avviare, si chiede a quali
            # applicarlo invece di spingerlo su tutte.
            nuove = [
                v
                for v in StoriaModificheService.voci_del_campionato(campionato_id)
                if v.id not in voci_prima
            ]
            from models.campionato.proposte import CAMPI_PROPOSTI, proposta

            # La voce dei valori proposti: un ricalcolo (punti per posizione,
            # catena della classifica generale) ne scrive una sua accanto.
            for voce in nuove:
                cambi = {
                    r.field: (r.old_value, r.new_value)
                    for r in voce.fields
                    if r.field in CAMPI_PROPOSTI
                }
                if cambi and proposta(db.session.get(Campionato, campionato_id), cambi):
                    return redirect(
                        url_for(
                            "admin.campionato.proposta_gare",
                            campionato_id=campionato_id,
                            voce_id=voce.id,
                        )
                    )
        except ValueError as ve:
            flash(str(ve), "error")

        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    # GET: Prepare data for template
    venues = BilliardHall.query.order_by(BilliardHall.name).all()
    matchmaking_strategies = CAMPIONATO_TYPES
    # Tutte e quattro: il sistema di classifica si cambia nella stessa pagina,
    # e un campionato nato con la lista d'attesa deve ritrovarla nel menu —
    # senza la voce, il salvataggio la sostituiva in silenzio con la X.
    odd_policies = opzioni_dispari()

    # I playoff si cambiano anche da qui finché il campionato è in corso
    # (issue #732): il modulo di creazione li propone, e a stagione avviata
    # il direttore li allarga in base alla partecipazione o li toglie.
    from models.playoff.models import PlayoffConfiguration

    configurazioni_playoff = (
        PlayoffConfiguration.query.filter_by(
            campionato_id=campionato_id, is_active=True
        )
        .order_by(PlayoffConfiguration.id)
        .all()
    )

    return render_template(
        "admin/campionato_edit.html",
        campionato=campionato,
        venues=venues,
        matchmaking_strategies=matchmaking_strategies,
        odd_policies=odd_policies,
        configurazioni_playoff=configurazioni_playoff,
        discipline_choices=Discipline.get_choices(),
        strategie_playoff=CAMPIONATO_TYPES,
    )


def _proposte_inviti(playoff_status):
    """Per ogni playoff con inviti partiti, la proposta dopo una correzione."""
    from models.playoff.proposta_inviti import proposta_inviti

    if not playoff_status or not playoff_status.get("has_playoffs"):
        return {}
    proposte = {}
    for stato in playoff_status.get("configurations", []):
        config = stato["configuration"]
        piano = proposta_inviti(config.id)
        if piano is not None:
            proposte[config.id] = piano
    return proposte


def _storia_dei_playoff(campionato):
    """La storia di tutte le configurazioni dei playoff del campionato."""
    from models.playoff.models import PlayoffConfiguration
    from models.storia.service import StoriaModificheService

    ids = [
        c.id for c in PlayoffConfiguration.query.filter_by(campionato_id=campionato.id)
    ]
    return StoriaModificheService.voci_dei_playoff(ids)


@campionato_bp.route(
    "/<int:campionato_id>/proposta/<int:voce_id>", methods=["GET", "POST"]
)
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def proposta_gare(campionato_id, voce_id):
    """A quali gare già create applicare i valori nuovi del campionato (ADR-075).

    Si mostrano le gare non ancora avviate, campo per campo; sono spuntate
    quelle che avevano il valore vecchio del campionato. Nessuna gara cambia
    senza una scelta del direttore.
    """
    from models.campionato.proposte import CAMPI_PROPOSTI, applica, proposta
    from models.storia.models import SettingsChange

    campionato = db.get_or_404(Campionato, campionato_id)
    voce = db.get_or_404(SettingsChange, voce_id)
    if voce.campionato_id != campionato.id:
        abort(404)
    cambi = {
        r.field: (r.old_value, r.new_value)
        for r in voce.fields
        if r.field in CAMPI_PROPOSTI
    }
    ritorno = url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)

    if request.method == "POST":
        nuovi = {CAMPI_PROPOSTI[c]: nuovo for c, (_v, nuovo) in cambi.items()}
        scelte: dict = {}
        for chiave in request.form.getlist("scelta"):
            gara_id, _sep, campo = chiave.partition(":")
            if gara_id.isdigit() and campo in nuovi:
                scelte.setdefault(int(gara_id), []).append(campo)
        try:
            toccate = applica(
                campionato,
                scelte,
                nuovi,
                autore=current_user,
                motivo=request.form.get("motivo") or voce.reason,
            )
            if toccate:
                flash(
                    ngettext(
                        "Valori applicati a %(num)d gara.",
                        "Valori applicati a %(num)d gare.",
                        toccate,
                    )
                )
            else:
                flash(_("Nessuna gara cambiata: restano con i loro valori."), "info")
        except ValueError as ve:
            flash(str(ve), "error")
        return redirect(ritorno)

    return render_template(
        "admin/campionato_proposta_gare.html",
        campionato=campionato,
        voce=voce,
        righe=proposta(campionato, cambi),
        ritorno=ritorno,
    )


@campionato_bp.route("/<int:campionato_id>/delete", methods=["POST"])
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def delete_campionato(campionato_id):
    """Elimina campionato (service layer, gestione errori user-friendly)"""
    try:
        campionato_service.delete_campionato(campionato_id)
        flash("Campionato cancellato con successo!")
        return redirect(url_for("dashboard.dashboard"))
    except ValueError as ve:
        flash(str(ve))
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )
    except IntegrityError:
        flash("Cancellazione bloccata da vincoli di integrità.")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )


@campionato_bp.route("/<int:campionato_id>/soft-delete", methods=["POST"])
@login_required
@admin_required
def soft_delete_campionato(campionato_id):
    """Soft delete campionato - admin only.

    Marks the campionato and all its garas as deleted.
    Supports cascade options for related matches.
    """
    campionato = db.get_or_404(Campionato, campionato_id)

    # Get cascade option from form
    cascade_option = request.form.get("cascade_option", "delete_all")
    reason = request.form.get("reason", "").strip()

    campionato_name = campionato.name

    try:
        success = campionato_service.soft_delete_campionato(
            campionato_id=campionato_id,
            deleted_by_id=current_user.id,
            cascade_option=cascade_option,
            reason=reason,
        )

        if success:
            if cascade_option == "keep_matches":
                flash(
                    f'Campionato "{campionato_name}" eliminato. '
                    f"I match sono stati mantenuti come match individuali.",
                    "success",
                )
            else:
                flash(
                    f'Campionato "{campionato_name}" eliminato con successo!', "success"
                )
        else:
            flash(f'Campionato "{campionato_name}" era già eliminato.', "warning")

    except ValueError as ve:
        flash(str(ve), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    return redirect(url_for("dashboard.dashboard"))


@campionato_bp.route("/<int:campionato_id>/terminate", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def terminate_campionato(campionato_id):
    """Termina manualmente il campionato."""
    campionato = db.get_or_404(Campionato, campionato_id)
    campionato_name = campionato.name
    try:
        success = campionato_service.terminate_campionato(campionato_id)
        if success:
            flash(
                _(
                    'Campionato "%(name)s" terminato con successo.',
                    name=campionato_name,
                ),
                "success",
            )
        else:
            flash(_("Il campionato è già stato terminato."), "warning")
    except ValueError as ve:
        flash(str(ve), "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route("/<int:campionato_id>/update-playoff-min", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def update_playoff_min(campionato_id):
    """Aggiorna min_garas_played di una configurazione playoff."""
    config_id = request.form.get("config_id", type=int)
    new_min = request.form.get("new_min", type=int)

    if not config_id or new_min is None or new_min < 0:
        flash(_("Parametri non validi."), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    try:
        campionato_service.update_playoff_min_garas(
            campionato_id,
            config_id,
            new_min,
            autore=current_user,
            motivo=request.form.get("motivo"),
        )
        flash(_("Requisito minimo gare aggiornato."), "success")
    except ValueError as ve:
        flash(str(ve), "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


# ── Playoff routes ──────────────────────────────────────────────


@campionato_bp.route("/<int:campionato_id>/start-playoff", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def start_playoff(campionato_id):
    """Avvia i playoff: genera qualificazioni dalla classifica.

    Data dei playoff e scadenza degli inviti arrivano dal foglio «Avvia i
    playoff», nel fuso di chi scrive (ADR-043). Il foglio le chiede entrambe;
    senza, il servizio tiene i valori di sempre.
    """
    from utils.local_time import parse_local_datetime

    try:
        results = campionato_service.start_playoff(
            campionato_id,
            scheduled_date=parse_local_datetime(request.form.get("scheduled_date")),
            response_deadline=parse_local_datetime(
                request.form.get("response_deadline")
            ),
        )
        total = sum(len(qs) for qs in results.values())
        if total == 0:
            flash(
                _(
                    (
                        "Playoff avviati ma nessun giocatore qualificato. Verifica la "
                        "classifica."
                    )
                ),
                "warning",
            )
        else:
            flash(
                _("Playoff avviati: %(count)s giocatori qualificati.", count=total),
                "success",
            )
    except ValueError as ve:
        msg = str(ve)
        if "già avviati" in msg:
            flash(msg, "info")
        else:
            flash(msg, "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


def _config_del_campionato(campionato_id: int, config_id: int):
    """La configurazione playoff, se appartiene al campionato dell'indirizzo.

    Il permesso si controlla sul campionato dell'indirizzo: una configurazione
    di un altro campionato, passata come numero, non va toccata. Altrimenti il
    direttore di un campionato agirebbe sui playoff di un altro cambiando un
    numero nell'indirizzo. In quel caso dice «non trovata» e torna ``None``.
    """
    from models.playoff.models import PlayoffConfiguration

    config = db.session.get(PlayoffConfiguration, config_id)
    if not config or config.campionato_id != campionato_id:
        flash(_("Configurazione playoff non trovata."), "error")
        return None
    return config


def _invito_della_config(config_id: int, qualification_id: int):
    """L'invito, se appartiene alla configurazione dell'indirizzo; o ``None``."""
    from models.playoff.models import PlayoffQualification

    qualifica = db.session.get(PlayoffQualification, qualification_id)
    if not qualifica or qualifica.configuration_id != config_id:
        flash(_("Invito non trovato."), "error")
        return None
    return qualifica


def _alla_pagina_del_campionato(campionato_id: int):
    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


def _ritorno(campionato_id: int):
    """Dove torna chi ha toccato i playoff: la pagina da cui è partito.

    Le configurazioni si cambiano dalla linguetta Playoff e, a stagione in
    corso, dal modulo di modifica del campionato (issue #732): ciascuno passa
    il suo indirizzo in ``next``. Un indirizzo esterno non vale.
    """
    from utils.safe_redirect import safe_next_url

    destinazione = safe_next_url(request.form.get("next"))
    if destinazione:
        return redirect(destinazione)
    return _alla_pagina_del_campionato(campionato_id)


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/calendario", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_calendario(campionato_id, config_id):
    """Sposta la data dei playoff o la scadenza degli inviti, fino all'avvio."""
    from models.playoff.models import PlayoffConfiguration
    from models.playoff.services import PlayoffService
    from utils.local_time import parse_local_datetime

    config = db.session.get(PlayoffConfiguration, config_id)
    if not config or config.campionato_id != campionato_id:
        flash(_("Configurazione playoff non trovata."), "error")
    else:
        try:
            PlayoffService.aggiorna_calendario(
                config_id,
                scheduled_date=parse_local_datetime(request.form.get("scheduled_date")),
                response_deadline=parse_local_datetime(
                    request.form.get("response_deadline")
                ),
                autore=current_user,
                motivo=request.form.get("motivo"),
            )
            flash(_("Data e scadenza del playoff aggiornate."), "success")
        except ValueError as errore:
            flash(str(errore), "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route(
    "/<int:campionato_id>/create-playoff-gara/<int:config_id>", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def create_playoff_gara(campionato_id, config_id):
    """Crea la gara playoff e iscrive i giocatori confermati."""
    from models.playoff.services import PlayoffService
    from models.playoff.models import PlayoffConfiguration

    config = db.session.get(PlayoffConfiguration, config_id)
    if not config or config.campionato_id != campionato_id:
        flash(_("Configurazione playoff non trovata."), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    # If gara already exists, redirect to it
    if config.gara is not None:
        return redirect(
            url_for("admin.competition.gara_detail", gara_id=config.gara.id)
        )

    try:
        gara = PlayoffService.create_playoff_gara(config_id)
        flash(
            _('Gara playoff "%(name)s" creata con successo.', name=gara.name),
            "success",
        )
        return redirect(url_for("admin.competition.gara_detail", gara_id=gara.id))
    except ValueError as ve:
        flash(str(ve), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/add-player", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_add_player(campionato_id, config_id):
    """Aggiunge manualmente un giocatore alla lista playoff."""
    if _config_del_campionato(campionato_id, config_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    from models.playoff.services import PlayoffService

    user_id = request.form.get("user_id", type=int)
    if not user_id:
        flash(_("Seleziona un giocatore."), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    try:
        PlayoffService.admin_add_player(
            config_id,
            user_id,
            current_user.username,
            autore=current_user,
            motivo=request.form.get("motivo"),
        )
        flash(_("Giocatore aggiunto ai playoff."), "success")
    except ValueError as ve:
        flash(str(ve), "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/remove-player", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_remove_player(campionato_id, config_id):
    """Rimuove un giocatore dalla lista playoff."""
    if _config_del_campionato(campionato_id, config_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    from models.playoff.services import PlayoffService

    qualification_id = request.form.get("qualification_id", type=int)
    if not qualification_id:
        flash(_("Qualificazione non specificata."), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    if _invito_della_config(config_id, qualification_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    try:
        PlayoffService.admin_remove_player(
            qualification_id,
            current_user.username,
            autore=current_user,
            motivo=request.form.get("motivo"),
        )
        flash(_("Giocatore rimosso dai playoff."), "success")
    except ValueError as ve:
        flash(str(ve), "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/respond", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_respond_for_player(campionato_id, config_id):
    """Registra la risposta che un qualificato ha dato a voce al direttore."""
    if _config_del_campionato(campionato_id, config_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    from models.playoff.services import PlayoffService

    qualification_id = request.form.get("qualification_id", type=int)
    answer = (request.form.get("answer") or "").strip()

    if not qualification_id or answer not in ("accept", "decline"):
        flash(_("Risposta non valida."), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    if _invito_della_config(config_id, qualification_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    try:
        replacement = PlayoffService.respond_on_behalf(
            qualification_id,
            accept=(answer == "accept"),
            responded_by_id=current_user.id,
            motivo=request.form.get("motivo"),
        )
    except ValueError as ve:
        flash(str(ve), "error")
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    if answer == "accept":
        flash(_("Partecipazione confermata per conto del giocatore."), "success")
    elif replacement is not None:
        flash(
            _(
                "Rifiuto registrato: l'invito passa a %(name)s.",
                name=replacement.user.username if replacement.user else "—",
            ),
            "success",
        )
    else:
        flash(
            _("Rifiuto registrato. Nessun altro giocatore idoneo da invitare."),
            "info",
        )

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/scoring", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_update_scoring(campionato_id, config_id):
    """Decide se la classifica finale è quella dei playoff, e con che peso."""
    if _config_del_campionato(campionato_id, config_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    from models.playoff.services import PlayoffService

    try:
        PlayoffService.update_scoring(
            config_id,
            final_ranking_mode=request.form.get("final_ranking_mode"),
            playoff_weight=request.form.get("playoff_weight", type=int),
            autore=current_user,
            motivo=request.form.get("motivo"),
        )
        flash(_("Regole della classifica finale aggiornate."), "success")
    except ValueError as ve:
        flash(str(ve), "error")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route(
    "/<int:campionato_id>/playoff/config/<int:config_id>/edit", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_edit_config(campionato_id, config_id):
    """Modifica una configurazione playoff (solo pre-avvio)."""
    if _config_del_campionato(campionato_id, config_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    from models.playoff.services import PlayoffService

    fields = {}
    for key in (
        "name",
        "positions_from",
        "positions_to",
        "max_participants",
        "min_garas_played",
        "discipline",
        "distance",
        "rounds_count",
        "strategy_type",
        "odd_number_policy",
        "classification_system",
    ):
        val = request.form.get(key)
        if val is not None and val != "":
            if key in (
                "positions_from",
                "positions_to",
                "max_participants",
                "min_garas_played",
                "distance",
                "rounds_count",
            ):
                fields[key] = int(val)
            else:
                fields[key] = val
        elif val == "" and key in (
            "discipline",
            "strategy_type",
            "odd_number_policy",
            "classification_system",
            "min_garas_played",
            "distance",
            "rounds_count",
        ):
            fields[key] = None  # Clear override → inherit from campionato

    try:
        config = PlayoffService.update_configuration(
            config_id,
            autore=current_user,
            motivo=request.form.get("motivo"),
            **fields,
        )
        flash(_("Configurazione playoff aggiornata."), "success")
    except ValueError as ve:
        flash(str(ve), "error")
        return _ritorno(campionato_id)

    # La finale c'è già e non è avviata: il cambio le si propone, non le si
    # impone (ADR-075), come il campionato fa con le sue gare.
    from models.playoff.proposta_finale import proposta_alla_finale
    from models.storia.service import StoriaModificheService

    voci = StoriaModificheService.voci_dei_playoff([config.id])
    if voci:
        cambi = {r.field: (r.old_value, r.new_value) for r in voci[0].fields}
        if proposta_alla_finale(config, cambi):
            return redirect(
                url_for(
                    "admin.campionato.playoff_proposta_finale",
                    campionato_id=campionato_id,
                    config_id=config.id,
                    voce_id=voci[0].id,
                )
            )
    return _ritorno(campionato_id)


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/riconferma", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_riconferma_per_conto(campionato_id, config_id):
    """Il direttore riconferma l'invito accettato al posto del giocatore."""
    from models.competition.riconferma import riconferma_invito
    from models.playoff.models import PlayoffQualification

    ritorno = url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    qual = db.session.get(
        PlayoffQualification, request.form.get("qualification_id", type=int)
    )
    if (
        qual is None
        or qual.configuration_id != config_id
        or qual.configuration.campionato_id != campionato_id
    ):
        flash(_("Invito non trovato."), "error")
        return redirect(ritorno)
    riconferma_invito(qual.id, autore=current_user)
    flash(
        _("Partecipazione riconfermata: resta scritto che l'hai fatto tu."), "success"
    )
    return redirect(ritorno)


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/proposta-inviti", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_proposta_inviti(campionato_id, config_id):
    """Accetta o rifiuta la proposta di inviti dopo una correzione (ADR-075)."""
    from models.playoff import proposta_inviti
    from models.playoff.models import PlayoffConfiguration

    ritorno = url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    config = db.session.get(PlayoffConfiguration, config_id)
    if not config or config.campionato_id != campionato_id:
        flash(_("Configurazione playoff non trovata."), "error")
        return redirect(ritorno)
    decisione = request.form.get("decisione")
    motivo = request.form.get("motivo")
    try:
        if decisione == "accetta":
            piano = proposta_inviti.accetta(
                config_id, autore=current_user, motivo=motivo
            )
            flash(
                _(
                    "Inviti aggiornati: %(ritirati)d ritirati, %(nuovi)d nuovi.",
                    ritirati=len(piano.da_ritirare),
                    nuovi=len(piano.da_invitare),
                ),
                "success",
            )
        elif decisione == "rifiuta":
            proposta_inviti.rifiuta(config_id, autore=current_user, motivo=motivo)
            flash(_("Gli inviti restano come sono."), "info")
        else:
            flash(_("Scelta non valida."), "error")
    except ValueError as ve:
        flash(str(ve), "error")
    return redirect(ritorno)


@campionato_bp.route(
    "/<int:campionato_id>/playoff/<int:config_id>/proposta/<int:voce_id>",
    methods=["GET", "POST"],
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_proposta_finale(campionato_id, config_id, voce_id):
    """Applicare alla finale già creata la configurazione corretta? (ADR-075)"""
    from models.playoff.models import PlayoffConfiguration
    from models.playoff.proposta_finale import (
        applica_alla_finale,
        proposta_alla_finale,
    )
    from models.storia.models import SettingsChange

    config = db.get_or_404(PlayoffConfiguration, config_id)
    voce = db.get_or_404(SettingsChange, voce_id)
    if config.campionato_id != campionato_id or voce.playoff_config_id != config.id:
        abort(404)
    ritorno = url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    cambi = {r.field: (r.old_value, r.new_value) for r in voce.fields}

    if request.method == "POST":
        try:
            if applica_alla_finale(
                config,
                request.form.getlist("scelta"),
                autore=current_user,
                motivo=request.form.get("motivo") or voce.reason,
            ):
                flash(_("Finale aggiornata."), "success")
            else:
                flash(_("La finale resta com'era."), "info")
        except ValueError as ve:
            flash(str(ve), "error")
        return redirect(ritorno)

    return render_template(
        "admin/playoff_proposta_finale.html",
        campionato=config.campionato,
        config=config,
        voce=voce,
        campi=proposta_alla_finale(config, cambi),
        ritorno=ritorno,
    )


@campionato_bp.route("/<int:campionato_id>/playoff/config/add", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_add_config(campionato_id):
    """Aggiunge una nuova configurazione playoff."""
    from models.playoff.services import PlayoffService

    name = request.form.get("name", "").strip()
    positions_from = request.form.get("positions_from", type=int)
    positions_to = request.form.get("positions_to", type=int)
    max_participants = request.form.get("max_participants", type=int)

    if not name or not positions_from or not positions_to or not max_participants:
        flash(_("Tutti i campi obbligatori devono essere compilati."), "error")
        return _ritorno(campionato_id)

    kwargs = {}
    min_garas = request.form.get("min_garas_played", type=int)
    if min_garas is not None:
        kwargs["min_garas_played"] = min_garas

    try:
        PlayoffService.add_configuration(
            campionato_id=campionato_id,
            name=name,
            positions_from=positions_from,
            positions_to=positions_to,
            max_participants=max_participants,
            autore=current_user,
            motivo=request.form.get("motivo"),
            **kwargs,
        )
        flash(_("Configurazione playoff aggiunta."), "success")
    except ValueError as ve:
        flash(str(ve), "error")

    return _ritorno(campionato_id)


@campionato_bp.route(
    "/<int:campionato_id>/playoff/config/<int:config_id>/deactivate", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def playoff_deactivate_config(campionato_id, config_id):
    """Disattiva una configurazione playoff."""
    if _config_del_campionato(campionato_id, config_id) is None:
        return _alla_pagina_del_campionato(campionato_id)

    from models.playoff.services import PlayoffService

    try:
        PlayoffService.deactivate_configuration(
            config_id, autore=current_user, motivo=request.form.get("motivo")
        )
        flash(_("Configurazione playoff disattivata."), "success")
    except ValueError as ve:
        flash(str(ve), "error")

    return _ritorno(campionato_id)


@campionato_bp.route("/<int:campionato_id>/toggle_active", methods=["POST"])
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def toggle_campionato_active(campionato_id):
    """Attiva/disattiva campionato"""
    # Usa il service layer invece del direct database access
    campionato = campionato_service.toggle_active_status(campionato_id)

    status = "attivato" if campionato.is_active else "disattivato"
    flash(f'Campionato "{campionato.name}" {status}!')
    return redirect(url_for("dashboard.dashboard"))


@campionato_bp.route("/<int:campionato_id>/add_director", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def add_director(campionato_id):
    """Aggiunge un co‑direttore"""
    new_director_id = int(request.form["user_id"])

    # Usa il service layer invece del direct database access
    try:
        success = campionato_service.add_director(
            campionato_id=campionato_id,
            user_id=new_director_id,
            assigned_by_id=current_user.id,
        )

        if success:
            flash("Direttore aggiunto con successo.")
        else:
            flash("Questo utente è già un direttore.", "warning")

    except ValueError as ve:
        flash(str(ve), "warning")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


@campionato_bp.route("/<int:campionato_id>/remove_director", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def remove_director(campionato_id):
    """Rimuove un co‑direttore"""
    director_id = int(request.form["user_id"])

    # Usa il service layer invece del direct database access
    success = campionato_service.remove_director(
        campionato_id=campionato_id, user_id=director_id
    )

    if success:
        flash("Direttore rimosso con successo.")
    else:
        flash("Direttore non trovato.", "warning")

    return redirect(
        url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
    )


# ────────────────────────────────────────────────────────────────────────────
# VETRINA: LOCANDINA E LINK EREDITATI DALLE GARE (issue #235)
# ────────────────────────────────────────────────────────────────────────────


@campionato_bp.route("/<int:campionato_id>/vetrina")
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def campionato_vetrina(campionato_id):
    """Locandina e link del campionato, che tutte le sue gare ereditano.

    È il caso normale: una grafica sola, caricata una volta, e ogni tappa si
    presenta allo stesso modo sui social. Una singola gara può sempre
    scavalcarla dalla propria vetrina — vedi `Gara.effective_banner_path`.

    Da qui si cura anche la **vetrina del campionato stessa** (`/c/<link>`),
    che è il secondo lotto della issue: descrizione, indirizzo leggibile e
    link esterno. I campi sono gli stessi della gara e fanno due mestieri
    insieme — quello che il campionato mostra sulla propria pagina, e quello
    che le sue gare ereditano quando non hanno niente di proprio.
    """
    from models.competition.showcase_service import ensure_campionato_public_token
    from utils.image_paths import ImagePathManager

    campionato = db.get_or_404(Campionato, campionato_id)

    # Una prova non ha una pagina pubblica: da fuori non esiste (ADR-058).
    if campionato.is_prova:
        flash(
            _(
                "Una competizione di prova non ha vetrina né link pubblico: "
                "in un campionato vero qui trovi il link da condividere."
            ),
            "info",
        )
        return redirect(
            url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)
        )

    banner = (
        ImagePathManager.url_from_db_path(campionato.banner_path)
        if campionato.banner_path
        else None
    )
    gare_che_ereditano = [g for g in campionato.gare if not g.banner_path]

    # Il token può mancare su un campionato costruito prima della migration
    # in un ambiente che non l'ha eseguita: si assegna qui, che è una
    # schermata di **scrittura** del direttore — non nella pagina pubblica,
    # dove una scrittura innescata da un crawler sarebbe un difetto.
    ensure_campionato_public_token(campionato)

    return render_template(
        "admin/campionato_vetrina.html",
        campionato=campionato,
        banner=banner,
        gare_che_ereditano=len(gare_che_ereditano),
        sito=indirizzo_del_sito(),
        url_pubblica=indirizzo_del_sito()
        + url_for(
            "main.campionato_invite",
            identificatore=campionato.public_slug_or_token,
        ),
        url_anteprima=url_for(
            "main.campionato_invite",
            identificatore=campionato.public_slug_or_token,
        ),
    )


# =============================================================================
# COMPETIZIONE DI PROVA (ADR-058)
# =============================================================================


def _torna_al_campionato(campionato_id: int) -> str:
    return url_for("admin.campionato.campionato_detail", campionato_id=campionato_id)


@campionato_bp.route("/<int:campionato_id>/prova/elimina", methods=["POST"])
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def prova_elimina(campionato_id):
    """Elimina il campionato di prova con tutto ciò che gli appartiene."""
    from models.exceptions import DomainError
    from models.prova.service import ProvaService

    campionato = db.get_or_404(Campionato, campionato_id)
    if not campionato.is_prova:
        abort(404)
    nome = campionato.name
    try:
        ProvaService.elimina_prova(campionato_id=campionato_id)
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(_torna_al_campionato(campionato_id))
    flash(_("Prova «%(nome)s» eliminata.", nome=nome), "success")
    return redirect(url_for("dashboard.dashboard"))


@campionato_bp.route(
    "/<int:campionato_id>/prova/invito/<int:qualification_id>/<risposta>",
    methods=["POST"],
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def prova_rispondi_invito(campionato_id, qualification_id, risposta):
    """Il fittizio accetta o rifiuta l'invito ai playoff.

    Non è la risposta «per conto del giocatore» di
    `playoff_respond_for_player`: qui il fittizio risponde da solo, con i
    servizi della route del giocatore, e un rifiuto fa scattare il primo
    degli esclusi come nella realtà.
    """
    from models.exceptions import DomainError
    from models.playoff.models import PlayoffQualification
    from models.prova.simulation_service import SimulationService

    campionato = db.get_or_404(Campionato, campionato_id)
    if not campionato.is_prova or risposta not in ("accetta", "rifiuta"):
        abort(404)
    invito = db.session.get(PlayoffQualification, qualification_id)
    if (
        invito is None
        or invito.configuration is None
        or invito.configuration.campionato_id != campionato_id
    ):
        abort(404)
    try:
        sostituto = SimulationService.rispondi_invito(
            qualification_id, accetta=(risposta == "accetta")
        )
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(_torna_al_campionato(campionato_id))

    if risposta == "accetta":
        flash(_("Invito accettato."), "success")
    elif sostituto is not None:
        flash(
            _(
                "Rifiuto registrato: l'invito passa a %(name)s.",
                name=sostituto.user.username if sostituto.user else "—",
            ),
            "success",
        )
    else:
        flash(
            _("Rifiuto registrato. Nessun altro giocatore idoneo da invitare."),
            "info",
        )
    return redirect(_torna_al_campionato(campionato_id))


@campionato_bp.route(
    "/<int:campionato_id>/prova/inviti/accetta-tutti", methods=["POST"]
)
@login_required
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def prova_accetta_inviti(campionato_id):
    """Accetta tutti gli inviti ai playoff ancora in attesa dei fittizi."""
    from models.exceptions import DomainError
    from models.prova.simulation_service import SimulationService

    campionato = db.get_or_404(Campionato, campionato_id)
    if not campionato.is_prova:
        abort(404)
    try:
        quanti = SimulationService.accetta_tutti_gli_inviti(campionato_id)
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(_torna_al_campionato(campionato_id))
    if quanti == 0:
        flash(_("Nessun invito in attesa."), "info")
    else:
        flash(_("%(quanti)s inviti accettati.", quanti=quanti), "success")
    return redirect(_torna_al_campionato(campionato_id))


@campionato_bp.route("/<int:campionato_id>/vetrina", methods=["POST"])
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def salva_campionato_vetrina(campionato_id):
    """Descrizione, indirizzo leggibile e link esterno del campionato."""
    from models.competition.showcase_service import update_campionato_showcase
    from models.exceptions import DomainError

    db.get_or_404(Campionato, campionato_id)
    try:
        update_campionato_showcase(
            campionato_id,
            slug=request.form.get("slug"),
            external_url=request.form.get("external_url"),
            external_label=request.form.get("external_label"),
            description=request.form.get("description"),
            rules_url=request.form.get("rules_url"),
        )
        flash(_("Vetrina del campionato aggiornata."), "success")
    except DomainError as errore:
        flash(str(errore), "danger")
    return redirect(
        url_for("admin.campionato.campionato_vetrina", campionato_id=campionato_id)
    )


@campionato_bp.route("/<int:campionato_id>/vetrina/banner", methods=["POST"])
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def carica_banner_campionato(campionato_id):
    """Carica la locandina del campionato."""
    import os

    from werkzeug.utils import secure_filename

    from models.base import utc_now
    from models.competition.showcase_service import set_campionato_banner
    from routes.admin.competition.vetrina import MISURA_BANNER
    from utils.image_paths import ImagePathManager
    from utils.image_upload import estensione_ammessa, salva_immagine_ridimensionata

    db.get_or_404(Campionato, campionato_id)
    destinazione = url_for(
        "admin.campionato.campionato_vetrina", campionato_id=campionato_id
    )

    file = request.files.get("banner")
    if file is None or not file.filename:
        flash(_("Nessuna immagine selezionata."), "warning")
        return redirect(destinazione)
    if not estensione_ammessa(file.filename):
        flash(_("Formato non supportato. Usa JPG, PNG o GIF."), "danger")
        return redirect(destinazione)

    try:
        nome = secure_filename(
            f"campionato_{campionato_id}_"
            f"{utc_now().strftime('%Y%m%d_%H%M%S')}_{file.filename}"
        )
        ImagePathManager.ensure_banner_upload_dir()
        percorso = os.path.join(ImagePathManager.get_banner_upload_dir(), nome)
        salva_immagine_ridimensionata(file, percorso, max_size=MISURA_BANNER)
        set_campionato_banner(campionato_id, ImagePathManager.get_banner_db_path(nome))
        flash(
            _("Locandina caricata: la useranno tutte le gare senza una propria."),
            "success",
        )
    except Exception as errore:  # noqa: BLE001 — il messaggio va all'utente
        flash(
            _("Non è stato possibile caricare l'immagine: %(errore)s", errore=errore),
            "danger",
        )
    return redirect(destinazione)


@campionato_bp.route("/<int:campionato_id>/vetrina/banner/rimuovi", methods=["POST"])
@campionato_manager_required(lambda campionato_id, **_: campionato_id)
def rimuovi_banner_campionato(campionato_id):
    """Toglie la locandina del campionato."""
    from models.competition.showcase_service import set_campionato_banner

    db.get_or_404(Campionato, campionato_id)
    set_campionato_banner(campionato_id, None)
    flash(_("Locandina rimossa."), "info")
    return redirect(
        url_for("admin.campionato.campionato_vetrina", campionato_id=campionato_id)
    )
