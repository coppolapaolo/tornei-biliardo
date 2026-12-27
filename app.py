# app.py - Clean application factory pattern
from flask import (
    Flask,
    abort,
    has_request_context,
    render_template,
    request,
    session,
    jsonify,
    redirect,
    url_for,
)
from flask_babel import Babel, gettext as _
from flask_login import LoginManager, current_user
import os
import logging
from dotenv import load_dotenv

load_dotenv(".envrc")  # Load environment variables from .env file

# Import configurazioni e modelli (after load_dotenv so env vars are populated)
from config import config  # noqa: E402
from models import db, User  # noqa: E402
from utils import create_admin_if_not_exists, UserPermissions  # noqa: E402
from utils.database_utils import get_database_stats, get_quick_login_users  # noqa: E402
from models.gamification.ui_helpers import GamificationUIHelper  # noqa: E402

from utils.status_ui import register_status_filters  # noqa: E402

from sqlalchemy.orm import Session as SASession  # noqa: E402
from models.soft_delete import register_soft_delete_filters  # noqa: E402


def glitchtip_before_send(event, hint):
    """Filtra gli eventi prima dell'invio a GlitchTip.

    Scarta `OSError: write error`: lo solleva uwsgi quando il client chiude
    la connessione prima che la risposta sia scritta (tipico della prima
    richiesta dopo un reload della web app). È rumore benigno che
    consumerebbe la quota GlitchTip Free (1000 eventi/mese).

    L'errore arriva per due canali distinti: come eccezione (hint con
    `exc_info`) e come record di log catturato dalla logging integration
    (evento message-only, senza `exc_info` — issue GlitchTip 5295144).
    Vanno scartati entrambi.
    """
    exc_info = hint.get("exc_info")
    if exc_info:
        exc = exc_info[1]
        if isinstance(exc, OSError) and "write error" in str(exc):
            return None
    logentry = event.get("logentry") or {}
    message = logentry.get("message") or event.get("message") or ""
    if "OSError: write error" in message:
        return None
    return event


def _inside_uwsgi() -> bool:
    """Il processo vede il modulo `uwsgi`? Solo informativo, nella riga diagnostica.

    Era la condizione della #427, e in produzione non ha fatto scattare nulla:
    riportarne l'esito dice se era lei a sbagliare.
    """
    import importlib.util
    import sys

    if "uwsgi" in sys.modules:
        return True
    try:
        return importlib.util.find_spec("uwsgi") is not None
    except (ImportError, ValueError):
        return False


def configure_production_logging(
    config_name: str, *, da_script: bool = False, fase: str = "avvio"
) -> bool:
    """Riporta a WARNING il logging del server web di produzione.

    Nell'error log di PythonAnywhere comparivano i `logger.info` del progetto,
    ma nel repo nessuno li alza nel percorso della web app e in locale
    `create_app("production")` lascia il root a WARNING: il livello lo abbassa
    qualcosa fuori dal codice. Prima di correggerlo si scrive una riga con ciò
    che si è trovato, così l'error log dice chi era stato.

    Esclusi gli script: passano da `scripts/prod_env.bootstrap_and_create_app`,
    che lo dice con `da_script`, e fanno `basicConfig(level=INFO)` apposta per
    il loro resoconto, dry-run compresi. La #427 li distingueva guardando se il
    processo girava dentro uWSGI; in produzione non ha fatto nulla, e quel
    rilevamento resta solo come informazione nella riga.

    Restituisce True se la regola vale per quest'app: `create_app` allora
    ripete il controllo alla prima richiesta, per il caso in cui il livello
    scenda dopo l'avvio.
    """
    if config_name != "production" or da_script:
        return False

    root = logging.getLogger()
    sotto_warning = sorted(
        name
        for name, logger in logging.root.manager.loggerDict.items()
        if isinstance(logger, logging.Logger)
        and logging.NOTSET < logger.level < logging.WARNING
    )
    if root.getEffectiveLevel() >= logging.WARNING and not sotto_warning:
        return True

    root.warning(
        "Logging del server web a %s alla fase «%s», handler %r, logger sotto "
        "WARNING %r, uWSGI rilevato: %s — riportato a WARNING",
        logging.getLevelName(root.level),
        fase,
        [
            (
                type(h).__name__,
                getattr(h.formatter, "_fmt", None),
                logging.getLevelName(h.level),
            )
            for h in root.handlers
        ],
        sotto_warning,
        _inside_uwsgi(),
    )
    root.setLevel(logging.WARNING)
    for name in sotto_warning:
        logging.getLogger(name).setLevel(logging.NOTSET)
    return True


def registra_controllo_logging_alla_prima_richiesta(app) -> None:
    """Ripete `configure_production_logging` alla prima richiesta del processo.

    All'avvio il livello può essere ancora a posto e scendere dopo, quando il
    server web ha finito di caricare l'app. Il controllo gira una volta sola
    per processo: ogni worker uWSGI ha la sua copia di questo stato, quindi
    ciascuno controlla la propria prima richiesta, e poi non costa più nulla.
    """
    stato = {"fatto": False}

    @app.before_request
    def _controlla_logging_alla_prima_richiesta():
        if stato["fatto"]:
            return None
        stato["fatto"] = True
        configure_production_logging("production", fase="prima richiesta")
        return None


def create_app(config_name=None, *, da_script: bool = False):
    """Factory per creare l'app Flask.

    `da_script` lo passa `scripts/prod_env.bootstrap_and_create_app`: un'app
    creata da uno script non tocca il livello di log, che lo script ha alzato
    a INFO per il proprio resoconto.
    """

    # Determina configurazione
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    # Crea app Flask
    app = Flask(__name__)
    config_class = config[config_name]
    app.config.from_object(config_class)
    # Le impostazioni che vengono dall'ambiente si rileggono **adesso**, non
    # all'import di `config`: gli script da console e gli scheduled task
    # popolano `os.environ` dal file WSGI poco prima di arrivare qui, e con i
    # soli attributi di classe leggerebbero la fotografia scattata all'import
    # — cioè un ambiente vuoto. Vedi la docstring di `Config`.
    app.config.update(config_class.environment_settings())

    # Validate critical config in production
    if config_name == "production":
        if not app.config.get("SECRET_KEY"):
            raise RuntimeError("SECRET_KEY env var must be set in production")

    # GlitchTip/Sentry error tracking
    dsn = app.config.get("GLITCHTIP_DSN")
    if dsn:
        import sentry_sdk
        from sentry_sdk.integrations.flask import FlaskIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

        sentry_sdk.init(
            dsn=dsn,
            # Integrazioni dichiarate a mano, auto-discovery spenta: di suo
            # sentry importa ~40 moduli di integrazione per scoprire quali
            # pacchetti siano installati. Su PythonAnywhere quel giro tocca
            # anche i pacchetti di sistema, e pymongo trascina un pyOpenSSL
            # incompatibile con la cryptography installata: da console (dove
            # quei pacchetti sono visibili) create_app moriva su
            # `AttributeError: module 'lib' has no attribute
            # 'X509_V_FLAG_NOTIFY_POLICY'`. Qui servono solo queste due, che
            # erano già le uniche ad attivarsi davvero.
            integrations=[FlaskIntegration(), SqlalchemyIntegration()],
            auto_enabling_integrations=False,
            # Solo error event: le transaction di performance consumano la
            # quota GlitchTip Free (1000 eventi/mese) in poche ore.
            traces_sample_rate=0.0,
            # Niente sessioni (release health): GlitchTip non le implementa
            # (issue #206 del backend, che consiglia proprio questa opzione),
            # e ogni richiesta servita diventava una busta verso /envelope/
            # che non portava niente.
            auto_session_tracking=False,
            # Niente dati delle persone verso un servizio esterno: variabili
            # locali dei frame e corpo della richiesta portavano nomi, email e
            # hash. Spenti e non filtrati per nome: un elenco di campi vietati
            # invecchia al primo campo nuovo. Restano URL, traccia e
            # istruzione SQL; i valori che SQLAlchemy mette nel messaggio li
            # toglie `ProductionConfig.SQLALCHEMY_ENGINE_OPTIONS`.
            include_local_variables=False,
            max_request_body_size="never",
            environment=config_name,
            before_send=glitchtip_before_send,
        )

    # Configura logging per debug
    if config_name == "development":
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )
        # Abilita logging per i nostri moduli
        logging.getLogger("models.match.table_assignment_service").setLevel(
            logging.INFO
        )
        logging.getLogger("routes.admin.match").setLevel(logging.INFO)
    if configure_production_logging(config_name, da_script=da_script):
        registra_controllo_logging_alla_prima_richiesta(app)

    # Inizializza estensioni
    db.init_app(app)
    from models.base import mail

    if mail:
        mail.init_app(app)

    # CSRF protection
    from flask_wtf.csrf import CSRFProtect, CSRFError

    csrf = CSRFProtect(app)

    @app.before_request
    def verifica_origine_richiesta():
        """Rifiuta i POST che dichiarano di venire da un altro sito.

        Prende il posto del controllo sul `Referer` di Flask-WTF, spento in
        `config.py`: quello pretendeva un header **facoltativo** e rispondeva
        400 a chi non lo manda (privacy del browser, webview, proxy), login
        compreso. `Origin` invece i browser lo mandano **sempre** su un POST,
        ed è esattamente il caso che il referrer serviva a fermare: un form su
        un sito terzo che spara sul nostro.

        Quando l'header non c'è non si blocca niente: lì la difesa sono il
        token firmato e il cookie `SameSite=Lax`, che su una richiesta
        cross-site non parte nemmeno. Si confronta solo l'host e non lo
        schema: dietro il proxy di PythonAnywhere l'app vede `http` mentre il
        browser dichiara `https`, e un confronto completo rifiuterebbe tutto.
        """
        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
            return None
        if not app.config.get("WTF_CSRF_ENABLED", True):
            return None

        # Le stesse esenzioni che rispetta Flask-WTF: una vista o un
        # blueprint dichiarati `@csrf.exempt` di solito ricevono richieste da
        # fuori (webhook), e questo controllo le rifiuterebbe.
        vista = app.view_functions.get(request.endpoint or "")
        if vista is not None:
            nome = f"{vista.__module__}.{vista.__name__}"
            if nome in getattr(csrf, "_exempt_views", set()):
                return None
        blueprint = app.blueprints.get(request.blueprint or "")
        if blueprint is not None and blueprint in getattr(
            csrf, "_exempt_blueprints", set()
        ):
            return None

        origine = request.headers.get("Origin")
        if not origine or origine == "null":
            return None

        from urllib.parse import urlsplit

        if urlsplit(origine).netloc != request.host:
            app.logger.warning(
                "Origin rifiutata su %s: %r (host %r)",
                request.path,
                origine,
                request.host,
            )
            raise CSRFError("La richiesta non proviene da questo sito.")
        return None

    # Rate limiting
    from utils.rate_limiter import limiter

    limiter.init_app(app)

    register_soft_delete_filters(SASession)
    # Le competizioni di prova e i loro giocatori fittizi si vedono solo da
    # chi le dirige (ADR-058): stesso meccanismo del soft delete.
    from models.prova import register_prova_filters

    register_prova_filters(SASession)

    # Setup Login Manager
    login_manager = LoginManager()
    login_manager.init_app(app)
    setattr(login_manager, "login_view", "auth.login")
    # Senza, chi apre una pagina riservata da anonimo riceve il default di
    # Flask-Login, «Please log in to access this page.», anche nell'app in
    # italiano. Il testo è lazy perché qui non c'è ancora una richiesta, e
    # `localize_callback=str` lo risolve al momento del flash, nella lingua di
    # chi legge: nella sessione finisce una stringa, non l'oggetto lazy, che
    # non si serializzerebbe.
    from flask_babel import lazy_gettext as _l

    setattr(login_manager, "login_message", _l("Accedi per vedere questa pagina."))
    setattr(login_manager, "login_message_category", "info")
    setattr(login_manager, "localize_callback", str)

    # Setup Babel
    def get_locale():
        # 0. Fuori da una richiesta HTTP non c'e' nessun «chi legge»: niente
        #    sessione, niente utente, niente header. Succede negli scheduled
        #    task e negli script da console, che compongono testo tradotto
        #    (notifiche, email) come le route. Senza questa uscita anticipata
        #    il primo `_()` solleva «Working outside of request context» e
        #    l'operazione fallisce per una ragione che non c'entra nulla con
        #    quello che stava facendo.
        if not has_request_context():
            return app.config.get("BABEL_DEFAULT_LOCALE", "it")
        # 1. Try language from session
        if "language" in session:
            return session["language"]
        # 2. Try language from user profile (if logged in)
        if (
            current_user.is_authenticated
            and hasattr(current_user, "language")
            and current_user.language
        ):
            return current_user.language
        # 3. Best match from request headers
        return request.accept_languages.best_match(["it", "en"])

    babel = Babel(app, locale_selector=get_locale)  # noqa: F841

    @login_manager.user_loader
    def load_user(user_id):
        # L'id di sessione non e' piu' il solo `user.id`: porta con se' una
        # impronta della credenziale (`User.get_id()`), e qui la si verifica.
        # Un cambio password rende quindi inservibili tutte le sessioni gia'
        # aperte — che e' cio' che una persona si aspetta quando resetta la
        # password proprio perche' qualcun altro era entrato nel suo account.
        return User.from_session_id(user_id)

    # L'admin fermo da troppo viene scollegato (ADR-063). Registrato qui, prima
    # dell'allowlist e dell'onboarding: i `before_request` girano nell'ordine
    # di registrazione, e un admin appena scollegato deve arrivare al login,
    # non a un 404 dell'allowlist per anonimi.
    from flask_login import user_logged_in as _user_logged_in
    from utils.inattivita_admin import controlla_inattivita_admin, segna_accesso

    app.before_request(controlla_inattivita_admin)

    # Chi ha scelto «Resta collegato» non viene scollegato finché usa l'app:
    # la scadenza del cookie avanza al più una volta al giorno (ADR-064).
    from utils.sessione_duratura import rinnova_sessione_duratura

    app.before_request(rinnova_sessione_duratura)

    @_user_logged_in.connect_via(app)
    def _segna_accesso_admin(sender, user, **extra):
        segna_accesso(user)

    # Context processor per debug info
    @app.context_processor
    def inject_debug():
        """Inietta variabili debug in tutti i template"""
        debug_info = {}
        if app.config.get("DEBUG_MODE", False):
            debug_info = {
                "debug_mode": True,
                "current_user_info": {
                    "id": current_user.id if current_user.is_authenticated else None,
                    "username": (
                        current_user.username
                        if current_user.is_authenticated
                        else "Anonymous"
                    ),
                    "is_admin": (
                        current_user.is_admin
                        if current_user.is_authenticated
                        else False
                    ),
                    # I due gate che decidono cosa si vede dell'area esami
                    # (US-D1): il ruolo concedibile (L1) e l'override della
                    # progressione (L2). Mostrarli qui evita di andare a
                    # indovinare quale dei due sta bloccando la schermata.
                    "is_examiner": (
                        current_user.is_examiner
                        if current_user.is_authenticated
                        else False
                    ),
                    "gamification_override": (
                        bool(current_user.gamification_override)
                        if current_user.is_authenticated
                        else False
                    ),
                },
                "request_endpoint": request.endpoint,
                "request_method": request.method,
                "database_stats": (
                    get_database_stats() if current_user.is_authenticated else {}
                ),
                "quick_login_users": get_quick_login_users(),
            }
        return {"debug_info": debug_info}

    # Context processor per permissions
    @app.context_processor
    def inject_permissions():
        """Inject permission helpers into all Jinja2 templates"""
        # Get unread notifications count for current user
        # Cache in Flask's g object to avoid N+1 queries during request
        unread_count = 0
        if current_user.is_authenticated:
            from flask import g
            from models.notification.models import Notification, NotificationStatus

            # Check if already computed during this request
            if not hasattr(g, "unread_notifications_count"):
                g.unread_notifications_count = Notification.query.filter_by(
                    user_id=current_user.id, status=NotificationStatus.PENDING
                ).count()

            unread_count = g.unread_notifications_count

        return {
            "can_inscribe": UserPermissions.can_inscribe_to_gara(),
            "can_view_profile": UserPermissions.can_view_profile(),
            "show_admin_management": UserPermissions.show_admin_management(),
            "show_director_management": UserPermissions.show_director_management(),
            "is_player": current_user.is_authenticated and current_user.is_player,
            "is_director": current_user.is_authenticated and current_user.is_director,
            "is_admin": current_user.is_authenticated and current_user.is_admin,
            "unread_notifications_count": unread_count,
            "get_locale": get_locale,
            "can_view_ratings": GamificationUIHelper.can_view_ratings(current_user),
        }

    # Context processor per gamification
    @app.context_processor
    def inject_gamification():
        """Inject gamification stats into all templates for navbar badge."""
        stats = None
        if current_user.is_authenticated:
            from flask import g

            if not hasattr(g, "_gamification_progress"):
                try:
                    from models.gamification.level_service import LevelService

                    g._gamification_progress = LevelService.get_level_progress(
                        current_user.id
                    )
                except Exception:
                    g._gamification_progress = None
            stats = (
                {"progress": g._gamification_progress}
                if g._gamification_progress
                else None
            )
        return {"gamification_context": stats}

    # Context processor per enum
    @app.context_processor
    def inject_enums():
        """Inject enums into all Jinja2 templates.

        `Discipline` c'e' per la stessa ragione degli altri due: un template che
        deve nominare una disciplina non deve riscriverne il valore a mano.
        Dal 2026-08 e' l'**unico** vocabolario delle discipline: il parallelo
        non dichiarato che i match individuali salvavano e' stato normalizzato
        nei dati e rimosso dal codice, quindi un elenco di opzioni costruito su
        questo enum combacia con qualunque riga.
        """
        from models.status_enum import (
            ClaimRequestStatus,
            ClassificationSystem,
            Discipline,
            GaraStatus,
            HandicapType,
            MatchStatus,
            ProvaDerivedStatus,
        )
        from models.matchmaking.configuration import (
            BRACKET_STRATEGIES,
            FirstRoundPolicy,
            MatchmakingStrategy,
            OddNumberPolicy,
            minimum_players_for,
        )
        from models.match.break_rules import BreakRule, DEFAULT_START_RULE, StartRule
        from models.challenge.recording import RecordingMode
        from models.dashboard.comandi import ComandoDirezione
        from models.competition.models import WithdrawPolicy

        from models.organizzatore.prima_gara import MINIMO_ISCRITTI_PRIMA_GARA

        return {
            "GaraStatus": GaraStatus,
            # Da quanti iscritti si gioca la prima gara di chi organizza
            # (ADR-089): i testi lo leggono da qui, non lo riscrivono.
            "MINIMO_ISCRITTI_PRIMA_GARA": MINIMO_ISCRITTI_PRIMA_GARA,
            "ClaimRequestStatus": ClaimRequestStatus,
            # Il comando che una gara aspetta dal suo direttore. Non sta in
            # colonna e vive solo dentro una richiesta: e' qui per la stessa
            # ragione degli altri — un template che deve nominarlo non deve
            # riscriverne il valore a mano.
            "ComandoDirezione": ComandoDirezione,
            "MatchStatus": MatchStatus,
            # `Gara.get_real_status()` restituisce sia valori di GaraStatus sia
            # stati *derivati* che non esistono su disco (iscrizioni non ancora
            # aperte, turno finito, campionato concluso). I template li
            # confrontavano a mano: senza l'enum, un refuso e' un ramo che non
            # si apre mai e nessuno che lo dica.
            "ProvaDerivedStatus": ProvaDerivedStatus,
            "Discipline": Discipline,
            # La formula di gara. E' quella di `matchmaking/configuration.py`,
            # e la precisazione conta: esiste un secondo enum con lo stesso
            # nome di classe in `competition/validators.py`, che dice
            # `elimination`/`double_ko` invece di
            # `direct_elimination`/`double_knockout`. In colonna
            # (`Gara.matchmaking_strategy`, `Campionato.campionato_type`) c'e'
            # sempre e solo questo; l'altro vive dietro `_MATCHMAKING_MAP` e
            # non deve arrivare fino a un template.
            "MatchmakingStrategy": MatchmakingStrategy,
            # Le formule dei dispari: il riposo del girone all'italiana ha un
            # nome suo nei moduli (SPECIFICHE.md, nota del 2026-10-11).
            "OddNumberPolicy": OddNumberPolicy,
            # Il primo abbinamento delle gare, proposto anche dal campionato.
            "FirstRoundPolicy": FirstRoundPolicy,
            # Come si registra una prova di un esercizio (ADR-066): il modulo e
            # la pagina dell'allenamento scelgono i comandi da qui.
            "RecordingMode": RecordingMode,
            # La regola della gara sui ritiri: il foglio «Ritiro di …» della
            # pagina del direttore la dice prima di confermare.
            "WithdrawPolicy": WithdrawPolicy,
            # Su cosa si ordina una classifica. E' una scelta **indipendente**
            # dalla formula di gara qui sopra: la classifica generale le
            # confondeva, e mostrava la differenza triangoli sotto l'etichetta
            # "totali" (issue #89, ADR-047).
            "ClassificationSystem": ClassificationSystem,
            # Quali strategie sono "a tabellone". Il JS del configuratore di
            # distanza se lo riscriveva a mano (`['direct_elimination',
            # 'double_knockout']`): due letterali che nessun test vede e che
            # restano indietro in silenzio se l'insieme cambia.
            "bracket_strategies": sorted(BRACKET_STRATEGIES),
            # Minimi di formato per i form a tabellone: il JS li legge da un
            # data attribute invece di riscriverli, cosi' UI e sorteggio non
            # possono divergere sul pavimento del tabellone.
            "bracket_minimum_players": {
                name: minimum_players_for(name) for name in sorted(BRACKET_STRATEGIES)
            },
            # Come si decide chi apre (ADR-056). Sono due domande distinte —
            # come si comincia, e come il tiro di apertura passa da un
            # triangolo al successivo — e i form le pongono come tali. L'ordine
            # di dichiarazione è quello delle tendine.
            "StartRule": StartRule,
            "BreakRule": BreakRule,
            # Quella che i moduli di creazione preselezionano. Letta da qui e
            # non scritta a mano nei template: cambiare il default deve
            # cambiare tutti i moduli insieme.
            "DEFAULT_START_RULE": DEFAULT_START_RULE,
            "HandicapType": HandicapType,
        }

    # Production endpoint allowlist (ADR-028) — pass-through in dev/test.
    from utils.feature_flags import is_endpoint_visible

    @app.before_request
    def enforce_endpoint_allowlist():
        if not is_endpoint_visible(request.endpoint, current_user):
            abort(404)

    # Onboarding obbligatorio (ADR-035): finché non completato, ogni utente
    # autenticato non-admin viene reindirizzato alla pagina dedicata. Attivo in
    # dev/prod, disattivato nei test (config ONBOARDING_ENFORCED). La decisione
    # è in utils.onboarding (funzione pura, testata in isolamento).
    from utils.onboarding import needs_onboarding_redirect, ONBOARDING_ENDPOINT

    @app.before_request
    def enforce_onboarding():
        if not app.config.get("ONBOARDING_ENFORCED", True):
            return None
        if needs_onboarding_redirect(current_user, request.endpoint):
            return redirect(url_for(ONBOARDING_ENDPOINT))

    # Tracciamento attività utente (ADR-036): touch throttled di last_active_at,
    # usato per l'auto-refresh dei segnali-domanda. Skip nei test per non
    # interferire con l'isolamento della suite (commit per-richiesta).
    from utils.activity import touch_user_activity

    @app.before_request
    def track_user_activity():
        if app.config.get("TESTING", False):
            return None
        touch_user_activity(current_user)
        return None

    # La lingua in cui scrivere le notifiche a un utente (ADR-062): chi non ne
    # ha ancora una la riceve dalla prima pagina che apre, dedotta da sessione
    # o browser. Scrive una volta sola per utente, poi il controllo è una
    # lettura di attributo. Skip nei test come il tracciamento qui sopra: la
    # funzione è provata direttamente in `test_lingua_utente.py`.
    from utils.lingua import ricorda_lingua_dedotta

    @app.before_request
    def ricorda_lingua_utente():
        if app.config.get("TESTING", False):
            return None
        ricorda_lingua_dedotta(current_user)
        return None

    # La gara di chi non è ancora garante diventa definitiva da sola, passati
    # i giorni di attesa (ADR-093): niente scheduled task, la prima richiesta
    # dopo la scadenza applica l'ELO. Il controllo è una lettura con indice;
    # scrive solo quando c'è una gara da prendere, e i tre processi web se la
    # contendono con un UPDATE condizionato. Gli statici non lo pagano.
    from models.organizzatore.garanzia import rendi_definitive_se_serve

    @app.before_request
    def rendi_definitive_le_gare_in_attesa():
        if request.endpoint == "static":
            return None
        rendi_definitive_se_serve()
        return None

    @app.context_processor
    def inject_endpoint_visibility():
        def feature_visible(endpoint: str) -> bool:
            return is_endpoint_visible(endpoint, current_user)

        def url_visible(url: str) -> bool:
            """B23: True if the URL maps to an endpoint visible for the current user.

            Used to defensively gate links built from stored URLs (e.g. notification
            action_url) so we don't promote endpoints the user can't reach.
            Returns True for unparseable/external URLs (no false negatives).
            """
            if not url or not url.startswith("/"):
                return True
            try:
                adapter = app.url_map.bind("")
                endpoint, _args = adapter.match(url, method="GET")
                return is_endpoint_visible(endpoint, current_user)
            except Exception:
                return True

        return {"feature_visible": feature_visible, "url_visible": url_visible}

    @app.context_processor
    def inject_grantable_roles():
        """I ruoli concedibili di un utente, per le schermate che li assegnano.

        Globale e non variabile di route perché `_user_info_card.html` lo
        include da più pagine: passarlo da ciascuna vorrebbe dire ricordarsene
        ogni volta, ed è così che il ruolo di istruttore non compariva da
        nessuna parte (emendamento ADR-041 del 20/09). Chi cicla un elenco
        passa `titolari`, altrimenti sarebbe una query per riga.
        """
        from models.user.roles_view import azioni_ruoli

        return {"azioni_ruoli": azioni_ruoli}

    # Filtri Jinja per status
    register_status_filters(app)

    # Register formatting filters
    from utils.jinja import (
        format_distance,
        format_score,
        format_distance_short,
        gara_display_name,
        player_name_with_forfeit,
        trio_config_for_distance,
        etichetta_dispari,
        etichetta_ritiro,
        opzioni_dispari,
    )

    app.jinja_env.filters["format_distance"] = format_distance
    app.jinja_env.filters["format_score"] = format_score
    app.jinja_env.filters["format_distance_short"] = format_distance_short
    app.jinja_env.filters["gara_display_name"] = gara_display_name
    app.jinja_env.filters["player_name_with_forfeit"] = player_name_with_forfeit
    app.jinja_env.filters["trio_config_for_distance"] = trio_config_for_distance
    app.jinja_env.filters["etichetta_dispari"] = etichetta_dispari
    app.jinja_env.filters["etichetta_ritiro"] = etichetta_ritiro
    # Il nome tradotto di un formato di gara, dalla stessa fonte dei menu.
    from models.matchmaking.configuration import etichetta_strategia

    app.jinja_env.filters["nome_formula"] = etichetta_strategia
    # Il formato di un **campionato**: «A piazzamenti» quando ogni serata può
    # avere il suo (ADR-080), altrimenti la formula proposta alle gare.
    from models.campionato.piazzamenti import nome_del_formato

    app.jinja_env.filters["formato_campionato"] = nome_del_formato
    # Le voci dei menu «giocatori dispari»: stessi nomi del filtro qui sopra.
    app.jinja_env.globals["opzioni_dispari"] = opzioni_dispari
    # La formula che una gara di quella strategia tiene davvero: col girone la
    # X con prova proposta dal campionato ripiega sul riposo.
    from models.matchmaking.configuration import odd_policy_for_strategy

    app.jinja_env.globals["odd_policy_for_strategy"] = odd_policy_for_strategy
    # Chi dirige una gara, titolare prima: una lista sola per tutte le pagine.
    from models.competition.direzione import (
        direzione_della_gara,
        puo_gestire_gara,
    )

    app.jinja_env.globals["direzione_della_gara"] = direzione_della_gara
    app.jinja_env.globals["puo_gestire_gara"] = puo_gestire_gara
    # Lo stesso per il primo abbinamento: girone e Random sorteggiano sempre.
    from models.matchmaking.configuration import first_round_policy_for_strategy

    app.jinja_env.globals["first_round_policy_for_strategy"] = (
        first_round_policy_for_strategy
    )

    # I gironi del girone all'italiana (ADR-076): la frase della formula e le
    # voci di «Composizione dei gironi», una sola fonte per moduli e pagine.
    from models.competition.gironi_service import (
        GironiService,
        voci_della_composizione,
    )
    from models.matchmaking.gironi import MASSIMO_DI_GIRONI

    app.jinja_env.globals["frase_gironi"] = GironiService.frase
    app.jinja_env.globals["voci_composizione_gironi"] = voci_della_composizione
    app.jinja_env.globals["massimo_di_gironi"] = MASSIMO_DI_GIRONI
    from models.matchmaking.gironi import nome_del_girone

    app.jinja_env.globals["nome_del_girone"] = nome_del_girone
    # La fase finale dopo i gironi (ADR-081): le voci del modulo e il limite
    # di tempo di ogni turno, con la sua precedenza.
    from models.match.tempo import limite_del_turno
    from models.matchmaking.fase_finale import (
        DISTANZA_MASSIMA,
        MASSIMO_QUALIFICATI_PER_GIRONE,
        DistanzaDellaFase,
        FaseFinale,
        LimiteDellaFaseFinale,
    )

    app.jinja_env.globals["FaseFinale"] = FaseFinale
    app.jinja_env.globals["DistanzaDellaFase"] = DistanzaDellaFase
    app.jinja_env.globals["distanza_massima_fase"] = DISTANZA_MASSIMA
    app.jinja_env.globals["LimiteDellaFaseFinale"] = LimiteDellaFaseFinale
    app.jinja_env.globals["massimo_qualificati_per_girone"] = (
        MASSIMO_QUALIFICATI_PER_GIRONE
    )
    app.jinja_env.globals["limite_del_turno"] = limite_del_turno
    # Le classifiche per girone delle pagine della gara (ADR-076).
    from models.classification.gironi_in_pagina import (
        girone_della_riga,
        gironi_in_pagina,
    )

    # «Sei tu? Riscatta» accanto a un non registrato, e la coda di chi decide
    # (ADR-086). Funzioni e non variabili: le chiamano macro incluse da molte
    # pagine, e calcolare per ogni pagina sarebbe una query per niente.
    from flask_login import current_user as _utente_corrente

    from models.identita.claim_service import ClaimService

    def puo_riscattare(giocatore) -> bool:
        # Le macro importate non vedono i context processor: l'allowlist
        # (ADR-028) si guarda qui, accanto alla regola del riscatto.
        return is_endpoint_visible(
            "main.riscatta_giocatore", _utente_corrente
        ) and ClaimService.puo_proporre_riscatto(_utente_corrente, giocatore)

    app.jinja_env.globals["puo_riscattare"] = puo_riscattare
    app.jinja_env.globals["riscatti_da_decidere"] = (
        lambda: ClaimService.conta_da_decidere(_utente_corrente)
    )
    app.jinja_env.globals["gironi_in_pagina"] = gironi_in_pagina
    app.jinja_env.globals["girone_della_riga"] = girone_della_riga
    # La fase finale dopo i gironi, per le note e le righe (ADR-081): quella
    # che si gioca davvero, e la finale per piazzamento di ognuno.
    from models.competition.fase_finale_service import (
        fase_finale_della_gara,
        finali_dei_giocatori,
    )

    app.jinja_env.globals["fase_finale_della_gara"] = fase_finale_della_gara
    app.jinja_env.globals["finali_della_gara"] = finali_dei_giocatori
    # La posizione da mostrare: il pari merito sta sulla più alta, anche
    # quando a separare due giocatori è solo il sorteggio (2026-10-11).
    from models.classification.models import (
        posizione_mostrata,
        posizione_mostrata_prima,
    )

    app.jinja_env.globals["posizione_mostrata"] = posizione_mostrata
    app.jinja_env.globals["posizione_mostrata_prima"] = posizione_mostrata_prima
    # Come una gara entra nel campionato (ADR-080): a piazzamenti, o
    # sommando i totali; e il sistema che il campionato dà alle sue gare.
    from models.campionato.piazzamenti import (
        e_a_piazzamenti,
        sistema_delle_gare,
        strategie_per_sistema,
    )

    app.jinja_env.globals["campionato_a_piazzamenti"] = e_a_piazzamenti
    app.jinja_env.globals["sistema_delle_gare"] = sistema_delle_gare
    app.jinja_env.globals["strategie_per_sistema"] = strategie_per_sistema

    # Register image path template functions
    from utils.image_paths import challenge_image_url, challenge_image_filename

    app.jinja_env.globals["challenge_image_url"] = challenge_image_url
    app.jinja_env.globals["challenge_image_filename"] = challenge_image_filename

    # La storia delle modifiche (ADR-075): nomi dei campi e valori in parole,
    # nella lingua di chi legge.
    from models.storia.etichette import etichetta as etichetta_storia
    from models.storia.etichette import valore as valore_storia

    app.jinja_env.globals["etichetta_storia"] = etichetta_storia
    app.jinja_env.globals["valore_storia"] = valore_storia

    # Le catene degli spareggi (ADR-078): fin dove arriva lo spareggio SSR di
    # una gara, e la frase del regolamento di una catena.
    from models.competition.spareggio_service import SpareggioService
    from models.storia.regolamento import frase_della_catena

    app.jinja_env.globals["ssr_fino_al"] = SpareggioService.ssr_fino_al
    app.jinja_env.globals["frase_spareggi"] = frase_della_catena
    from models.classification.editor_catena import (
        editor_del_campionato,
        editor_della_gara,
    )

    app.jinja_env.globals["editor_catena_gara"] = editor_della_gara
    app.jinja_env.globals["editor_catena_campionato"] = editor_del_campionato

    # La classifica a punti (ADR-078, emendamento): i punti di una gara o
    # quelli che il campionato propone, e la frase del regolamento.
    from models.classification.punti import (
        PUNTI_DEFAULT,
        descrivi_punti,
        punti_della_gara,
        punti_proposti,
    )

    app.jinja_env.globals["punti_della_gara"] = punti_della_gara
    app.jinja_env.globals["punti_proposti"] = punti_proposti
    app.jinja_env.globals["punti_default"] = PUNTI_DEFAULT
    app.jinja_env.globals["descrivi_punti"] = descrivi_punti

    # Il listino delle quote per categoria (ADR-079): voci e gruppi per quota
    # di una gara o di un campionato, e la quota senza decimali inutili.
    from models.categoria.listino import (
        formatta_quota,
        gruppi_di,
        importo_quota,
        listino_di,
    )

    app.jinja_env.globals["listino_quote"] = gruppi_di
    app.jinja_env.globals["listino_voci"] = listino_di
    app.jinja_env.globals["formatta_quota"] = formatta_quota
    # «30 €» / «€30»: l'unica forma di una quota mostrata in pagina.
    app.jinja_env.filters["quota"] = importo_quota

    # I preset del direttore (ADR-082): il selettore «Parti da un preset».
    from models.preset.service import preset_dell_utente

    app.jinja_env.globals["preset_dell_utente"] = preset_dell_utente

    # Le correzioni a gare finite: il peso di prima barrato e la riga di
    # ricalcolo sopra la classifica (ADR-075).
    from models.storia.ricalcolo import ricalcoli_del_campionato

    app.jinja_env.globals["ricalcoli_del_campionato"] = ricalcoli_del_campionato

    # Righe del form "punti per posizione" (US-17): soglia, etichetta della
    # banda e valore configurato. Una funzione sola invece di due variabili di
    # contesto da tenere allineate in ogni route che mostra il blocco.
    from models.classification.position_points import form_rows as position_points_rows

    app.jinja_env.globals["position_points_rows"] = position_points_rows

    # Quale Elo sta accanto a un giocatore in una partita: competitivo per le
    # gare, globale per le sfide individuali, e niente se l'interessato l'ha
    # spento nella privacy.
    from utils.elo_visibility import register_elo_visibility

    register_elo_visibility(app)

    # Registra blueprints
    from routes import register_blueprints

    register_blueprints(app)

    # Register gamification event handlers
    # This imports the module which auto-registers handlers with EventBus
    from models.gamification import (  # noqa: F401, F811
        event_handlers as _gamification_eh,
    )

    # Register rating event handlers
    from models.rating import event_handlers as _rating_eh  # noqa: F401, F811

    # Register gamification notification handlers
    # Creates notifications for level ups, achievements, streaks, quests
    from models.gamification import notification_handlers  # noqa: F401

    # Register demand-signal handlers (ADR-036): consume signals on gara created
    from models.demand import event_handlers as _demand_eh  # noqa: F401, F811

    # Register SSE bridge - routes domain events to SSE for real-time updates
    from routes import sse_bridge  # noqa: F401

    # Register gamification frontend bridge - pipes events to flash messages for UI
    from models.gamification import frontend_bridge  # noqa: F401

    # Inizializzazione database per applicazione normale (non testing)
    if not app.config.get("TESTING", False):
        with app.app_context():
            db.create_all()
            create_admin_if_not_exists()
            # Seed gamification achievements (idempotent)
            from models.gamification.achievement_seeds import seed_achievements

            created, skipped = seed_achievements(db.session)
            if created > 0:
                app.logger.info(f"Gamification: seeded {created} achievements")
            # Seed quest personali della settimana corrente (idempotente).
            # L'avvio dell'app si ripete ~quotidianamente: ogni nuova settimana
            # ISO ottiene così le proprie quest, senza scheduler.
            from models.gamification.quest_seeds import seed_weekly_quests

            quests_created = seed_weekly_quests(db.session)
            if quests_created > 0:
                app.logger.info(f"Gamification: seeded {quests_created} weekly quests")

    # Domini necessari a Google Analytics 4. Aggiunti alla CSP solo quando il
    # tracking e' effettivamente configurato: una policy piu' larga del
    # necessario e' superficie di attacco gratuita.
    # Senza questi domini il browser blocca gtag.js e le chiamate di raccolta,
    # e GA resta a zero visite senza alcun errore visibile lato server.
    _GA_SCRIPT_SRC = "https://www.googletagmanager.com"
    _GA_IMG_SRC = "https://www.googletagmanager.com https://*.google-analytics.com"
    _GA_CONNECT_SRC = (
        "https://*.google-analytics.com "
        "https://*.analytics.google.com "
        "https://*.googletagmanager.com"
    )

    from utils.mappa import ORIGINE_TESSERE

    # Security headers
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"

        ga_enabled = bool(app.config.get("GA_MEASUREMENT_ID"))
        script_src = "'self' 'unsafe-inline' cdn.jsdelivr.net code.jquery.com"
        # Le tessere della mappa della zona (ADR-092): solo immagini, solo da
        # OpenStreetMap. Leaflet lo serviamo noi, quindi script-src non cambia.
        img_src = f"'self' data: {ORIGINE_TESSERE}"
        connect_src = "'self'"
        if ga_enabled:
            script_src += f" {_GA_SCRIPT_SRC}"
            img_src += f" {_GA_IMG_SRC}"
            connect_src += f" {_GA_CONNECT_SRC}"

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src {script_src}; "
            "style-src 'self' 'unsafe-inline' cdn.jsdelivr.net cdnjs.cloudflare.com "
            "fonts.googleapis.com; "
            "font-src cdnjs.cloudflare.com cdn.jsdelivr.net fonts.gstatic.com; "
            f"img-src {img_src}; "
            f"connect-src {connect_src}"
        )
        if not app.debug:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    # Cache lunga SOLO sugli asset che portano un cache-buster nell'URL: sono
    # CSS e JS, referenziati in base.html come `?v=ASSET_VERSION`. Modificarli
    # cambia l'URL, quindi la cache si invalida da se e un anno e' sicuro.
    #
    # Il resto di /static/ resta sul default conservativo di Flask. `img/` e
    # `uploads/` sono referenziati a percorso fisso (es. /static/img/chalk1.png
    # da gamification.js): con una cache lunga un aggiornamento non
    # raggiungerebbe piu i browser, e non ci sarebbe modo di forzarlo.
    #
    # E una whitelist e non una blacklist di proposito: una cartella nuova
    # sotto static/ e al sicuro per default, invece di ereditare in silenzio
    # una cache che non le si addice.
    @app.after_request
    def set_static_cache_policy(response):
        if request.path.startswith(("/static/css/", "/static/js/")):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

    # ── Traccia degli accessi ────────────────────────────────────────────
    # Agganciata ai segnali di Flask-Login e non alle route: `login_user()` e'
    # chiamata da tre punti (login, quick-login di sviluppo, cancellazione
    # account) e il quarto non se lo ricorderebbe nessuno.
    from flask_login import user_logged_in, user_logged_out
    from models.user.session_service import UserSessionService

    @user_logged_in.connect_via(app)
    def _apri_accesso(sender, user, **extra):
        try:
            UserSessionService.apri(user.id, request.headers.get("User-Agent"))
        except Exception:
            # Un login che fallisce e' una porta chiusa; una statistica persa
            # non e' niente. La stessa scelta gia' fatta per il fuso orario.
            app.logger.warning("Accesso non aperto", exc_info=True)

    @user_logged_out.connect_via(app)
    def _chiudi_accesso(sender, user, **extra):
        try:
            if user is not None and getattr(user, "id", None) is not None:
                UserSessionService.chiudi(user.id)
        except Exception:
            app.logger.warning("Accesso non chiuso", exc_info=True)

    @app.after_request
    def traccia_attivita(response):
        """Segno di vita solo sulle pagine, mai sulle risposte JSON.

        Le schermate che interrogano il server a intervalli regolari
        direbbero «e' ancora qui» di un browser lasciato aperto su un tavolo
        vuoto: la durata media misurerebbe quanto restano aperte le schede,
        non quanto la gente usa il sito. Il filtro sul mimetype tiene fuori
        anche gli asset statici, senza doverne tenere un elenco.
        """
        if response.mimetype == "text/html" and current_user.is_authenticated:
            UserSessionService.registra_attivita(current_user.id)
        return response

    # Quante volte serve l'amministratore: lo chiedono i KPI (ADR-100).
    from models.kpi.interventi import registra_intervento

    @app.after_request
    def conta_gli_interventi(response):
        registra_intervento(
            request.endpoint, request.method, response.status_code, current_user
        )
        return response

    # Health check endpoint
    @app.route("/health")
    def health():
        from sqlalchemy import text

        try:
            db.session.execute(text("SELECT 1"))
            return jsonify(status="healthy", version=app.config["VERSION"]), 200
        except Exception as e:
            # Non esporre str(e) nel JSON: /health è pubblico (probe anonimo) e
            # l'eccezione DB rivelerebbe path file/dettagli driver. Logga lato
            # server, restituisci un messaggio generico.
            app.logger.error(f"Health check failed: {e}")
            return jsonify(status="unhealthy"), 503

    # Custom error pages (CSRFError e' gia' importato con CSRFProtect, sopra)

    @app.errorhandler(CSRFError)
    def csrf_error(e):
        # La pagina dice «sessione scaduta», che è il caso comune ma non
        # l'unico: senza questa riga un CSRF che fallisce per un altro motivo
        # (token assente perché il form non ce l'ha, origine estranea) resta
        # indistinguibile nei log da una sessione davvero scaduta. È così che
        # il 400 al login è rimasto senza spiegazione: nel log c'era solo la
        # pagina servita.
        # Se il browser non ha mandato proprio il cookie di sessione, il
        # problema non è il modulo: sono i cookie bloccati (o una webview che
        # non li tiene). Per quell'utente OGNI invio fallirà identico, e
        # dirgli «ricarica e riprova» è un consiglio che non può funzionare:
        # la pagina deve dirgli dei cookie, o resta chiuso fuori senza capire.
        nome_cookie = app.config.get("SESSION_COOKIE_NAME", "session")
        senza_cookie = nome_cookie not in request.cookies

        app.logger.warning(
            "CSRF fallito su %s %s: %s (referrer=%r, origin=%r, cookie=%s)",
            request.method,
            request.path,
            getattr(e, "description", e),
            request.referrer,
            request.headers.get("Origin"),
            "assente" if senza_cookie else "presente",
        )
        return render_template("errors/400.html", senza_cookie=senza_cookie), 400

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(403)
    def forbidden(e):
        # Senza questo handler un permesso negato mostrava la pagina grezza
        # di Werkzeug: in inglese e fuori dal design. I decoratori in
        # utils/permissions.py fanno abort(403) in parecchi punti.
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        if request.is_json or is_ajax:
            return jsonify({"error": _("Accesso negato")}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(500)
    def internal_error(e):
        db.session.rollback()
        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        if request.is_json or is_ajax:
            return jsonify({"error": "Errore interno del server"}), 500
        return render_template("errors/500.html"), 500

    @app.errorhandler(429)
    def ratelimit_error(e):
        return render_template("errors/429.html"), 429

    from models.exceptions import DomainError, http_status_for_exception

    _TITOLI_DOMINIO = {
        409: lambda: _("Non è il tuo turno"),
        422: lambda: _("Colpo irregolare"),
        503: lambda: _("Riprova fra un momento"),
    }

    @app.errorhandler(DomainError)
    def domain_error(e):
        """Un'eccezione di dominio e' una risposta, non un guasto del server.

        `ConflictError("Iscrizioni chiuse")` che sfugge da una route HTML
        finiva nel gestore del 500: chi aveva premuto «Iscriviti» un minuto
        dopo la chiusura leggeva «Errore interno del server», e l'evento
        arrivava su GlitchTip a consumare quota per un rifiuto previsto
        (TORNEI-BILIARDO-64). Stessa storia per un id inesistente in
        `campionato_detail`, che dava 500 invece di 404 (TORNEI-BILIARDO-5V).

        Le route AJAX questa mappatura ce l'hanno gia' — `safe_json_error`
        passa da `http_status_for_exception`. Qui vale per tutte le altre.
        """
        db.session.rollback()
        status = http_status_for_exception(e)
        messaggio = str(e) or _("Operazione non consentita")

        is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
        if request.is_json or is_ajax:
            return jsonify({"success": False, "error": messaggio}), status

        # 404 e 403 hanno gia' la loro pagina, ed e' quella che gli utenti
        # conoscono: un non-trovato di dominio non deve sembrare diverso da
        # un indirizzo sbagliato.
        if status == 404:
            return render_template("errors/404.html"), 404
        if status == 403:
            return render_template("errors/403.html"), 403

        titolo = _TITOLI_DOMINIO.get(status, lambda: _("Tiro non valido"))()
        return (
            render_template(
                "errors/dominio.html",
                status=status,
                titolo=titolo,
                messaggio=messaggio,
            ),
            status,
        )

    return app


# Application entry point
if __name__ == "__main__":
    app = create_app()
    debug_mode = app.config.get("DEBUG_MODE", False)
    # Porta 5001: la 5000 su macOS è occupata dal ricevitore AirPlay
    # (ControlCenter), che risponde 403 quando il dev server è giù
    app.run(debug=debug_mode, port=int(os.environ.get("PORT", "5001")))
