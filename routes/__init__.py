# routes/__init__.py - Inizializzazione package routes
def register_blueprints(app):
    """Registra tutti i blueprint dell'applicazione"""

    # Import dei blueprint core
    from .main import main_bp
    from .auth import auth_bp
    from .admin import admin_bp
    from .player import player_bp
    from .dashboard import dashboard_bp
    from .i18n import i18n_bp
    from .onboarding import onboarding_bp
    from .demand import demand_bp
    from .zona import zona_bp
    from .help import help_bp
    from .role_grant import role_grant_bp
    from .feedback import feedback_bp

    # Il riscatto dei non registrati (ADR-086) aggiunge la sua pagina pubblica
    # a `main_bp`: va importato prima che `main_bp` sia registrato.
    from .riscatto import riscatto_bp

    # Import dei blueprint extended domains (Phase 3)
    from .challenge import challenge_bp
    from .exam import exam_bp
    from .sheet import sheet_bp
    from .istruttore import istruttore_bp
    from .individual_match import individual_match_bp

    # Import gamification blueprint (Phase 4)
    from .gamification import gamification_bp

    # Import SSE blueprint for real-time updates
    from .sse import sse_bp

    # Registrazione blueprints core
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(player_bp, url_prefix="/player")
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(i18n_bp)
    app.register_blueprint(onboarding_bp)
    app.register_blueprint(demand_bp, url_prefix="/demand")
    # Zona e posizione (ADR-088): aperta anche a chi non è registrato.
    app.register_blueprint(zona_bp, url_prefix="/zona")
    # Il prefisso /aiuto lo dichiara il blueprint stesso.
    app.register_blueprint(help_bp)
    # Ruoli concedibili (ADR-041): prefix /roles, non /admin — le richieste
    # le processano anche i titolari non-admin.
    app.register_blueprint(role_grant_bp)
    # Segnalazioni (issue #255): il prefisso /segnalazioni lo dichiara il
    # blueprint. Non sta sotto /admin perché chi segnala è un giocatore.
    app.register_blueprint(feedback_bp)
    app.register_blueprint(riscatto_bp)

    # Registrazione blueprints extended domains
    app.register_blueprint(challenge_bp, url_prefix="/challenges")
    # Esami (ADR-042): un esame è una sequenza di drill, ma vive per conto suo —
    # ha un ciclo di vita, degli esaminatori e degli appuntamenti che il
    # catalogo challenge non ha.
    app.register_blueprint(exam_bp, url_prefix="/exam")
    # Schede di allenamento (ADR-067): il prefisso /schede lo dichiara il
    # blueprint. Non sta sotto /challenges perché una scheda ha sedute, un
    # registro e dei lettori che il catalogo degli esercizi non ha.
    app.register_blueprint(sheet_bp)
    # L'altro lato delle schede (ADR-069, D12): chi le legge, e come ordina i
    # suoi allievi. Un blueprint suo perché queste pagine non appartengono a
    # una scheda — appartengono a un mestiere.
    app.register_blueprint(istruttore_bp)
    app.register_blueprint(individual_match_bp, url_prefix="/match")

    # Registrazione gamification blueprint
    app.register_blueprint(gamification_bp)

    # Registrazione SSE blueprint
    app.register_blueprint(sse_bp)
