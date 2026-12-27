# [089] Chiunque organizza una gara singola: il ruolo si prende da sé, la prima gara fa da freno

**Data**: 2026-12-20
**Stato**: Accepted
**Decisori**: committente (regole), Claude (implementazione)

## Contesto

L'app deve poter crescere da sola in zone dove non la conosce nessuno
(`docs/redesign-7c/accoglienza/README.md`): chi arriva e non trova gare
vicine deve poter cominciare senza aspettare un amministratore. Fino a oggi
una gara singola la creavano solo l'amministratore e i direttori, e
direttori si diventava chiedendolo e aspettando l'approvazione
(GAMIFICATION_V3 §8: «partecipato a ≥2 gare, poi approvazione»).

Il committente ha deciso il 20/12/2026:

1. **niente approvazione**: qualunque giocatore registrato crea una gara
   singola; il campionato resta com'è;
2. chi non ha ancora portato a termine una gara è **alla prima gara**: la sua
   gara porta l'etichetta «PRIMA GARA», ne può avere aperta **una sola alla
   volta**, e si gioca solo da **3 iscritti** in su (o dal minimo della
   gara, se è più alto: l'eliminazione diretta ne chiede 4);
3. le gare di prova (ADR-058) non contano in nessuno di questi conti, e
   **non danno il ruolo di direttore**.

Emendamenti del committente, sempre il 20/12/2026, dopo la prima revisione:

- il minimo della prima gara scende **da 4 a 3** iscritti: un girone
  all'italiana a tre si gioca;
- **la prova non fa direttori**: chi crea solo prove resta giocatore, la sua
  home resta quella del giocatore, e la prova la dirige lo stesso fino in
  fondo (vedi «La prova del giocatore» nelle note implementative);
- il campionato senza approvazione è **confermato**, da rivedere insieme
  alla gamification.

Il problema tecnico: tutta l'app presume che chi dirige abbia
`role = director`. Lo chiedono la pagina del direttore, gli strumenti del
punteggio (`PermissionChecker.can_insert_match_results` entra dal ramo
`is_director`), i co-direttori (`add_director` rifiuta chi non è director),
l'allowlist di produzione (ADR-028, quasi tutte le route di gestione sono
`{"director"}`), il preset (ADR-082), la dashboard.

## Decisione

**Il giocatore prende da sé il ruolo di direttore nel momento in cui crea la
sua prima gara singola vera** — non una prova — (`models/organizzatore/service.py::crea_gara_singola`,
nella stessa transazione della gara). Da lì in avanti è un direttore come gli
altri: nessuna delle invarianti elencate sopra cambia, e le route di gestione
non vanno toccate una per una.

`user.self_promoted_director_at` ricorda **quando** l'ha preso da sé. Serve
a una cosa sola: distinguere chi deve ancora dimostrare di saper portare a
termine una gara da chi il ruolo l'ha avuto da un amministratore. Questi
ultimi — e l'amministratore — sono **esenti** dalla prima gara: la loro
approvazione era già la garanzia che la prima gara sostituisce.
La svuotano tutte le strade con cui un amministratore dà il ruolo:
`DirectorRequest.approve`, `UserPermissionService.process_director_request` e
`UserPermissionService.promote_to_director`, che su un direttore da sé
registra la nomina invece di rifiutarla.

**«Chi è alla prima gara» è una domanda sola, in un modulo solo**:
`models/organizzatore/prima_gara.py`. Ci stanno:

- `e_alla_prima_gara(user)` e la versione in blocco `alla_prima_gara_fra`;
- `e_prima_gara(gara)` / `prime_gare_fra(gare)`, per l'etichetta;
- `gara_che_blocca(user)`, per il limite di una gara aperta alla volta;
- `requisito_di_avvio(gara)`, che dice quanti iscritti servono e quanti ce ne
  sono, per l'avvio e per le schermate;
- `conta_per_la_prima_gara(iscritto)`, che decide chi fa numero;
- le costanti `MINIMO_ISCRITTI_PRIMA_GARA = 3` (era 4 fino all'emendamento
  del 20/12/2026) e
  `GARE_APERTE_ALLA_PRIMA_GARA = 1`, presidiate da
  `test_specifiche_conformita.py`.

Il voto a chi organizza (ADR-091) riuserà questo modulo.

Le definizioni:

- **portato a termine**: ha diretto almeno una gara **conclusa** (stato
  `completed`), non di prova, singola o di campionato — per una delle tre
  strade di `PermissionChecker.can_manage_competition`. Una gara annullata non
  conta. Un co-direttore conta solo se era assegnato **entro il giorno della
  gara** (`DirectorAssignment.assigned_at`): i co-direttori si aggiungono
  anche a gara conclusa, e una nomina tardiva non è esperienza;
- **aperta**: una gara singola non di prova, né conclusa né annullata;
- **chi organizza**: il `director_id` della gara singola. Le gare di un
  campionato non portano l'etichetta.

**L'avvio** si ferma in `StateService.start_playing`, il cancello di tutte le
strade che portano una gara in gioco, e già in `RoundService.start_first_round`
prima del sorteggio. Il comando della dashboard (`comandi.py`) e la fascia
delle iscrizioni del direttore leggono lo stesso `requisito_di_avvio`.

**Il permesso** di creare sta in `PermissionChecker.can_create_standalone_gara`:
amministratore, direttori, e giocatori con l'onboarding finito; mai un
giocatore non ancora registrato (ADR-085). La route
`admin.competition.create_gara_standalone` lascia `@director_or_admin_required`
e chiede a lui; in `ENDPOINT_ROLES` si apre a `player` lei sola.
`get_strategy_constraints` resta `{"director"}`: è `@admin_required` e il
modulo non la usa. Si apre a `player` anche
`admin.competition.x_challenges_json`, l'elenco degli esercizi per la X che il
modulo ricarica (vedi «La prova del giocatore»).

## Alternative Considerate

### Alternativa 1: dirigere senza il ruolo

**Descrizione**: il giocatore resta `player`; chi dirige una gara lo si
riconosce dall'assegnazione, e ogni controllo `is_director` diventa
«dirige questa gara».

- **Pro**: il ruolo torna a dire solo «approvato da un amministratore».
- **Contro**: decine di punti da cambiare (route, template, allowlist, preset,
  co-direttori, dashboard), ciascuno un posto dove dimenticarsene; il difetto
  si vedrebbe come un 404 in produzione su una singola azione.

### Alternativa 2: prima gara per chiunque non abbia concluso una gara

**Descrizione**: nessuna colonna; alla prima gara è chiunque non abbia
diretto una gara conclusa, direttori approvati compresi.

- **Pro**: la regola del committente alla lettera, senza esenzioni.
- **Contro**: un direttore già approvato che non ha ancora concluso niente
  scopre all'improvviso limiti che nessuno gli aveva chiesto; centinaia di
  test con gare da due o tre iscritti diventano rossi per una regola pensata
  per i nuovi.

### Alternativa 3: fissare l'etichetta sulla gara alla nascita

**Descrizione**: un flag `Gara.prima_gara` scritto alla creazione, come le
regole fissate dell'ADR-075.

- **Pro**: la gara non cambia natura dopo.
- **Contro**: «prima gara» descrive chi organizza, non la gara; il flag
  andrebbe tenuto allineato quando una gara si conclude o si annulla, e il
  limite «una alla volta» chiederebbe comunque di chi organizza.

## Conseguenze

### Positive

- Chi arriva in una zona vuota organizza da subito, senza aspettare nessuno.
- Le invarianti su `role = director` restano vere: niente da cambiare nelle
  route di gestione.
- La regola sta in un posto solo, presidiata e riusabile.

### Negative

- Il ruolo `director` non vuol più dire «approvato»: per saperlo si guarda
  `self_promoted_director_at`.
- ~~Chi crea anche solo una **prova** diventa direttore~~. **Superato il
  2026-12-20**: la prova non dà il ruolo. Il prezzo è una regola stretta in
  più per dirigerla senza ruolo (note implementative, «La prova del
  giocatore»).

### Rischi

- **Campionato**: **2026-12-20: confermato senza approvazione — da rivedere
  insieme alla gamification.** «Campionato dopo tre gare» ora vale anche lato
  server: vedi «Il campionato dopo tre gare» nelle note implementative.
- Due creazioni simultanee della stessa persona potrebbero aprire due gare,
  perché il limite si controlla in Python e non con un vincolo di schema. Non
  è più un rischio accettato (revisione della PR #791): vedi «Richieste
  simultanee» nelle note implementative.

## Note Implementative

### Richieste simultanee

Il limite di una gara aperta alla volta si difende senza vincoli di schema, in
due mosse dentro la stessa transazione di `crea_gara_singola`:

1. **la prima istruzione è una scrittura sulla riga dell'utente**
   (`_prendi_il_lock_di_scrittura`, un `UPDATE` che non cambia niente). Su
   SQLite il driver apre la transazione con un `BEGIN` differito e prende il
   lock di scrittura alla prima scrittura (ADR-061): scrivendo prima di ogni
   lettura, la seconda richiesta resta in attesa finché la prima non ha
   salvato, e poi legge la gara appena nata. Senza, le due transazioni
   leggevano entrambe e una delle due cadeva con «database is locked», cioè
   un errore 500 invece del messaggio;
2. **dopo l'inserimento e prima del commit si ricontano le gare aperte**
   (`_ricontrolla_dopo_l_inserimento`): se sono più di
   `GARE_APERTE_ALLA_PRIMA_GARA` si solleva `GiaUnaGaraAperta` e
   `@transactional` annulla l'inserimento.

Prova vera con due thread sulla copia di un database su file: una gara
creata, l'altra richiesta respinta col messaggio, tre volte su tre. I test
`test_la_richiesta_simultanea_si_ferma_dopo_l_inserimento` e
`test_la_transazione_comincia_scrivendo_sulla_riga_dell_utente` diventano
rossi togliendo l'una o l'altra mossa.

### Il campionato dopo tre gare

Una rilettura dei permessi ha trovato che la regola «ruolo director più tre
gare organizzate» (`create_campionato` delle funzioni sbloccabili) la leggeva
solo la dashboard, per mostrare il pulsante: le quattro route che creano un
campionato — `wizard_start`, `wizard_step2`, `wizard_create`,
`create_campionato` — chiedevano il ruolo e basta. Chi si era appena fatto
direttore apriva subito un campionato, e le sue gare sfuggivano ai limiti
della prima gara. Ora le quattro route chiedono
`prima_gara.puo_creare_un_campionato`:

- l'amministratore e il direttore nominato da un amministratore passano
  **come prima**, senza contare niente: nessun direttore di oggi perde il
  campionato, perché i direttori da sé nascono con questa decisione;
- il direttore da sé passa con **tre gare organizzate**
  (`GARE_PER_IL_CAMPIONATO`), contate da `gare_organizzate` e non affidate
  alla sola voce configurabile — se quella manca il motore apre a tutti, e
  nel database di sviluppo manca davvero — **e** con la voce
  `create_campionato`, che l'amministratore può ancora stringere;
- il pulsante della dashboard segue la stessa risposta per il direttore da
  sé, e resta quello di prima per tutti gli altri.

**Cosa conta come gara organizzata o portata a termine.** Una gara
annullata, una cancellata e una prova non contano in nessun conto: né per
uscire dalla prima gara (che chiede una gara **conclusa**) né per la soglia
del campionato. La metrica `tournaments_organized` contava le sole
assegnazioni da co-direttore, e la gara singola creata da sé — che ha solo
`director_id` — non contava mai: ora la metrica è `gare_organizzate`, con le
stesse tre strade di `can_manage_competition`.

### La prova del giocatore

Chi crea una prova resta `player` (`crea_gara_singola` chiama
`diventa_direttore` solo se la gara non è di prova). Per dirigerla gli servono
le stesse route del direttore, e tre controlli le chiedevano al ruolo; ognuno
si allarga **solo alla prova di cui è il `director_id`**:

1. **la visibilità** (ADR-058, `models/prova/visibility.py`): per un giocatore
   l'ambito era vuoto, e la sua prova gli rispondeva 404.
   `ambito_del_giocatore` lo calcola con una query sola sul `director_id`, una
   volta per richiesta come per il direttore. I campionati di prova restano
   del direttore;
2. **l'allowlist di produzione** (ADR-028): le route di gestione sono
   `{"director"}`. `utils.feature_flags.prova_del_giocatore` riconosce il
   giocatore sulla **sua** prova — la gara della richiesta, letta da
   `gara_id`, `match_id`, `trio_id` o `rack_id` dell'URL, deve stare
   nell'ambito appena detto. Nessuna voce della matrice cambia; vale anche
   per i `feature_visible` dei template, che leggono la stessa richiesta.
   Chi non ha prove non paga query in più;
3. **gli strumenti del punteggio** (`PermissionChecker.can_insert_match_results`
   entrava solo dal ramo `is_director`): passa anche il `director_id` di una
   prova. Nella prova gli avversari sono fittizi, e la firma da chiedere non
   c'è.

Il resto del percorso — aprire le iscrizioni, iscrivere i fittizi, avviare i
turni, simulare, eliminare — è già protetto da `gara_manager_required`, cioè
da `can_manage_competition`, che guarda il `director_id` e non il ruolo. Il
test `test_la_dirige_fino_in_fondo_con_l_allowlist_vera` percorre tutto con
l'allowlist di produzione accesa, e diventa rosso togliendo la regola 1 o la
2. Restano col ruolo, e quindi fuori dalla prova del giocatore, i
co-direttori, i preset e il ritorno «Torna alla Gara» nell'intestazione della
partita (gli porta alla dashboard).

Anche `admin.competition.x_challenges_json`, l'elenco degli esercizi per la X
che il modulo di creazione ricarica, si apre a chi può creare una gara.

### File

- `models/organizzatore/prima_gara.py`, `models/organizzatore/service.py`
- `migrations/20261220_direttore_da_se.py` — colonna
  `user.self_promoted_director_at`, nessun backfill.
- `routes/admin/competition/crud.py::create_gara_standalone`
- `models/competition/state_service.py::verifica_requisito_di_avvio`
- Schermate: `components/_prima_gara_blocco.html` (il blocco scuro della
  tavola `accoglienza/Gara2`), `_gara_organizza.html` (solo alla prima gara:
  lo decide `_card_organizza_ha_da_dire` nella route, dove arriverà anche
  «oppure chi organizza ha un voto visibile»; sulle gare dei direttori di
  oggi la pagina resta identica a prima, verificato pixel per pixel), `_organizza_una_gara.html`
  (la porta nella dashboard del giocatore), `_prima_gara_aperta.html`, la
  pastiglia in `_tessera_gara.html` e in `public/garas_list.html`.
- Test: `tests/new/integration/test_chiunque_organizza.py`,
  `tests/new/unit/test_specifiche_conformita.py::TestChiOrganizzaUnaGara`.

Due scelte prese nell'implementazione, da confermare col committente:

1. nei 3 iscritti **non contano i giocatori non ancora registrati**
   (`conta_per_la_prima_gara`, un punto solo da cambiare) — **ribaltata il
   2026-12-20**, vedi l'emendamento in fondo;
2. i direttori approvati da un amministratore sono **esenti** dalla prima gara.

## Riferimenti

- `docs/redesign-7c/accoglienza/README.md`, «Chiunque organizza una gara»
- `docs/reference/SPECIFICHE.md`, «Chi organizza una gara»
- `docs/_archive/2026-12-gamification/GAMIFICATION_V3.md` §8, emendamento del 2026-12-20
- ADR-028 (allowlist), ADR-041 (ruoli concedibili), ADR-058 (prova), ADR-085
  (non registrati)

## Emendamento (2026-12-20): la difesa contro le gare finte

Il committente ha deciso che iscrizioni d'ufficio e giocatori non registrati
restano permessi anche alla prima gara, e che la difesa contro le gare finte
è la contestazione, che agisce da sola: la gara di chi organizza da sé e non
è ancora garante non muove l'ELO per sette giorni, e due iscritti che dicono
«non ho giocato» la tolgono dall'ELO e dai conti di chi organizza — prima
gara, campionato dopo tre gare, voto (dal 2026-12-27 serve più della metà degli
iscritti registrati). Disegno e motivi nell'ADR-093.

## Emendamento (2026-12-20): i non registrati fanno numero

Il committente ha approvato la PR con una correzione: fra i 3 iscritti che
avviano la prima gara **contano anche i giocatori non ancora registrati**,
perché «deve essere possibile fare gare anche solo con non iscritti». La
scelta dell'implementazione — tre nomi scritti da chi organizza non provano
che la gara si giochi — perde il suo motivo con l'ADR-093: la gara di chi non
è ancora garante non muove l'ELO per sette giorni, e chi è stato iscritto
senza giocare può dirlo.

`conta_per_la_prima_gara` ora vuole solo un utente; `RequisitoDiAvvio` ha
perso la distinzione fra registrati e attivi e dice soltanto quale minimo
vale, quello della prima gara o quello della gara (`del_minimo_della_gara`).

Una gara di soli non registrati segue le regole che già valgono per loro
(ADR-085), senza eccezioni: nessuno di loro può giudicarla né contestarla,
quindi si conclude, aspetta i sette giorni e poi le sue partite entrano
nell'ELO vero dei non registrati; e, conclusa, conta fra le gare organizzate
— fa uscire dalla prima gara e vale per il campionato dopo tre gare. La prova
è `TestSoliNonRegistrati` in `tests/new/integration/test_garanzia_della_gara.py`.
