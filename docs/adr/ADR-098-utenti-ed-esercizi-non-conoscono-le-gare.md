# [098] Utenti ed esercizi non conoscono le gare

**Data**: 2026-12-25
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Tutti i domini dipendono da `user`: 118 chiavi esterne vanno lì. `user` però
importava a sua volta gare, partite, classifiche e sfide individuali, quasi
sempre dentro le funzioni per non chiudere un ciclo all'avvio. Lo stesso
faceva `challenge`, che ADR-004 dichiara ignaro delle gare: la migrazione era
rimasta a metà.

Con le frecce nei due versi nessuno dei due pacchetti si capisce né si prova da
solo, e chi aggiunge una tabella al torneo deve ricordarsi di posti che stanno
sotto. Per gli esercizi è già successo due volte: `delete_challenge` non
guardava l'esercizio della X, e poi non guardava esami e schede.

## Decisione

1. **La direzione.** `models/user` e `models/challenge` non importano il torneo
   né le sfide individuali, nemmeno attraverso chi le legge insieme
   (`partite`, `player`, `certificazione`). Lo controlla
   `test_confini_dei_moduli.py`, che legge anche gli import locali e non
   ammette eccezioni.
2. **I processi che attraversano tutto stanno sopra.** L'unione di due account
   e il riscatto di un non registrato spostano iscrizioni, partite, classifiche
   ed ELO; l'eliminazione di un account porta via le sue gare di prova: vanno in
   `models/identita/`, che nessun dominio importa.
3. **Le righe restano dove si leggono.** `ClaimRequest` resta in `models/user`:
   parla di utenti e la legge anche la revisione delle sfide. Resta lì anche
   l'attivazione dall'email, che usa token e password e non sposta partite. Gli
   avvisi del riscatto, che servono a entrambi, sono in
   `models/user/avvisi_riscatto.py`.
4. **Chi usa un esercizio lo dichiara.** `models/challenge/usi.py` definisce
   `UsoDegliEsercizi`: quali prove concluse ha, quali voci porta allo storico,
   quali prove del catalogo sono sue, che cosa fa quando l'esercizio si ritira.
   Lo realizzano gli esercizi fra i turni, quello della X e gli esami;
   `models/__init__.py` li registra in un punto solo.
5. **Se un esercizio è usato lo dice lo schema**, non un elenco: ogni chiave
   esterna verso `challenge` conta, tranne quelle delle tabelle che lo
   descrivono (categorie, preferiti, voti, varianti). Una tabella nuova è
   protetta senza che nessuno se ne ricordi.
6. **La prova al posto della X è della gara.** Chi può giocarla, quanto può
   valere e quando arriva in classifica sono regole del torneo:
   `ProvaDellaXService`, in `models/competition/prova_della_x.py`, che per
   aprire la prova chiama `ChallengeService`. `ChallengeAttempt.gara_id` e
   `round_number` restano deprecati e li scrive solo quel servizio, finché le
   statistiche d'uso li leggono.
7. **Ciò che si legge di un giocatore non è l'utente.** Statistiche, runout e
   voci nascoste del profilo stanno in `models/player/`, accanto allo storico.
8. **Il permesso lo dà chi conosce l'oggetto.** `PermissionChecker` risponde
   per ruolo e assegnazioni. Chi gestisce una gara lo dice
   `puo_gestire_gara`, chi ne gestisce i punteggi `puo_gestire_punteggio`, nei
   pacchetti di gara e partita. `User` non ha più quei metodi.
9. **Un avviso è un evento.** Chi diventa direttore pubblica
   `DirectorPromotedEvent`, e il segnale di domanda (ADR-036) lo ascolta: qui
   non serve una risposta, e un guasto non deve fermare la promozione.

## Alternative Considerate

### Alternativa 1: eventi

`user` pubblica «account da unire» e ogni dominio sposta le proprie righe.

- **Pro**: `user` non conosce nessuno.
- **Contro**: l'unione è una transazione sola, con un ordine preciso: le
  iscrizioni si fondono prima di spostare le chiavi, i ricalcoli vengono dopo.
  Il bus cattura gli errori di chi ascolta, e qui un errore deve annullare
  tutto. L'ordine finirebbe nelle priorità degli handler, dove non si legge.

### Alternativa 2: lasciare gli import dentro le funzioni

- **Pro**: nessun file da spostare.
- **Contro**: il ciclo resta e non si vede. Nascondere una dipendenza non la
  toglie.

### Alternativa 3: un pacchetto per processo (`unione`, `riscatto`)

- **Contro**: il riscatto **è** un'unione autorizzata da un altro. Separati, si
  importerebbero comunque.

### Alternativa 4: eventi per chiedere chi usa un esercizio

- **Contro**: qui servono risposte, e il bus non ne dà. Anche per il ritiro di
  un esercizio, dove basterebbe un avviso, un errore di chi ascolta verrebbe
  ingoiato e la gara resterebbe senza la sua copia.

## Conseguenze

### Positive

- `user` si legge senza conoscere gare e classifiche.
- Una dipendenza nuova nella direzione sbagliata fa fallire la CI.

- Cancellare un esercizio non toglie più gli obiettivi di chi si allena, né
  l'esercizio scelto per lo spareggio di una gara: erano altri due posti che
  l'elenco scritto a mano non guardava.

### Negative

- Lo storico e il conto dei giocatori passano da un livello indiretto: per
  sapere chi risponde si guarda la registrazione in `models/__init__.py`.

- Chi cerca l'unione degli account in `models/user` non la trova più:
  `UserService.merge_users` non c'è, e si chiama
  `UserMergeService.merge_users`.

- Chi ha un utente in mano non gli chiede più se gestisce una gara: importa
  `puo_gestire_gara`. Nei template è una funzione globale.

## Riferimenti

- [ADR-004](ADR-004-challenge-gara-decoupling.md): la direzione per gli esercizi
- [ADR-086](ADR-086-riscatto-dei-giocatori-non-registrati.md): il riscatto
- File: `models/identita/`, `models/player/`, `models/competition/direzione.py`,
  `models/match/permessi.py`, `models/user/avvisi_riscatto.py`,
  `models/challenge/usi.py`, `models/competition/usi_esercizi.py`,
  `models/exam/usi_esercizi.py`,
  `tests/new/unit/test_confini_dei_moduli.py`
