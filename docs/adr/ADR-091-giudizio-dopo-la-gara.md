# [091] Il giudizio dopo la gara: un voto per giocatore, una media calcolata, le contese all'amministratore

**Data**: 2026-12-20
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Il progetto dell'accoglienza (`docs/redesign-7c/accoglienza/README.md`)
toglie l'approvazione a chi vuole organizzare una gara singola (ADR-089).
Senza un filtro all'ingresso serve un segnale **dopo**: chi ha giocato dice
com'è andata, e chi pensa di iscriversi alla prossima gara di quella persona
ne vede la reputazione. Il committente vuole due cose che tirano in direzioni
opposte: niente rumore (gare finte, gare organizzate e poi non giocate) e
nessun ostacolo a chi comincia.

Le regole decise sono nella sezione «Il giudizio dopo la gara» del README e,
da questo ADR, in `SPECIFICHE.md`. La tavola è `tavole/Gara3.dc.html`.

## Decisione

1. **Una tabella, `giudizio_gara`**, una riga per giocatore e per gara, con
   due forme esclusive: un voto da 1 a 5 più etichette, oppure
   `non_giocata`. Unicità (`uq_giudizio_gara_user`) e forma
   (`ck_giudizio_gara_forma`) stanno **nello schema**: `UserMergeService`
   decide dallo schema come spostare le righe quando due account si fondono,
   e un vincolo che vive solo in un `if` gli è invisibile (lo stesso motivo
   di `challenge_rating`, ADR-065).
2. **Le etichette sono un enum** (`EtichettaGiudizio`: puntuale, ben
   organizzata, tavoli a posto, bel clima), salvate come lista JSON di
   valori. Niente testo libero: un commento va moderato, quattro parole fisse
   no.
3. **Un giudizio dato non si cambia**: chi lo dà non lo ritira. Il conto
   delle segnalazioni però può scendere lo stesso — la riassegnazione della
   partecipazione (ADR-048) cancella il giudizio dell'account sbagliato — e
   per questo l'avviso di contesa già mandato si **ricorda** (punto 7).
4. **Chi giudica** lo dice una funzione sola, `puo_giudicare`: gara
   conclusa e non di prova (ADR-058); giocatore registrato (ADR-085), con
   almeno una partita **finita** della gara (`MatchStatus.finished_values()`,
   la X esclusa, il trio coi suoi tre giocatori, compreso il terzo che sta
   solo su `TrioMatch.player3_id`); che non può gestire la gara
   (`PermissionChecker.can_manage_competition`: titolari, co-direttori,
   amministratori). La stessa funzione sceglie i destinatari della notifica
   alla conclusione (`chi_puo_giudicare`): un avviso a chi poi non può
   giudicare sarebbe un difetto che nessun test di un lato solo vede.
5. **Chi organizza è il titolare**: `gara.director_id` in una gara singola,
   i direttori del campionato in una gara di campionato — la stessa lettura
   di `direzione_della_gara`. I co-direttori dirigono ma non hanno
   organizzato, e il voto non va a loro.
6. **Il voto di chi organizza si calcola, non si salva**:
   `voto_di_chi_organizza(user_id)` torna media, numero di giudizi,
   `mostrabile` (da `GIUDIZI_PER_MOSTRARE_IL_VOTO` = 5) e `mancano`. È
   l'unica risposta alla domanda «che voto ha, e si può mostrare?»: la
   leggono la pagina del giudizio, il profilo, e la leggerà la scheda di chi
   organizza nella pagina della gara.
7. **Le contese**: alla `SEGNALAZIONI_PER_LA_CONTESA`-esima segnalazione
   (2, da confermare) ogni amministratore riceve una notifica con il link
   alla gara, **una volta sola per gara**: la tabella `gara_contesa` (una
   riga per gara, `gara_id` unico) ricorda che l'avviso è partito, così un
   conto che ripassa dalla soglia non lo rimanda. **Nessun effetto
   automatico** su classifiche ed ELO.
8. **Le gare non disputate** — mai avviate né annullate, con la data passata
   da più di `ORE_PER_NON_DISPUTATA` ore (24, da confermare) — si contano al
   volo (`gara_non_disputata`, `conto_di_chi_organizza`) e si mostrano nel
   profilo accanto alle gare dirette.
9. **Dove si vede**: chi apre una gara conclusa che può giudicare e non ha
   giudicato viene portato alla pagina del giudizio (`player.giudizio_gara`,
   la tavola Gara3); la croce torna alla gara con `?giudizio=dopo` e lì resta
   un richiamo finché il giudizio non c'è. A gara conclusa parte una notifica
   nell'app, nella lingua di chi riceve (ADR-062), testi passati con
   `lazy_gettext`; niente email, niente push.
10. **Niente XP, niente gamification, niente ELO.** Premiare un giudizio
    inviterebbe a darne a caso.
11. **Solo le gare concluse dopo l'arrivo del giudizio** (decisione del
    committente, 2026-12-20). Chi ha giocato le gare di ieri non deve
    trovarsi, aprendo l'app dopo il rilascio, una domanda su una gara di
    settimane fa. Il confine:
    - **non è una data nel codice**: ogni database riceve la funzione in un
      momento suo. La migration scrive una riga sola in
      `giudizio_attivazione` (`id = 1`, `INSERT OR IGNORE`): rieseguirla non
      sposta la data;
    - si confronta col momento della **conclusione**, la nuova colonna
      `gara.completed_at` scritta da `StateService.complete`, non con la data
      in calendario. Le gare già concluse hanno NULL e contano come
      precedenti;
    - lo applica `conclusa_col_giudizio`, dentro `puo_giudicare`: niente
      reindirizzamento, richiamo, notifica, voto o segnalazione per una gara
      conclusa prima;
    - dove lo schema nasce da `db.create_all()` (test, database dimostrativi)
      la riga manca e **non c'è confine**: conta solo che la gara abbia un
      momento di conclusione. Scelto perché i test e la guida possano
      mostrare il giudizio senza scrivere la riga a mano.

    Una gara conclusa prima, riaperta e richiusa dopo l'arrivo prende il
    momento della chiusura nuova, e diventa giudicabile.

Le quattro soglie numeriche stanno in `models/giudizio/regole.py`, e ognuna è
citata in `SPECIFICHE.md` e verificata in
`tests/new/unit/test_specifiche_conformita.py::TestGiudizioDopoLaGara`.

## Alternative Considerate

### Alternativa 1: media salvata su `User`

**Descrizione**: una colonna `organizer_rating` aggiornata a ogni giudizio.

- **Pro**: una lettura sola, nessuna aggregazione.
- **Contro**: va tenuta allineata a ogni giudizio, a ogni gara cancellata o
  riassegnata e a ogni unione di account. Il giorno che non lo è, mostra un
  numero falso senza nessun errore. Le gare di una persona sono decine: la
  media al volo costa una query.

### Alternativa 2: giudizio modificabile

**Descrizione**: come il voto degli esercizi, rigiudicare sostituisce.

- **Pro**: chi sbaglia tocco rimedia.
- **Contro**: una segnalazione ritirabile rende la contesa oscillante (2, 1,
  2: quante notifiche?), e un voto che cambia dopo una discussione in sala
  diventa uno strumento di pressione. La tavola non prevede modifica.

### Alternativa 3: effetti automatici sulla gara contesa

**Descrizione**: alla soglia la gara esce da classifiche ed ELO.

- **Pro**: nessun lavoro per l'amministratore.
- **Contro**: due giocatori d'accordo cancellerebbero i risultati di tutti.
  Il committente vuole che decida una persona.

### Alternativa 4: testo libero accanto al voto

- **Contro**: va moderato, e una frase cattiva su una persona è un problema
  che quattro etichette fisse non possono creare.

## Conseguenze

### Positive

- Una reputazione visibile per chi organizza, senza filtri all'ingresso.
- Il rumore (gare finte, gare mai giocate) arriva all'amministratore solo
  quando più persone lo confermano.
- Il calcolo sta in un posto solo e la scheda futura lo riusa.

### Negative

- Aprire una gara conclusa da giudicare porta prima alla pagina del giudizio:
  un passaggio in più per chi voleva guardare la classifica (la croce è lì).
- Le gare di campionato contano per tutti i direttori del campionato: con
  più direttori, ognuno porta lo stesso voto.

### Rischi

- La soglia di 2 e le 24 ore sono scelte di Claude, da confermare col
  committente: stanno in `regole.py` e nella specifica, una riga ciascuna.
- Il confronto «più di 24 ore» usa data e ora scritte dal direttore contro
  l'ora UTC: lo scarto di un fuso è piccolo rispetto alla soglia.

## Note Implementative

- Modello ed enum: `models/giudizio/models.py`; regole: `models/giudizio/regole.py`;
  servizio: `models/giudizio/service.py` (`@transactional(domain="giudizio")`).
- Migration: `migrations/20261220_giudizio_gara.py` (con `created_at` /
  `updated_at`, idempotente): `giudizio_gara`, `gara_contesa`,
  `giudizio_attivazione` e la colonna `gara.completed_at`.
- Route: `routes/player/giudizio.py`; redirect e richiamo in
  `routes/admin/competition/detail.py` e `templates/gara_detail.html`.
- Notifiche: `NotificationType.GARA_DA_GIUDICARE` (dal gestore di
  `CompetitionCompletedEvent` in `models/events/notification_handlers.py`) e
  `NotificationType.GARA_CONTESTATA`.
- Interfaccia: `templates/player/giudizio_gara.html` (le bilie di
  `c7-ballvote` in grande, `c7-ballvote--grande`), profilo
  `templates/components/_player_organizzatore.html`.
- Test: `tests/new/unit/test_giudizio_gara.py`,
  `tests/new/unit/test_giudizio_gara_revisione.py`,
  `tests/new/unit/test_giudizio_gara_rilascio.py`,
  `tests/new/integration/test_giudizio_gara_route.py`.

## Riferimenti

- `docs/redesign-7c/accoglienza/README.md`, «Il giudizio dopo la gara»
- ADR-058 (gara di prova), ADR-062 (lingua di chi riceve), ADR-065 (voto a
  bilie), ADR-074 (conferme), ADR-085 (giocatori non registrati), ADR-089
  (chiunque organizza)

## Emendamento (2026-12-20): la contesa non avvisa più l'amministratore

Il committente ha deciso, con la regola della gara di chi non è ancora
garante (ADR-093), che **la contestazione agisce da sola e non arriva mai
all'amministratore**. Alla seconda segnalazione «la gara non si è giocata» la
gara resta **contesa** — la riga di `GaraContesa` si scrive come prima, una
volta sola, e diventa il fatto che l'ADR-093 legge — ma nessuna notifica
parte: `_avvisa_gli_amministratori` è tolta, e così il testo «l'amministratore
controlla la gara» dal foglio di conferma e dal messaggio dopo l'invio.
`NotificationType.GARA_CONTESTATA` resta nell'enum solo per leggere le
notifiche già scritte.

Cambia anche chi può segnalare. Sulla gara che attende la garanzia la
segnalazione è la **contestazione** dell'ADR-093: la fa ogni iscritto, anche
senza aver giocato una partita, e ha effetti sull'ELO e sui conti di chi
organizza. Sulle altre gare resta quella di questo ADR — chi ha giocato, una
volta, al posto del voto — ed è un fatto senza effetti.

Il voto di chi organizza non conta più i giudizi delle gare in attesa poi
contestate (`_gare_organizzate`): una gara finta con cinque amici che la
votano non deve far diventare garante chi l'ha inventata.

## Emendamento (2026-12-27): la soglia della contesa segue gli iscritti

Due segnalazioni non bastano più: servono almeno due e più della metà dei
registrati che erano in gara (`regole.gara_contesa`). Motivi nell'ADR-093,
emendamento con la stessa data.
