"""Production endpoint allowlist (ADR-028).

Deny-by-default visibility matrix mapping Flask endpoints to user roles
allowed to see them in production. In development (DEBUG_MODE=true) this
module is pass-through: every endpoint is visible regardless of role.
Admins always bypass the matrix.

Roles: "anonimo" (not logged in), "player", "director", "examiner".
Admin = bypass.

A user holds a **set** of roles, not one: the primary role ("anonimo" /
"player" / "director") comes from ``user.role``, while "examiner" is an
orthogonal grant (ADR-041) that adds to it. An endpoint is visible when the
user's role set intersects the endpoint's allowed set — a rule that matters
because an examiner who is not also a director would otherwise fall back to
"player" and lose visibility in production.

Endpoint not present in ``ENDPOINT_ROLES`` and not in
``INFRASTRUCTURE_ALLOWLIST`` is visible only to admins. To expose a new
endpoint to non-admins, add an entry here. Visibility is orthogonal to
authorization (the existing decorators @login_required, @admin_required,
etc. still apply once the endpoint is reached).
"""

from __future__ import annotations

from flask import current_app

Role = str  # "anonimo" | "player" | "director" | "examiner"


# ---------------------------------------------------------------------------
# MVP allowlist: starting set covering registration → login → inscription →
# play → profile (for player/director) and gara/campionato creation (for
# director). All non-listed endpoints are admin-only in production.
#
# TODO(ADR-028 Open Items §1): expand this matrix as features mature.
# Each unexpected 404 in prod logs from a legitimate user flow is evidence
# of a missing entry — find the real endpoint name via app.url_map and add
# it here with the right role set. Promote whole feature areas in blocks
# when judged ready. See docs/adr/ADR-028 sezione "Open Items".
# ---------------------------------------------------------------------------

ENDPOINT_ROLES: dict[str, set[Role]] = {
    # === Anonymous-only (not logged in) ===
    "auth.login": {"anonimo"},
    "auth.register": {"anonimo"},
    "auth.forgot_password": {"anonimo"},
    "auth.reset_password": {"anonimo"},
    "auth.verify_email": {"anonimo"},
    # L'attivazione di un non registrato dalla sua email (ADR-086,
    # emendamento del 2026-10-19). Aperta anche a chi è collegato: il link
    # arriva in una casella, e si può aprire dal browser in cui è collegato
    # un altro account. La pagina non tocca la sessione.
    "auth.activate_account": {"anonimo", "player", "director"},
    # Il test dei cookie: serve a chi NON riesce a entrare, quindi anonimo
    # non è opzionale — è il destinatario. Linkato dalla pagina 400.
    "auth.diagnosi_cookie": {"anonimo", "player", "director"},
    "auth.diagnosi_eco": {"anonimo", "player", "director"},
    # === Public (polymorphic: every role sees, template adapts) ===
    "main.index": {"anonimo", "player", "director"},
    "main.public_garas_list": {"anonimo", "player", "director"},
    "main.public_campionatos_list": {"anonimo", "player", "director"},
    "main.storico_gare": {"anonimo", "player", "director"},
    "main.gara_detail_public": {"anonimo", "player", "director"},
    # Link pubblico di iscrizione (issue #61): nasce per essere seguito da
    # chi non ha ancora un account, quindi "anonimo" non è opzionale.
    "main.gara_invite": {"anonimo", "player", "director"},
    # Lo schermo in sala (canvas 3.10) e il suo poll: pubblici come la vetrina,
    # dallo stesso indirizzo. Lo apre un computer della sala senza login.
    "main.schermo_sala": {"anonimo", "player", "director"},
    "sse.poll_sala": {"anonimo", "player", "director"},
    # La vetrina pubblica di un campionato (issue #235, secondo lotto).
    # Aperta agli anonimi per la stessa ragione della gara: lo scraper del
    # social è un client senza cookie, e un 404 qui vuol dire nessuna
    # anteprima — mai, e senza un solo errore nei log.
    "main.campionato_invite": {"anonimo", "player", "director"},
    "main.campionato_detail_public": {"anonimo", "player", "director"},
    # Informativa privacy/cookie: deve essere raggiungibile da chiunque,
    # utenti non registrati inclusi (link nel footer di base.html).
    "main.privacy_policy": {"anonimo", "player", "director"},
    # «Sei tu? Riscatta» (ADR-086): la pagina la apre chi non ha ancora un
    # account — è il suo modo di arrivare a crearne uno. Per un anonimo il POST
    # salva solo l'intenzione e porta al login: la richiesta nasce dopo.
    "main.riscatta_giocatore": {"anonimo", "player", "director"},
    # Le richieste di riscatto: le decide il creatore del giocatore — un
    # direttore, un istruttore, o chi lo era — e le legge chi le ha fatte.
    # Chi può cosa lo decide `ClaimService`, non questa riga.
    "riscatto.richieste": {"player", "director"},
    "riscatto.richiesta": {"player", "director"},
    "riscatto.decidi": {"player", "director"},
    # Il ritiro: chi l'ha chiesta, finché aspetta (emendamento ADR-086).
    "riscatto.ritira": {"player", "director"},
    "riscatto.omonimi": {"player", "director"},
    "admin.competition.gara_detail": {"anonimo", "player", "director"},
    # Tabellone della gara (US-13): sola lettura, e la segue anche chi non ha
    # un account — è la schermata che si condivide durante un torneo.
    "admin.competition.gara_bracket": {"anonimo", "player", "director"},
    "i18n.set_language": {"anonimo", "player", "director"},
    # Mini-sito di aiuto: pubblico per costruzione. Chi deve ancora decidere se
    # registrarsi è il primo destinatario della guida, quindi tenerla dietro il
    # login la renderebbe inutile proprio a chi serve di più.
    "help.index": {"anonimo", "player", "director"},
    "help.section": {"anonimo", "player", "director"},
    "help.page": {"anonimo", "player", "director"},
    "help.search": {"anonimo", "player", "director"},
    # Catalogo dei micro-aiuti: materiale di lavoro per chi scrive la guida.
    # `set()` esplicito = admin-only e deciso, non dimenticato.
    "help.hints_index": set(),
    # API per schermata: la chiama `static/js/help-hints.js` (modalità aiuto,
    # ADR-058) da qualunque pagina, con gli stessi ruoli del mini-sito.
    "help.screen_api": {"anonimo", "player", "director"},
    # === Logged-in (player or director) ===
    "auth.logout": {"player", "director"},
    # Il browser comunica il fuso di chi legge (ADR-043). Lo chiama il guscio da
    # ogni pagina, quindi deve essere raggiungibile da chiunque sia loggato:
    # senza, in produzione ogni utente non-admin resterebbe sul fuso dedotto al
    # login e chi si sposta non si aggiornerebbe mai.
    "auth.sync_timezone": {"player", "director"},
    "dashboard.dashboard": {"player", "director"},
    # Onboarding obbligatorio (ADR-035): reachable by ogni utente loggato.
    "onboarding.onboarding": {"player", "director"},
    # Zona e posizione (ADR-088): la ricerca delle città, la città più vicina
    # alla posizione e la scelta della zona servono alla home pubblica «vicino
    # a te» prima di qualunque accesso, e al campo città dell'onboarding e del
    # profilo. "anonimo" non è opzionale.
    "zona.cerca_citta": {"anonimo", "player", "director"},
    "zona.citta_vicina": {"anonimo", "player", "director"},
    "zona.scegli_zona": {"anonimo", "player", "director"},
    # «Vorrei una gara qui» sulla home pubblica (ADR-092): l'anonimo viene
    # mandato ad accedere, e la richiesta parte al login.
    "zona.vorrei_una_gara": {"anonimo", "player", "director"},
    # Segnale-domanda → director (ADR-036): maturity-gated, admin/director-only
    # in prod nel beta; promozione ai player col maturity-gate quando validato.
    "demand.create_signal": {"director"},
    "demand.refresh_signal": {"director"},
    # Player-side dashboard at /player/ (the "back to dashboard" target from
    # several profile/list pages — also reached by the dashboard router).
    "player.dashboard": {"player", "director"},
    # API del riquadro "Gare vicine a te", incluso senza condizioni dentro la
    # dashboard qui sopra (`_player_dashboard_content.html`). Era assente dalla
    # matrice, quindi admin-only: la fetch prendeva 404, il `.catch` spegneva
    # il "Caricamento…" e la sezione (che parte con display:none) non compariva
    # mai. Una funzione morta senza un errore a schermo — chi vede il riquadro
    # deve vederne l'API.
    "player.api_nearby_gare": {"player", "director"},
    # Profile
    "player.profile": {"player", "director"},
    # Anche per chi non ha un account (issue #302): che cosa vede lo decide la
    # persona, campo per campo (ADR-121).
    "player.view_profile": {"anonimo", "player", "director"},
    # «Segnala» su sale, gare, esercizi e nomi (ADR-109). Anche senza account:
    # è l'unica strada per dire «È illegale». L'elenco resta all'amministratore.
    "segnala.modulo": {"anonimo", "player", "director"},
    "segnala.invia": {"anonimo", "player", "director"},
    "segnala.avviso": {"player", "director"},
    "segnala.a_posto": {"player", "director"},
    "segnala.nome_nuovo": {"player", "director"},
    # Il giudizio dopo la gara (ADR-091): chi ha giocato una gara conclusa.
    # Il permesso vero (ha giocato, non dirige, gara non di prova) lo
    # verifica il servizio; un direttore puo' giudicare le gare altrui.
    "player.giudizio_gara": {"player", "director"},
    "player.giudica_gara": {"player", "director"},
    "player.segnala_gara_non_giocata": {"player", "director"},
    "player.edit_profile": {"player", "director"},
    "player.change_password": {"player", "director"},
    # «I tuoi ruoli» (ADR-069): è la pagina da cui si chiede di diventare
    # istruttore o esaminatore, quindi la vede chi quei ruoli non ce li ha.
    "player.roles": {"player", "director"},
    "player.save_organization": {"player", "director"},
    # I percorsi di scoperta: ognuno vede e regola i suoi (ADR-107).
    "player.percorsi": {"player", "director"},
    # Le statistiche personali (ADR-111): ognuno vede solo le proprie.
    "player.statistiche": {"player", "director"},
    "player.nascondi_percorso": {"player", "director"},
    "player.riprendi_percorso": {"player", "director"},
    "player.request_verification_email": {"player", "director"},
    # Solo i player possono richiedere la promozione a director (il form è
    # mostrato unicamente a current_user.role == 'player'). Senza questa
    # entry il POST era admin-only in prod → 404 per il player (ADR-028).
    "player.request_director": {"player"},
    "player.delete_account": {"player", "director"},
    # === Sale biliardo: directory pubblica, non amministrazione ===
    # `venues_list` e `venue_detail` stanno nel blueprint `admin.venue` per
    # ragioni storiche, ma sono `@login_required` e basta: servono due viste
    # diverse a seconda del ruolo (`player/venues.html` a chi gioca, la scheda
    # completa con statistiche e gestore a chi amministra). PRODUCTION_INVENTORY
    # le dava per «sempre visibili agli utenti autenticati».
    #
    # Non erano mai state classificate, quindi per deny-by-default sono state
    # admin-only in produzione **da sempre**: la voce «Sale Biliardo» spariva
    # dal menu (base.html la gatta con feature_visible) e chi arrivava per URL
    # prendeva 404. Stessa dinamica del catalogo esercizi (#114) e delle gare
    # vicine (#129): il nome del blueprint diceva "admin", il decoratore no.
    #
    # Il resto del blueprint (create/delete/toggle e la coda delle richieste)
    # resta fuori dalla matrice, cioè admin-only: lì il
    # decoratore è `@admin_required` e la matrice non deve contraddirlo.
    "admin.venue.venues_list": {"player", "director"},
    "admin.venue.venue_detail": {"player", "director"},
    # Un gestore di sala è quasi sempre un player: `@venue_manager_required`
    # non implica `role=director`, tanto meno admin. Senza queste tre voci il
    # pulsante «Gestisci» sulla scheda della sala portava a 404 proprio a chi
    # quella sala la gestisce. L'autorizzazione vera resta nel decoratore —
    # qui si dice solo che l'endpoint esiste, in produzione.
    "admin.venue.edit_venue": {"player", "director"},
    "admin.venue.come_va": {"player", "director"},
    "admin.venue.update_table_numbers": {"player", "director"},
    "admin.venue.upload_photo": {"player", "director"},
    # Il gestore risponde a chi chiede la sua sala, e può lasciarla (ADR-102).
    "admin.venue.process_venue_manager_request": {"player", "director"},
    "admin.venue.revoke_venue_manager": {"player", "director"},
    # Chiedere di gestire una sala, e seguire la richiesta: il form parte dalla
    # scheda della sala, quindi condivide lo stesso destino.
    "player.request_venue_manager": {"player", "director"},
    "player.cancel_venue_manager_request": {"player", "director"},
    "player.my_venue_requests": {"player", "director"},
    # Notifications
    "player.notifications": {"player", "director"},
    "player.mark_notification_read": {"player", "director"},
    "player.mark_all_notifications_read": {"player", "director"},
    "player.delete_selected_notifications": {"player", "director"},
    "player.update_auto_delete": {"player", "director"},
    # Avvisi sul telefono (ADR-114)
    "player.avvisi": {"player", "director"},
    "player.scegli_avviso": {"player", "director"},
    "player.registra_dispositivo": {"player", "director"},
    "player.dimentica_dispositivo": {"player", "director"},
    "player.prova_avviso": {"player", "director"},
    "player.apri_notifica": {"player", "director"},
    # Privacy controls (hide/show personal history items + privacy_settings page)
    "player.amici": {"player", "director"},
    "player.chiedi_amicizia": {"player", "director"},
    "player.accetta_amicizia": {"player", "director"},
    "player.rifiuta_amicizia": {"player", "director"},
    "player.togli_amico": {"player", "director"},
    "player.privacy_settings": {"player", "director"},
    # I propri dati: l'archivio completo si chiede dalla privacy, il CSV dallo
    # storico. Ognuno scarica solo i suoi: lo controllano le route.
    "player.request_gdpr_export": {"player", "director"},
    "player.download_gdpr_export": {"player", "director"},
    "player.export_profile_csv": {"player", "director"},
    "player.hide_match": {"player", "director"},
    "player.show_match": {"player", "director"},
    "player.hide_inscription": {"player", "director"},
    "player.show_inscription": {"player", "director"},
    "player.hide_campionato": {"player", "director"},
    "player.show_campionato": {"player", "director"},
    # Inscriptions and play (a director can also play in someone else's gara).
    # main.public_*_list lists gare; player.gara_detail shows a gara from the
    # player's perspective (with inscription/unsubscribe controls); the
    # polymorphic admin.competition.gara_detail above shows the same gara
    # with admin/director management UI.
    "player.history": {"player", "director"},
    # Cancellare dallo storico una prova inserita per sbaglio: chi vede lo
    # storico deve poterlo correggere, altrimenti il pulsante c'e' e risponde
    # 404 solo agli utenti veri.
    "player.delete_drill_attempt": {"player", "director"},
    # Gli esercizi «fra i turni» di una gara: la dashboard («Esercizi attivi»)
    # e la pagina partita mandano qui i giocatori. Il blueprint ``challenge``
    # era gia' stato aperto; queste due stanno sotto ``player.`` ed erano
    # rimaste fuori, quindi il link c'era e rispondeva 404 solo in produzione.
    "player.challenge_detail": {"player", "director"},
    "player.record_challenge_attempt": {"player", "director"},
    "player.gara_detail": {"player", "director"},
    "player.inscribe_to_gara": {"player", "director"},
    "player.unsubscribe_from_gara": {"player", "director"},
    # Match scoring (player side, for matches the user is playing)
    "player.add_rack_simplified": {"player", "director"},
    "player.remove_rack_simplified": {"player", "director"},
    # Acchito e runout sul segnapunti da tavolo (ADR-056): stessa platea di
    # chi segna il triangolo, perché sono lo stesso gesto al tavolo.
    "player.register_lag": {"player", "director"},
    # Limite di tempo (ADR-077): il conto alla rovescia lo avviano i giocatori
    # della partita dal segnapunti, o chi dirige dalla card.
    "player.avvia_partita": {"player", "director"},
    "player.toggle_run_out": {"player", "director"},
    "player.confirm_match_result": {"player", "director"},
    "player.reject_match_result": {"player", "director"},
    "player.forfeit_match": {"player", "director"},
    "player.add_trio_rack": {"player", "director"},
    "player.remove_trio_rack": {"player", "director"},
    "player.confirm_trio_result": {"player", "director"},
    "player.forfeit_trio": {"player", "director"},
    # Playoff invitation: confirm/decline participation (bug 15)
    "player.playoff_invitation": {"player", "director"},
    "player.playoff_confirm": {"player", "director"},
    "player.playoff_decline": {"player", "director"},
    # === Director only: campionato/gara creation and management ===
    "admin.campionato.create_campionato": {"director"},
    "admin.campionato.edit_campionato": {"director"},
    # A quali gare applicare i valori nuovi del campionato (ADR-075).
    "admin.campionato.proposta_gare": {"director"},
    "admin.campionato.campionato_detail": {"director"},
    "admin.campionato.wizard_start": {"director"},
    "admin.campionato.wizard_create": {"director"},
    "admin.campionato.wizard_step2": {"director"},
    "admin.campionato.wizard_cancel": {"director"},
    # Ciclo di vita del campionato. Erano assenti dalla matrice, quindi
    # admin-only in produzione: il director vedeva i pulsanti (i template non
    # li gating-avano) ma il POST rispondeva 404 — sintomo segnalato come
    # "Passa alla fase playoff → 404 su /admin/campionato/<id>/terminate"
    # (issue #59). L'autorizzazione vera resta @campionato_manager_required.
    "admin.campionato.terminate_campionato": {"director"},
    "admin.campionato.delete_campionato": {"director"},
    "admin.campionato.toggle_campionato_active": {"director"},
    "admin.campionato.add_director": {"director"},
    "admin.campionato.remove_director": {"director"},
    # Fase playoff: è il seguito diretto di terminate_campionato, quindi va
    # promossa nello stesso blocco (ADR-028, "promote whole feature areas").
    "admin.campionato.start_playoff": {"director"},
    # Data dei playoff e scadenza degli inviti, spostabili fino all'avvio.
    "admin.campionato.playoff_calendario": {"director"},
    "admin.campionato.create_playoff_gara": {"director"},
    "admin.campionato.update_playoff_min": {"director"},
    "admin.campionato.playoff_proposta_finale": {"director"},
    "admin.campionato.playoff_proposta_inviti": {"director"},
    "admin.competition.invia_avviso_modifiche": {"director"},
    # Il Regolamento di gara (ADR-075): pubblico, come la pagina della gara.
    "main.regolamento_gara": {"anonimo", "player", "director"},
    # Il registro dei risultati (ADR-103): chi ha cambiato cosa, per tutti.
    "main.registro_gara": {"anonimo", "player", "director"},
    "main.regolamento_campionato": {"anonimo", "player", "director"},
    "admin.competition.riconferma_per_conto": {"director"},
    "admin.campionato.playoff_riconferma_per_conto": {"director"},
    "player.riconferma_iscrizione": {"player", "director"},
    "player.playoff_riconferma": {"player", "director"},
    "admin.campionato.playoff_add_config": {"director"},
    "admin.campionato.playoff_edit_config": {"director"},
    "admin.campionato.playoff_deactivate_config": {"director"},
    "admin.campionato.playoff_add_player": {"director"},
    # Il direttore registra la risposta che il qualificato gli ha dato a voce,
    # e decide come il playoff entra nella classifica finale.
    "admin.campionato.playoff_respond_for_player": {"director"},
    # Competizione di prova (ADR-058): il campionato di prova lo elimina e ne
    # risponde agli inviti chi lo dirige.
    "admin.campionato.prova_elimina": {"director"},
    "admin.campionato.prova_rispondi_invito": {"director"},
    "admin.campionato.prova_accetta_inviti": {"director"},
    "admin.campionato.playoff_update_scoring": {"director"},
    "admin.campionato.playoff_remove_player": {"director"},
    # Soft delete del campionato: admin-only (@admin_required). Set esplicito
    # per documentare la decisione, non per inerzia.
    "admin.campionato.soft_delete_campionato": set(),
    # Locandina e link che le gare del campionato ereditano (issue #235).
    "admin.campionato.campionato_vetrina": {"director"},
    "admin.campionato.salva_campionato_vetrina": {"director"},
    "admin.campionato.carica_banner_campionato": {"director"},
    "admin.campionato.rimuovi_banner_campionato": {"director"},
    # Chiunque organizza una gara singola (ADR-089): il giocatore la crea e
    # ne diventa il direttore. La route controlla onboarding e prima gara.
    "admin.competition.create_gara_standalone": {"player", "director"},
    # Il selettore Semplice / Completa ricorda la scelta (ADR-090): chi vede
    # il modulo della gara singola deve poterla salvare, anche il giocatore
    # che organizza la sua prima gara (ADR-089).
    "admin.competition.ricorda_modulo_gara": {"player", "director"},
    "admin.competition.create_gara": {"director"},
    "admin.competition.edit_gara": {"director"},
    # I preset dei direttori (ADR-082): ognuno vede e usa solo i suoi.
    "admin.preset.salva_dal_modulo_gara": {"director"},
    "admin.preset.salva_dalla_gara": {"director"},
    "admin.preset.valori_per_il_modulo": {"director"},
    "admin.preset.salva_dal_modulo_campionato": {"director"},
    "admin.preset.salva_dal_campionato": {"director"},
    # «I miei preset»: l'elenco e le sue azioni, e la ricerca dei direttori
    # con cui condividere (una copia per ciascuno).
    "admin.preset.miei": {"director"},
    "admin.preset.rinomina": {"director"},
    "admin.preset.duplica": {"director"},
    "admin.preset.cancella": {"director"},
    "admin.preset.condividi": {"director"},
    "admin.preset.cerca_direttori": {"director"},
    # Vetrina social della gara (issue #235): la cura chi gestisce la gara.
    # La pagina *pubblica* che ne esce è `main.gara_invite`, già aperta agli
    # anonimi qui sopra — e deve restarci, altrimenti lo scraper del social
    # riceve 404 e l'anteprima non compare mai.
    "admin.competition.gara_impostazioni": {"director"},
    "admin.competition.gara_preparazione": {"director"},
    "admin.competition.gara_vetrina": {"director"},
    "admin.competition.salva_gara_vetrina": {"director"},
    "admin.competition.carica_banner_gara": {"director"},
    "admin.competition.rimuovi_banner_gara": {"director"},
    "admin.competition.update_tables_config": {"director"},
    "admin.competition.cancel_gara": {"director"},
    "admin.competition.delete_gara": {"director"},
    "admin.competition.soft_delete_gara": {"director"},
    # Director assignment
    "admin.competition.add_director": {"director"},
    "admin.competition.remove_director": {"director"},
    # Inscription management
    "admin.competition.open_inscriptions": {"director"},
    "admin.competition.close_inscriptions": {"director"},
    "admin.competition.modify_inscription_dates": {"director"},
    "admin.competition.admin_inscribe_user": {"director"},
    # Chi è in sala senza account: il direttore lo crea e lo iscrive (ADR-085).
    "admin.competition.admin_inscribe_placeholder": {"director"},
    "admin.competition.admin_uninscribe_user": {"director"},
    # Il ritiro di un iscritto a gara in corso, per chi se ne va senza dirlo.
    "admin.competition.ritira_iscritto": {"director"},
    # Competizione di prova (ADR-058): la popola e la elimina chi la dirige.
    "admin.competition.prova_iscrivi_fittizi": {"director"},
    "admin.competition.prova_simula": {"director"},
    "admin.competition.prova_elimina": {"director"},
    # Squadre (US-2/3/8/9): l'elenco lo governa chi dirige la competizione,
    # la squadra della propria iscrizione la scrive anche il giocatore.
    "admin.competition.create_squadra": {"director"},
    "admin.competition.rename_squadra": {"director"},
    "admin.competition.merge_squadra": {"director"},
    "admin.competition.toggle_squadra": {"director"},
    "admin.competition.set_inscription_squadra": {"player", "director"},
    # Categorie (ADR-049): nessun "player", a differenza delle squadre. La
    # squadra al piu' influenza il sorteggio; la categoria decide se le
    # partite muovono l'Elo, e autoassegnarsela sarebbe un pulsante "fammi
    # contare".
    "admin.competition.set_inscription_categoria": {"director"},
    "admin.competition.create_categoria": {"director"},
    "admin.competition.rename_categoria": {"director"},
    "admin.competition.toggle_categoria": {"director"},
    "admin.competition.delete_categoria": {"director"},
    # Round management
    "admin.competition.start_first_round": {"director"},
    "admin.competition.start_round_generic": {"director"},
    "admin.competition.amalfi_start_round": {"director"},
    "admin.competition.cancel_first_round": {"director"},
    "admin.competition.cancel_current_round": {"director"},
    "admin.competition.cancel_round_advanced": {"director"},
    "admin.competition.bulk_reset_round_matches": {"director"},
    "admin.competition.reset_match_advanced": {"director"},
    "admin.competition.terminate_gara": {"director"},
    "admin.competition.get_round_status": {"director"},
    "admin.competition.list_round_configs": {"director"},
    "admin.competition.upsert_round_config": {"director"},
    "admin.competition.delete_round_config": {"director"},
    "admin.competition.amalfi_classification": {"director"},
    "admin.competition.get_strategy_constraints": {"director"},
    "admin.competition.check_match_modification": {"director"},
    # SSR (spareggi) — risoluzione parimerito a fine gara
    "admin.competition.start_ssr": {"director"},
    "admin.competition.cancel_ssr": {"director"},
    "admin.competition.save_ssr_group": {"director"},
    "admin.competition.save_ssr_scores": {"director"},
    # Challenge management (per gare Random con drill-based scoring)
    "admin.competition.add_challenge_to_gara": {"director"},
    "admin.competition.remove_challenge_from_gara": {"director"},
    "admin.competition.create_new_challenge": {"director"},
    "admin.competition.get_available_challenges": {"director"},
    "admin.competition.get_available_challenges_for_gara": {"director"},
    "admin.competition.get_gara_challenges": {"director"},
    "admin.competition.get_gara_challenge_classification": {"director"},
    # Match scoring (admin side, for the director managing the gara).
    # Authorization is enforced by @match_manager_required: visibility here
    # is just "director can reach it"; the decorator then verifies that the
    # specific match belongs to a gara the director manages.
    #
    # match_detail è "vista unificata" (routes/admin/match/detail.py): si
    # adatta automaticamente al ruolo (admin/director con permessi → vista
    # gestionale; player iscritto → vista semplificata). Quindi è esposta
    # anche al player. La pagina stessa decide cosa mostrare in base a
    # puo_gestire_gara(...) e is_player_in_match.
    "admin.match.match_detail": {"player", "director"},
    # Video della partita: giocatori e direttori della gara; il permesso
    # sulla singola partita lo decide `MatchInfoService`.
    "admin.match.update_match_video": {"player", "director"},
    "admin.match.update_match_times": {"director"},
    "admin.match.assign_table": {"director"},
    "admin.match.add_rack_result": {"director"},
    "admin.match.remove_rack_admin": {"director"},
    "admin.match.set_match_result_direct": {"director"},
    "admin.match.punteggio_partita": {"director"},
    "admin.match.avvia_partita": {"director"},
    "admin.match.interrompi_partita": {"director"},
    "admin.match.correggi_vantaggio": {"director"},
    # Il ritiro deciso dal direttore, dal menu della partita.
    "admin.match.ritiro_partita": {"director"},
    "admin.match.validate_match": {"director"},
    "admin.match.validate_rack_admin": {"director"},
    "admin.match.reset_match": {"director"},
    # Correzione tracciata di un risultato già chiuso (issue #90): è una
    # facoltà del direttore, come il reset con cui condivide il perimetro.
    "admin.match.correct_match_result": {"director"},
    "admin.match.record_challenge_attempt": {"director"},
    "admin.match.remove_challenge_attempt": {"director"},
    "admin.match.record_challenge_attempts": {"director"},
    "admin.match.start_next_set": {"director"},
    "admin.match.add_set_rack": {"director"},
    "admin.match.remove_set_rack": {"director"},
    # Gli stepper della card del direttore per il set in corso e per il trio
    # (2026-09-13): stesso perimetro del punteggio della partita a due.
    "admin.match.set_punteggio": {"director"},
    "admin.competition.trio_punteggio": {"director"},
    "admin.competition.trio_add_rack": {"director"},
    "admin.competition.trio_remove_rack": {"director"},
    "admin.competition.trio_confirm": {"director"},
    "admin.competition.trio_forfeit": {"director"},
    "admin.competition.trio_reset": {"director"},
    "admin.competition.trio_set_result": {"director"},
    # User listing and user records: admin-only. Erano listati come
    # {"director"} con la motivazione "so a director can find players to enroll
    # manually", che non regge su nessuno dei due fronti: entrambe le route
    # portano @admin_required e a un direttore rispondono 403, e per iscrivere
    # qualcuno a mano il direttore usa il menu a tendina nella pagina della gara
    # (`_gara_inscriptions.html`), non l'elenco utenti. La matrice prometteva
    # una visibilità che il decoratore nega: 200 atteso, 403 reale.
    "admin.user.users_list": set(),
    # `set()` esplicito: la traccia degli accessi resta ad admin. Non e'
    # una dimenticanza — e' un elenco di dove sono state le persone.
    "admin.user.accessi": set(),
    "admin.user.user_detail": set(),
    # User management actions: admin-only (explicit empty set = documents the
    # decision; admin bypasses the matrix). Directors must NOT see these buttons.
    "admin.user.anonymize_user": set(),
    "admin.user.verify_user_email": set(),
    "admin.user.resend_verification": set(),
    "admin.user.merge_users": set(),
    # === Match individuali (casual matches) — ADR-028 ===
    # Aperti a player/director. La vera autorizzazione resta nei decoratori
    # @RoleRequirement.
    "individual_match.dashboard": {"player", "director"},
    "individual_match.user_statistics": {"player", "director"},
    "individual_match.match_list": {"player", "director"},
    "individual_match.match_detail": {"player", "director"},
    "individual_match.testa_a_testa": {"player", "director"},
    "individual_match.proposal_list": {"player", "director"},
    "individual_match.proposal_detail": {"player", "director"},
    "individual_match.create_proposal": {"player", "director"},
    "individual_match.search_players": {"player", "director"},
    "individual_match.accept_proposal": {"player", "director"},
    "individual_match.cancel_proposal": {"player", "director"},
    "individual_match.delete_proposal": {"player", "director"},
    "individual_match.decline_proposal": {"player", "director"},
    "individual_match.start_match": {"player", "director"},
    "individual_match.start_next_set": {"player", "director"},
    "individual_match.add_rack": {"player", "director"},
    "individual_match.remove_rack": {"player", "director"},
    "individual_match.register_lag": {"player", "director"},
    "individual_match.toggle_run_out": {"player", "director"},
    "individual_match.confirm_result": {"player", "director"},
    "individual_match.reject_result": {"player", "director"},
    # Le partite che aspettano la conferma di chi guarda (2026-09-14): ci si
    # arriva quando il blocco impedisce di lanciare o accettare una sfida.
    "individual_match.pending_confirmations": {"player", "director"},
    "individual_match.complete_match": {"player", "director"},
    "individual_match.cancel_match": {"player", "director"},
    # Ritiro di una sfida firmata da te e non dall'avversario (2026-10-17).
    "individual_match.withdraw_match": {"player", "director"},
    # Dopo il riscatto, le partite registrate contro il giocatore non
    # registrato si riconoscono o si contestano (2026-10-18, ADR-086).
    "individual_match.review_matches": {"player", "director"},
    "individual_match.edit_match": {"player", "director"},
    "individual_match.update_match_info": {"player", "director"},
    "individual_match.update_match_times": {"player", "director"},
    "individual_match.forfeit_match": {"player", "director"},
    "individual_match.rematch": {"player", "director"},
    # Avvio rapido (issue #176): stessa platea del resto delle sfide individuali.
    "individual_match.quick_match": {"player", "director"},
    # La partita di altri due (ADR-084): la vedono player e director perché
    # gli istruttori hanno `role=player`; chi può davvero segnare lo decide
    # `ScoredMatchService.can_score`.
    "individual_match.scored_match": {"player", "director"},
    # Chi l'ha segnata riapre la partita rifiutata per correggerla
    # (2026-10-18); il permesso vero è `scorer_id`.
    "individual_match.reopen_scored_match": {"player", "director"},
    # Referto TPA (ADR-044): player/director, come il resto del match
    # individuale.
    "individual_match.tpa_referto": {"player", "director"},
    "individual_match.tpa_open": {"player", "director"},
    "individual_match.tpa_press": {"player", "director"},
    "individual_match.tpa_undo": {"player", "director"},
    "individual_match.tpa_clear": {"player", "director"},
    "individual_match.tpa_restart": {"player", "director"},
    "individual_match.tpa_state": {"player", "director"},
    "individual_match.tpa_close": {"player", "director"},
    # Availability: visibile a player/director. Superficie consolidata su sala
    # (UserLocationAvailability) — ADR-032/033: il vecchio modello a testo
    # libero PlayerAvailability è stato rimosso.
    "individual_match.manage_availability": {"player", "director"},
    "individual_match.set_venue_availability": {"player", "director"},
    "individual_match.remove_venue_availability": {"player", "director"},
    "individual_match.discover_players": {"player", "director"},
    # Admin overview: solo admin (@admin_required).
    "individual_match.admin_overview": set(),
    # === Drill (challenge) ===
    # Il blueprint non era mai stato classificato: per deny-by-default il
    # catalogo dei drill è stato admin-only in produzione da sempre — la voce
    # di menu non compariva (base.html la gatta con feature_visible) e chi
    # arrivava per URL prendeva 404. Si accende ora che il flusso di
    # allenamento è completo (schermata /challenges/<id>/train).
    #
    # Allenamento: lo percorre anche un director, dirigere non toglie il
    # diritto di allenarsi.
    # «Oggi»: la porta d'ingresso degli esercizi, col catalogo dietro.
    "challenge.today": {"player", "director"},
    "challenge.challenge_catalog": {"player", "director"},
    # «Il tuo allenamento»: la quarta stanza. Guarda i **propri** numeri, quindi
    # la vede chi si allena — l'amministratore non ne ha.
    "challenge.andamento": {"player", "director"},
    # Gli obiettivi: se li pone chi si allena, e li vede solo lui.
    "challenge.nuovo_obiettivo": {"player", "director"},
    "challenge.lascia_obiettivo": {"player", "director"},
    "challenge.challenge_detail": {"player", "director"},
    "challenge.challenge_attempts": {"player", "director"},
    "challenge.training_session": {"player", "director"},
    # L'annulla della schermata di allenamento: chi puo' registrare una prova
    # deve poter disfare quella appena registrata, altrimenti il tasto c'e' ma
    # risponde 404 solo in produzione.
    "challenge.training_undo": {"player", "director"},
    # I colpi di una prova colpo per colpo (ADR-066): stesso percorso
    # dell'allenamento, quindi stessi ruoli.
    "challenge.training_shot": {"player", "director"},
    "challenge.training_shot_undo": {"player", "director"},
    "challenge.training_shot_close": {"player", "director"},
    "challenge.training_shot_restart": {"player", "director"},
    # L'estrazione e l'esito della modalità con estrazione (#452).
    "challenge.training_draw": {"player", "director"},
    "challenge.training_outcome": {"player", "director"},
    # La fine della sessione: il riepilogo della prova e le sue note.
    "challenge.training_summary": {"player", "director"},
    "challenge.training_finished": {"player", "director"},
    "challenge.training_notes": {"player", "director"},
    # === Schede di allenamento (ADR-067) ===
    # Una scheda è di chi la compone, e il servizio non ne mostra di altri:
    # l'allowlist dice solo chi può arrivare alla stanza. L'amministratore non
    # si allena, ma qui non c'è niente da nascondergli — la sua pagina è vuota.
    "sheet.index": {"player", "director"},
    # Il registro: lo apre chi possiede la scheda e chi può leggerla (D11).
    "sheet.detail": {"player", "director"},
    "sheet.create_sheet": {"player", "director"},
    "sheet.archive": {"player", "director"},
    "sheet.prepared": {"player", "director"},
    "sheet.create_prepared": {"player", "director"},
    "sheet.keep": {"player", "director"},
    "sheet.compose": {"player", "director"},
    "sheet.save_composition": {"player", "director"},
    # La seduta: aprirla, segnare, chiuderla, e la fine seduta che si riapre.
    "sheet.start_session": {"player", "director"},
    "sheet.run": {"player", "director"},
    "sheet.record_cell": {"player", "director"},
    "sheet.record_shot": {"player", "director"},
    "sheet.record_score_cell": {"player", "director"},
    "sheet.undo_score_cell": {"player", "director"},
    "sheet.undo_shot": {"player", "director"},
    "sheet.close_session": {"player", "director"},
    "sheet.session_summary": {"player", "director"},
    "sheet.session_notes": {"player", "director"},
    # Chi legge una scheda (ADR-069). Il giocatore le apre e le chiude; chi
    # legge può togliersi. Chi non possiede la scheda prende 404 dal servizio,
    # non da qui: l'allowlist non è un controllo di permessi.
    "sheet.readers": {"player", "director"},
    "sheet.add_reader": {"player", "director"},
    "sheet.remove_reader": {"player", "director"},
    "sheet.toggle_notes_shared": {"player", "director"},
    "sheet.leave_sheet": {"player", "director"},
    "sheet.my_instructors": {"player", "director"},
    # Le schede che un istruttore propone (ADR-071). Sono pagine del
    # **destinatario**, non di chi insegna: chiunque si alleni può riceverne
    # una, quindi gli stessi ruoli di tutte le altre schede.
    "sheet.proposta": {"player", "director"},
    "sheet.accetta_proposta": {"player", "director"},
    "sheet.rifiuta_proposta": {"player", "director"},
    # L'altro lato: «I miei allievi» e i gruppi (D12). Solo `instructor`, e non
    # anche `player`, perché queste pagine esistono per chi ha il ruolo — le
    # route rispondono 404 a chi non ce l'ha, e qui si dice la stessa cosa a
    # monte. Un istruttore è quasi sempre anche `player`: è il set dei ruoli a
    # decidere, non il primario (ADR-041).
    "istruttore.allievi": {"instructor"},
    "istruttore.allievo": {"instructor"},
    "istruttore.assegna_gruppo": {"instructor"},
    "istruttore.dai_scheda": {"instructor"},
    "istruttore.conferma_passaggio": {"instructor"},
    "istruttore.proponi_scheda": {"instructor"},
    "istruttore.ritira_proposta": {"instructor"},
    "istruttore.gruppi": {"instructor"},
    "istruttore.crea_gruppo": {"instructor"},
    "istruttore.gruppo": {"instructor"},
    "istruttore.modifica_gruppo": {"instructor"},
    "istruttore.chiudi_gruppo": {"instructor"},
    "istruttore.scheda_gruppo": {"instructor"},
    "istruttore.proponi_al_gruppo": {"instructor"},
    # start_attempt/attempt_detail/complete_attempt sono il percorso della
    # gara (il drill al posto del bye), che il giocatore attraversa da solo.
    "challenge.start_attempt": {"player", "director"},
    "challenge.attempt_detail": {"player", "director"},
    "challenge.complete_attempt": {"player", "director"},
    "challenge.toggle_favorite": {"player", "director"},
    # Il voto: lo dà chi ha provato l'esercizio, e lo verifica il servizio.
    "challenge.rate_challenge": {"player", "director"},
    "challenge.create_x_replacement": {"player", "director"},
    # Le due azioni del direttore sulla prova giocata al posto della X:
    # registrarla/validarla e azzerarla, come per i match (issue #221).
    "admin.competition.validate_x_replacement": {"director"},
    "admin.competition.reset_x_replacement": {"director"},
    # Elenco degli esercizi offribili per la X, letto dal modulo di
    # creazione/modifica gara per ricaricarsi dopo che il direttore ne ha
    # creato uno nuovo (issue #267).
    # Lo usa il modulo di creazione, che dal 2026-12 apre anche il giocatore
    # (ADR-089): e' solo l'elenco degli esercizi offribili per la X.
    "admin.competition.x_challenges_json": {"player", "director"},
    "challenge.complete_x_replacement": {"player", "director"},
    # Autorialità: un esercizio lo crea chiunque sia registrato (ADR-105); lo
    # corregge, duplica o toglie chi l'ha creato (`Challenge.modificabile_da`).
    "challenge.create_challenge": {"player", "director"},
    "challenge.edit_challenge": {"player", "director"},
    # Stessa porta della modifica: si duplica ciò che si potrebbe correggere.
    "challenge.duplicate_challenge": {"player", "director"},
    "challenge.delete_challenge": {"player", "director"},
    # Porta @director_required: la matrice non deve prometterla a un player.
    "challenge.challenge_statistics": {"director"},
    "challenge.diagram_builder": {"player", "director"},
    "challenge.edit_diagram": {"player", "director"},
    # === Ruoli concedibili e delega (ADR-041) ===
    # APERTO IN FASE 5 insieme al catalogo esami: il ruolo di esaminatore serve
    # a somministrare esami, e ora gli esami esistono. Fino alla Fase 4 questa
    # superficie era tutta a `set()` — un "Diventa esaminatore" che non portava
    # da nessuna parte sarebbe stato peggio di nessun bottone.
    # === Segnalazioni (issue #255) ===
    # Chi usa l'app deve poter dire che qualcosa non va, e questo è il canale.
    # Fuori dalla matrice sarebbe admin-only in produzione (ADR-028): la voce
    # comparirebbe in sviluppo e darebbe 404 a tutti gli altri.
    "feedback.le_mie_segnalazioni": {"player", "director"},
    "feedback.nuova_segnalazione": {"player", "director"},
    "feedback.invia_segnalazione": {"player", "director"},
    # L'elenco completo è dell'admin, e lo dichiara: `set()` significa deciso,
    # non dimenticato. La route ha comunque il suo `@admin_required`.
    "feedback.tutte_le_segnalazioni": set(),
    "roles.request_role_form": {"player", "director"},
    "roles.request_role": {"player", "director"},
    # La coda delle richieste e la concessione: **ogni** ruolo propagante, non
    # solo l'esaminatore. Era scritto a mano, e in produzione un istruttore
    # avrebbe preso 404 proprio sulla via da cui il ruolo si propaga — cioè
    # approvare la richiesta di un collega (ADR-041, em. del 20/09). Che possa
    # concedere *quel* ruolo lo decide `can_grant`, non questa riga.
    "roles.role_requests": {"examiner", "instructor"},
    "roles.process_role_request": {"examiner", "instructor"},
    "roles.grant_role": {"examiner", "instructor"},
    # La catena delle nomine la leggono admin e **i titolari del ruolo**
    # (emendamento ADR-041 del 20/09): chi può nominare deve poter vedere da
    # dove arriva un collega. Che siano titolari *di quel* ruolo lo controlla
    # la route — questa matrice dice solo chi arriva alla pagina.
    "roles.role_holders": {"examiner", "instructor"},
    # La revoca resta solo admin **per scelta**, non per rollout (US-A3): con
    # la propagazione a catena è l'unico punto di contenimento.
    "roles.revoke_role": set(),
    # Auto-concessione di debug: la route fa già `abort(404)` fuori da
    # DEBUG_MODE, quindi in produzione non esiste. `set()` è ridondante per
    # sicurezza, ma dichiara la decisione invece di lasciarla implicita.
    "roles.debug_self_grant": set(),
    # === Esami (ADR-042) ===
    # Il candidato è un player; l'esaminatore è un ruolo concedibile ortogonale,
    # quindi molte voci sono `{"player", "examiner"}`: un esaminatore resta
    # player e continua a sostenere esami altrui.
    #
    # Il gate `take_exam` è ortogonale a questa matrice e vive nelle route.
    "exam.exam_catalog": {"player", "director", "examiner"},
    "exam.exam_detail": {"player", "director", "examiner"},
    # Sessioni: le vedono candidato ed esaminatore, la route filtra su chi è
    # coinvolto in quella specifica sessione.
    "exam.session_detail": {"player", "director", "examiner"},
    "exam.start_self_practice": {"player", "director", "examiner"},
    "exam.accept_session_start": {"player", "director", "examiner"},
    "exam.record_result": {"player", "director", "examiner"},
    "exam.complete_attempt": {"player", "director", "examiner"},
    "exam.abandon_attempt": {"player", "director", "examiner"},
    # Appuntamento: il candidato chiede, l'esaminatore risponde. Entrambi
    # contrattano, quindi la negoziazione è aperta a tutti e due.
    "exam.request_form": {"player", "director", "examiner"},
    "exam.create_request": {"player", "director", "examiner"},
    "exam.request_list": {"player", "director", "examiner"},
    "exam.request_detail": {"player", "director", "examiner"},
    "exam.counter_propose": {"player", "director", "examiner"},
    "exam.accept_request": {"player", "director", "examiner"},
    "exam.cancel_request": {"player", "director", "examiner"},
    # Rifiutare una richiesta lo fa solo chi è stato interpellato.
    "exam.decline_request": {"examiner"},
    # Aprire la sessione è dell'esaminatore che ha accettato l'appuntamento.
    "exam.open_certified_session": {"examiner"},
    # Composizione e gestione: solo esaminatori.
    "exam.manage_exams": {"examiner"},
    "exam.create_exam": {"examiner"},
    "exam.compose_exam": {"examiner"},
    "exam.save_composition": {"examiner"},
    "exam.deactivate_exam": {"examiner"},
    "exam.manage_examiners": {"examiner"},
    "exam.add_examiner": {"examiner"},
    "exam.remove_examiner": {"examiner"},
}


# ---------------------------------------------------------------------------
# Infrastructure: always reachable, regardless of role. Real-time polling
# endpoints for MVP features, plus Flask built-ins. Endpoints listed here
# should still rely on @login_required for actual access control where
# applicable — this set governs only allowlist visibility, not authorization.
# ---------------------------------------------------------------------------

INFRASTRUCTURE_ALLOWLIST: set[str] = {
    "static",
    "health",
    # Lo rilegge il browser da solo, anche a sessione finita (ADR-114)
    "main.service_worker",
    # MVP polling
    "sse.poll_gara",
    "sse.poll_match",
    "sse.poll_trio",
    "sse.poll_user",
    # Real-time sync per i match individuali (match_detail polling)
    "sse.poll_individual_match",
    # Gli stream SSE (`sse.*_stream`) non esistono più: tenevano occupato un
    # worker per connessione (ADR-021) e sono stati tolti con ADR-057.
}


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


def _is_production() -> bool:
    """True when the allowlist must be enforced.

    Pass-through during testing (so existing tests don't need migration) and
    in development (DEBUG_MODE=true).
    """
    if current_app.config.get("TESTING", False):
        return False
    return not current_app.config.get("DEBUG_MODE", False)


#: Ruoli che NON derivano da ``user.role`` ma da una tabella di concessione
#: (ADR-041), e che quindi costano una query per essere accertati. Serve a
#: ``is_endpoint_visible`` per non pagare quel costo quando l'endpoint non li
#: ammette comunque.
GRANTABLE_ROLES: frozenset[Role] = frozenset({"examiner", "instructor"})


def _primary_role(user) -> Role:
    """Ruolo primario, derivato da ``user.role``: nessun accesso al DB."""
    if not user.is_authenticated:
        return "anonimo"
    return "director" if getattr(user, "is_director", False) else "player"


def _grantable_roles(user) -> set[Role]:
    """Ruoli concedibili posseduti dall'utente. **Costa una query** per ruolo.

    Chiamare solo quando l'endpoint ne ammette almeno uno: vedi
    ``is_endpoint_visible``.
    """
    if not user.is_authenticated:
        return set()
    posseduti: set[Role] = set()
    if getattr(user, "is_examiner", False):
        posseduti.add("examiner")
    if getattr(user, "is_instructor", False):
        posseduti.add("instructor")
    return posseduti


def _user_roles(user) -> set[Role]:
    """Role **set** completo per l'utente: primario + concedibili.

    Il primario (``user.role``) contribuisce esattamente una voce; i ruoli
    concedibili (ADR-041) si aggiungono. Restituire un insieme invece di una
    stringa è ciò che impedisce a un esaminatore che non è anche director di
    essere appiattito su ``"player"``, perdendo in produzione gli endpoint
    dichiarati per ``{"examiner"}``.

    ``is_endpoint_visible`` **non** usa questa funzione nel percorso caldo,
    perché accerterebbe i concedibili anche quando non servono; la usano i
    chiamanti che vogliono davvero l'insieme completo (introspezione, test).

    Gli admin sono gestiti dal ramo di bypass in ``is_endpoint_visible`` e non
    devono arrivare qui.
    """
    if not user.is_authenticated:
        return {"anonimo"}
    return {_primary_role(user)} | _grantable_roles(user)


#: Prefissi che marcano un endpoint come **amministrazione**. Il beta tester
#: non li attraversa mai: la sua concessione serve a provare funzioni non
#: ancora aperte, non a leggere email e telefoni di tutti gli iscritti.
#:
#: La regola e' strutturale e non un elenco, ed e' la ragione per cui regge:
#: una schermata amministrativa nuova nasce o sotto il blueprint ``admin``, o
#: con un endpoint ``qualcosa.admin_*``, e in entrambi i casi risulta esclusa
#: senza che nessuno se lo debba ricordare. Un elenco, invece, si dimentica di
#: aggiornare — ed e' esattamente l'errore che ADR-028 esiste per evitare.
#: Presidiata da ``test_beta_tester.py``, che confronta la regola con i view
#: function marcati ``@admin_required``.
def e_amministrazione(endpoint: str) -> bool:
    """True se l'endpoint appartiene all'area di amministrazione.

    Prima si guarda il **decoratore**, non il nome: un view function marcato
    ``@admin_required`` e' amministrazione per definizione, e nessuna
    convenzione di naming puo' smentirlo. Serviva davvero: tre endpoint
    (``rating.manage_handicap_rules``, ``rating.create_handicap_rule``,
    ``rating.rating_statistics``) sono admin-only e non si chiamano come gli
    altri — con la sola regola sul nome sarebbero finiti sotto gli occhi dei
    beta tester.

    Il nome resta come seconda rete, per le schermate amministrative protette
    da un decoratore diverso (``gara_manager_required`` e simili) e per i casi
    in cui non c'e' un contesto applicativo da interrogare.
    """
    try:
        vista = current_app.view_functions.get(endpoint)
    except RuntimeError:  # fuori dal contesto: resta la regola sul nome
        vista = None
    if vista is not None and getattr(vista, "_richiede_admin", False):
        return True
    if endpoint.startswith("admin."):
        return True
    return endpoint.rsplit(".", 1)[-1].startswith("admin_")


def _e_beta_tester(user) -> bool:
    """Titolare di un grant beta attivo. **Costa una query**, memoizzata.

    ``feature_visible()`` e' un global di template chiamato una volta per ogni
    link protetto: senza memoria una pagina con venti link farebbe venti
    query, e le farebbe per **tutti** — il caso negativo (non e' beta tester)
    e' quello comune, ed e' proprio quello che arriva fin qui.

    La memoria sta in ``request.environ`` e non su ``g``: ``g`` vive quanto il
    contesto applicativo, che in una richiesta vera coincide con la richiesta
    ma nei test e' di sessione — una risposta finirebbe per valere per tutti i
    test successivi. ``environ`` e' per costruzione la richiesta e basta.
    """
    if not getattr(user, "is_authenticated", False):
        return False

    from flask import has_request_context, request

    if not has_request_context():
        return bool(getattr(user, "is_beta_tester", False))

    memoria = request.environ.setdefault("tornei.beta_tester", {})
    chiave = getattr(user, "id", None) or id(user)
    if chiave not in memoria:
        memoria[chiave] = bool(getattr(user, "is_beta_tester", False))
    return memoria[chiave]


def aperto_ai_giocatori(endpoint: str) -> bool:
    """True se in produzione un giocatore qualunque può usare ``endpoint``.

    Non è ``is_endpoint_visible``: quella risponde per l'utente di adesso e in
    sviluppo e nei test lascia passare tutto. Qui la domanda è un'altra — «una
    pagina pubblica può già promettere questa funzione a chi si registra?» — e
    la risposta deve essere la stessa in ogni ambiente, quindi si leggono i
    due strati veri: la matrice (ADR-028) e il decoratore della vista, che
    quando divergono vince. Così un collegamento verso una funzione chiusa
    resta nascosto, e compare da solo il giorno in cui la si apre.
    """
    if "player" not in ENDPOINT_ROLES.get(endpoint, set()):
        return False
    try:
        vista = current_app.view_functions.get(endpoint)
    except RuntimeError:
        return False
    if vista is None:
        return False
    return not (
        getattr(vista, "_richiede_admin", False)
        or getattr(vista, "_richiede_direttore", False)
    )


def basta_accedere(endpoint: str | None, user) -> bool:
    """True se a chi legge manca solo l'accesso per aprire ``endpoint``.

    Vale per le pagine di ogni giocatore registrato. Quelle riservate a un
    ruolo restano «non trovate»: un login prometterebbe a chiunque una pagina
    che poi, quasi sempre, non si apre.
    """
    if endpoint is None or user.is_authenticated:
        return False
    return aperto_ai_giocatori(endpoint)


def _gara_della_richiesta() -> int | None:
    """L'id della gara a cui si riferisce la richiesta corrente, se c'e'.

    Le route del direttore portano la gara (`gara_id`) o un suo pezzo: la
    partita, il trio, il rack.
    """
    from flask import has_request_context, request

    if not has_request_context() or not request.view_args:
        return None
    argomenti = request.view_args
    if isinstance(argomenti.get("gara_id"), int):
        return argomenti["gara_id"]

    from models.base import db

    if isinstance(argomenti.get("match_id"), int):
        from models.match.models import Match

        partita = db.session.get(Match, argomenti["match_id"])
        return partita.gara_id if partita else None
    if isinstance(argomenti.get("trio_id"), int):
        from models import TrioMatch

        trio = db.session.get(TrioMatch, argomenti["trio_id"])
        return trio.match.gara_id if trio and trio.match else None
    if isinstance(argomenti.get("rack_id"), int):
        from models import Rack

        rack = db.session.get(Rack, argomenti["rack_id"])
        return rack.match.gara_id if rack and rack.match else None
    return None


def prova_del_giocatore(user) -> bool:
    """True se un giocatore sta lavorando sulla **sua** prova (ADR-089).

    Dal 2026-12-20 creare una prova non fa direttori: chi la crea resta
    giocatore, e per dirla gli servono gli endpoint del direttore. Non glieli
    apre tutti: solo nelle richieste che riguardano una prova di cui e' il
    `director_id`. Le prove di un giocatore le conosce gia' il filtro di
    visibilita' (`models/prova/visibility.py`, calcolato una volta per
    richiesta): chi non ne ha non paga nessuna query in piu'.

    Vale anche dentro i template: ``feature_visible`` sulla pagina della prova
    legge la stessa richiesta, quindi i comandi del direttore compaiono.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_director", False) or getattr(user, "is_admin", False):
        return False
    from models.prova.visibility import ambito_corrente

    prove = ambito_corrente().gare
    if not prove:
        return False
    return _gara_della_richiesta() in prove


def is_endpoint_visible(endpoint: str | None, user) -> bool:
    """Return True if ``endpoint`` should be reachable for ``user``.

    Order of checks:
    1. ``endpoint is None``: pass-through (Flask raises 404 itself).
    2. Pass-through in dev/test (``_is_production()`` is False).
    3. ``endpoint in INFRASTRUCTURE_ALLOWLIST``: True for every role.
    4. Admin user: True (global bypass).
    5. The user's **primary** role is in ``ENDPOINT_ROLES[endpoint]``: True.
    6. The endpoint admits a grantable role and the user holds it: True.
    7. Otherwise: False.

    Endpoints absent from ``ENDPOINT_ROLES`` (and not in infrastructure)
    are visible only to admins by default.

    Steps 5-6 are split on purpose. ``feature_visible()`` is a template global
    called once per gated link, so a single page render invokes this function
    dozens of times, and establishing a grantable role costs a query. Step 6
    therefore runs only when the primary role was not already enough **and**
    the endpoint actually admits a grantable role — today a handful of
    endpoints out of ~250, and none at all while the rollout is dark.
    """
    if endpoint is None:
        return True
    if not _is_production():
        return True
    if endpoint in INFRASTRUCTURE_ALLOWLIST:
        return True
    if user.is_authenticated and getattr(user, "is_admin", False):
        return True

    allowed = ENDPOINT_ROLES.get(endpoint, set())
    if allowed:
        if _primary_role(user) in allowed:
            return True
        if (allowed & GRANTABLE_ROLES) and (_grantable_roles(user) & allowed):
            return True

    # La prova del giocatore (ADR-089, decisione del 2026-12-20): creare una
    # prova non da' il ruolo di direttore, ma chi l'ha creata la dirige. Il
    # ruolo «director» gli vale solo per le richieste **su quella prova**.
    if "director" in allowed and prova_del_giocatore(user):
        return True

    # Il beta tester si guarda per ultimo, e non e' un ruolo della matrice: e'
    # il contrario di una riga in ``ENDPOINT_ROLES``. La matrice dice cosa e'
    # gia' aperto; questa concessione dice «a te faccio vedere anche il resto»,
    # e il resto e' tutto cio' che non e' amministrazione — comprese le voci
    # dichiarate `set()`, che significa «chiusa per ora», non «riservata».
    #
    # Ultimo anche per costo: qui il resto ha gia' risposto di no, ed e'
    # l'unico punto in cui una query in piu' cambia l'esito.
    if not e_amministrazione(endpoint) and _e_beta_tester(user):
        return True
    return False
