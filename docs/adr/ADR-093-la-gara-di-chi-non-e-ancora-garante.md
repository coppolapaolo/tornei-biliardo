# [093] La gara di chi non è ancora garante: l'ELO aspetta sette giorni, la contestazione agisce da sola

**Data**: 2026-12-20
**Stato**: Accepted
**Decisori**: il committente (regola), Claude (disegno)

## Contesto

Con l'ADR-089 chiunque organizza una gara singola, senza approvazione. Il
freno della prima gara — una gara aperta alla volta, tre iscritti veri —
ferma il rumore di chi crea gare e non le gioca, ma non ferma la gara
**finta**: un organizzatore che iscrive d'ufficio giocatori veri, o giocatori
non ancora registrati, e scrive risultati mai giocati, sposta l'ELO di
persone che non c'erano.

Il committente ha deciso il 2026-12-20 di non togliere le iscrizioni
d'ufficio né i giocatori non registrati alla prima gara — servono a chi
organizza davvero, e molti giocatori non usano l'app — e di difendersi col
**tempo** e con la **contestazione**, senza passare dall'amministratore:

1. chi organizza da sé diventa **garante** quando il suo voto è visibile,
   cioè da 5 giudizi (ADR-091). Da lì le sue gare contano subito;
2. le partite della gara di chi non lo è ancora non muovono l'ELO per 7
   giorni dalla conclusione; poi diventano definitive **da sole**, anche per
   chi non apre mai l'app — vale il silenzio, non la conferma, che il
   committente ha escluso esplicitamente;
3. la contestazione è «non ho giocato», il gesto del giudizio; la fa ogni
   iscritto, in qualunque momento. Le partite di chi contesta escono dal suo
   profilo e dall'ELO, anche dei suoi avversari in quelle partite;
4. con due contestazioni la gara è contestata: la vede chiunque, non conta
   per l'ELO di nessuno, non conta fra le gare organizzate;
5. classifica, podio e campionato non si toccano mai;
6. nessun avviso all'amministratore (emendamento all'ADR-091).

Vincoli tecnici: niente scheduled task da configurare a mano in produzione;
tre processi web, quindi niente stato in memoria (ADR-057); l'ELO dipende
dall'ordine, e il ricalcolo da zero (`scripts/recalc_elo`) deve dare lo
stesso risultato del vivo; il livello di certificazione si decide solo in
`models/certificazione.py` (ADR-083) e cosa entra nell'ELO solo in
`RatingEligibility` (ADR-049).

## Decisione

**Tre colonne sulla gara, un modulo, e l'ELO che entra alla scadenza.**

- `Gara.attende_garanzia` si **fissa all'avvio** (`StateService.
  start_playing`): la gara attende se ha un titolare e nessuno dei titolari è
  garante (`e_garante`: amministratore, direttore nominato da un
  amministratore, o voto visibile). Non si rilegge dopo, nello spirito
  dell'ADR-075.
- `Gara.garanzia_fino_al` si fissa alla **conclusione** (`StateService.
  complete`): `completed_at` più 7 giorni, una volta sola.
- Lo **stato** si calcola dall'orologio (`stato_della_gara`): garantita, in
  attesa (in corso o prima della scadenza), definitiva, contestata (riga di
  `GaraContesa`). Statistiche e pagine lo leggono senza che nessuno scriva
  niente alla scadenza.
- `RatingEligibility.exclusion_reason` ha tre motivi nuovi —
  `GARANZIA_IN_ATTESA`, `GARA_CONTESTATA`, `NON_GIOCATA` — e li chiede a
  `models/organizzatore/garanzia.py`. Valgono per tutti e tre i pool: per 7
  giorni l'ELO non si muove in nessuna vista.
- L'unica cosa da **scrivere** alla scadenza è l'ELO. Lo fa
  `rendi_definitive`, chiamato da un `before_request` (una lettura con
  indice; scrive solo se c'è una gara da prendere) e, fuori da una richiesta,
  dall'handler dell'ELO prima di ogni partita. Ogni gara si prende con
  `UPDATE gara SET elo_definitivo_at = … WHERE id = … AND elo_definitivo_at
  IS NULL`: dei tre processi la applica uno solo.
- **Stesso ELO del ricalcolo.** Dal vivo una gara definitiva entra prima di
  qualunque partita elaborata dopo la scadenza, perché ogni richiesta passa
  prima dal `before_request`. Il ricalcolo la rigioca nello stesso punto:
  `momento_elo` mette le sue partite alla scadenza — o alla loro chiusura se
  posteriore, come una gara riaperta — e a pari momento per id, sia nel pool
  competitivo sia nei due larghi. Un test confronta l'ELO del vivo con
  `recalculate_all_pools` su una sequenza con partite prima e dopo la
  scadenza, e fallisce se l'ordine si perde.
- **Contestazione.** È `GiudizioService.segnala_non_giocata`; sulla gara in
  attesa la può fare ogni iscritto (`puo_contestare`). Durante l'attesa non
  c'è niente da disfare: le partite non sono entrate, e alla scadenza
  `RatingEligibility` le lascia fuori. Dopo la scadenza l'ELO **si rigioca da
  capo** nei tre pool (`dopo_una_contestazione`), perché un delta in mezzo a
  una storia non si sottrae.
- **Livello.** La partita di una gara in attesa o contestata resta di
  livello *Torneo*: l'ELO è una regola diversa dal livello, come per il
  walkover. Chi ha contestato non vede più quelle partite in nessuna vista
  (`livello_di_partita_per` → nessun livello; `partite_della_vista` per le
  query SQL come i runout). Lo storico segna la riga «In attesa fino al …» o
  «Gara contestata».
- **Conti di chi organizza.** `condizione_non_contestata` toglie la gara in
  attesa poi contestata da `gare_organizzate`, dalla prima gara
  (`_hanno_portato_a_termine`) e dal voto (`_gare_organizzate` del
  giudizio).

## Alternative Considerate

### Alternativa 1: decidere l'attesa alla conclusione

**Descrizione**: com'era nella richiesta, fissare «in attesa o no» quando la
gara si conclude.

- **Pro**: chi diventa garante durante la gara la vede contare subito.
- **Contro**: le partite chiudono durante la gara, e l'ELO si muove alla
  chiusura di ciascuna. Senza sapere già allora se la gara attende,
  andrebbero trattenute e poi applicate alla conclusione: il ricalcolo,
  che le mette alla loro chiusura, darebbe un ELO diverso dal vivo. Fissarlo
  all'avvio tiene la regola senza eccezioni; il caso perso — garante a gara
  in corso — è raro e solo più prudente.

### Alternativa 2: livello *In attesa* durante l'attesa

**Descrizione**: le partite della gara in attesa a livello *In attesa*, come
le sfide firmate da uno solo; il pool della vista *Tutte* le conta subito.

- **Pro**: un pool per vista senza eccezioni (ADR-083).
- **Contro**: nella vista predefinita le partite appena giocate sparirebbero
  per una settimana, a tutti — «dove sono le mie partite di ieri?» — e una
  contestazione nei 7 giorni avrebbe qualcosa da disfare nel pool *Tutte*,
  contro la regola «entro i 7 giorni non c'è niente da disfare». L'ELO
  sospeso con livello invariato ha già un precedente: il walkover.

### Alternativa 3: uno scheduled task giornaliero

**Descrizione**: un task che rende definitive le gare scadute.

- **Pro**: lavoro fuori dalle richieste.
- **Contro**: da configurare a mano su PythonAnywhere, escluso dai vincoli; e
  fra la scadenza e il giro del task le partite elaborate nel frattempo
  entrerebbero prima, dando un ELO diverso dal ricalcolo.

### Alternativa 4: conferma esplicita dei giocatori

Esclusa dal committente: molti giocatori non usano l'app, e non devono
perdere gare legittime.

## Conseguenze

### Positive

- Una gara finta non sposta l'ELO di nessuno per una settimana, e due
  iscritti la spengono per sempre, senza amministratore.
- Per i direttori di oggi e per l'amministratore non cambia niente: le loro
  gare non attendono, e la segnalazione sulle loro gare resta senza effetti.
- Nessun dato si muove alla scadenza tranne l'ELO, scritto una volta.

### Negative

- Una richiesta su molte paga una query in più (lettura con indice); quella
  che trova una gara scaduta applica il suo ELO.
- Una contestazione dopo l'attesa ricalcola l'ELO di tutti: costoso quanto
  un'unione di account, che fa lo stesso.

### Rischi

- Due processi che prendono la stessa gara: il secondo trova la riga già
  presa o riceve `database is locked`; in entrambi i casi non applica niente,
  e un errore nel `before_request` si scrive nel log senza rompere la pagina.
- Una partita chiusa da uno script fra la scadenza e la prima richiesta:
  l'handler fuori richiesta rende definitive le gare prima di lei.

## Note Implementative

- Regole e stato: `models/organizzatore/garanzia.py` (`GIORNI_DI_ATTESA`,
  `GIUDIZI_PER_ESSERE_GARANTE`); la soglia della contesa in
  `models/giudizio/regole.py` (`gara_contesa`).
- Migration: `migrations/20261221_garanzia_della_gara.py`.
- ELO: `models/rating/eligibility.py`, `models/rating/calculation_service.py`
  (ordine dei ricalcoli), `models/rating/event_handlers.py`, `app.py`
  (`rendi_definitive_le_gare_in_attesa`).
- Livello: `models/certificazione.py` (`livello_di_partita_per`,
  `partite_della_vista`), `models/player/history_service.py`,
  `models/player/runout_stats.py`.
- Interfaccia: `templates/components/_gara_garanzia.html` (pagina della gara,
  anche quella del direttore), `templates/components/_garanzia_pastiglia.html`
  (storico e partite recenti), `templates/player/giudizio_gara.html`.
- Test: `tests/new/integration/test_garanzia_della_gara.py`,
  `tests/new/unit/test_specifiche_conformita.py`
  (`TestLaGaraDiChiNonEAncoraGarante`).

## Emendamento (2026-12-27): serve più della metà degli iscritti registrati

La soglia fissa di due contestazioni si raggiungeva con due account aperti
apposta: pochi minuti di lavoro per spegnere una gara vera, e a rimetterci era
chi organizzava per la prima volta. Ora servono **almeno due contestazioni e
più della metà degli iscritti registrati**, senza chi organizza o dirige.

- Segnalazioni e registrati si contano sulle **stesse persone**
  (`registrati_in_gara`): iscritti effettivi e chi ha giocato. Chi era in lista
  d'attesa può ancora togliere le proprie partite, ma non spegne la gara.
- Ognuno toglie sempre le **proprie** partite da solo: una gara finta resta
  senza effetti per chi la smentisce, anche quando la metà non si raggiunge.
- La soglia è una sola anche per le gare dei garanti, dove la contesa resta un
  fatto senza effetti (ADR-091).
- Le gare già contestate restano come sono: `GaraContesa` è un fatto scritto.

**Alternativa scartata**: contare solo contestazioni di persone «conosciute»,
dentro un sistema di gradi di fiducia che toccava anche ELO e garanti. Il
committente l'ha giudicata eccessiva per una community che deve ancora prendere
piede: una regola si aggiunge pesando quanto costa il dispetto a chi lo fa, che
cosa gli frutta e chi danneggia. Gonfiare il proprio ELO costa ore, frutta poco
e si corregge con un ricalcolo; spegnere la gara di un altro costava minuti.

## Riferimenti

- SPECIFICHE.md, «Chi organizza una gara» → «La gara di chi non è ancora
  garante», e la tabella dei livelli di certificazione
- ADR-049 (eleggibilità ELO), ADR-057 (niente stato in memoria), ADR-075
  (regole fissate), ADR-083 (livelli), ADR-089 (chiunque organizza), ADR-091
  (giudizio, emendato)
