# Web App Campionati Biliardo

L'app permette di organizzare Campionati di Biliardo, ma è anche una community che permette ai giocatori di incontrarsi e giocare e mantenere le statistiche di gioco. 

## Tipologie di utenti

La app ha un unico **Admin** configurato nelle impostazioni lato server. Admin non può essere cancellato e non può cambiare la password. L'email di ``admin`` è configurata, come la password nelle impostazioni lato server. **L'utente admin è un utente speciale di sistema e non appare nella lista utenti dell'interfaccia di gestione**, che è dedicata alla gestione dei membri della community (player e director).

Ci sono tre tipologie di utenti:
1. **guest**: l'utente visitatore non loggato
2. **player**: l'utente registrato che può iscriversi ai campionati e alle gare e giocare
3. **director**: il player che ha chiesto e ottenuto di poter diventare direttore di gara. Mantiene tutte le funzionalità del player, ma assume i poteri di ``admin`` limitatamente alla gestione di campionati e di gare create da lui o in cui è nominato _co-direttore_

> **Nota del 2026-12-20 (ADR-089).** Un player diventa **director** anche **da sé**, creando la sua prima gara singola: niente richiesta e niente approvazione (vedi «Chi organizza una gara»). Il campionato resta com'era.

#### Giocatori non ancora registrati

Un **direttore** (o l'admin) e un **istruttore** possono creare un giocatore che non ha un account, scrivendone **nome e cognome**: è chi arriva in sala per giocare senza essersi mai registrato. Lo si crea dall'iscrizione a una gara, **dalla ricerca stessa** — scritto il nome, sotto i risultati compare «Crea «Nome Cognome» come non registrato e iscrivilo», con la prima parola come nome e il resto come cognome, modificabili —, dal modulo della partita di altri due o dall'avvio rapido di una sfida.

- Lo **username** è il nome e cognome; se è già preso si aggiunge un numero: «Mario Rossi (2)».
- **Non entra nell'app**: non ha password, e il login lo rifiuta comunque. Se ha un'**email** — quella che aveva prima di diventare non registrato, o che gli ha scritto l'admin — chi legge quella casella lo **attiva** (vedi «L'attivazione dall'email»).
- **Gioca davvero**: le sue partite contano per classifiche ed ELO come quelle di chiunque. Non è un giocatore fittizio di una prova.
- **Non riceve niente**: né notifiche, né proposte di sfida.
- **Si sfida con l'avvio rapido**: chiunque giochi lo trova fra gli avversari dell'avvio rapido, col segno «non registrato». **Direttori e istruttori — non l'admin —** lo possono anche creare da lì, con nome e cognome; chi non ha uno di questi ruoli sceglie solo un giocatore non registrato che esiste già. La proposta di sfida a lui non si fa: non la potrebbe accettare, e la rivincita con lui è un avvio rapido.
- **Non firma**: nella partita di altri due la sua conferma resta assente, quindi per lui la partita è *In attesa* (vedi «Livelli di certificazione»).
- **La sfida contro di lui si chiude da sola alla fine.** Quando arriva alla distanza — o, nel formato libero, quando chi l'ha aperta tocca «Termina la sfida» — la sfida è **conclusa con la sola firma di chi l'ha aperta**, anche se vince il non registrato: è **registrata da un solo giocatore**, e lo si legge così nella sua pagina, nell'elenco delle sfide e nel profilo. Non aspetta nessuna firma e non blocca nessuno.
- La sfida registrata da uno ha il livello **In attesa**: sta nella vista *Tutte* e non in *Confermate*, perché a garantirla è uno solo, e muove l'ELO di *Tutte* e non quello globale (vedi «Livelli di certificazione»).
- Chi l'ha registrata la può **ritirare** finché nessuno l'ha riconosciuta. Se il punteggio cambia — un triangolo tolto dal referto TPA ancora aperto — torna in corso, e si richiude alla firma successiva.
- Dopo il riscatto, chi l'ha riscattato la **rivede** (vedi «La revisione delle partite»).
- Accanto al suo nome, negli iscritti, nelle classifiche e nel profilo, c'è il segno **«non registrato»**.
- Chi poi si registra lo **riscatta**: le partite passano al nuovo account con la conferma di chi l'ha creato — per i giocatori senza creatore, dei direttori della loro prima gara —, o dell'admin (vedi «Il riscatto»).

_Nota del 2026-11-12 (issue #601)._ Nell'avvio rapido si può scegliere come avversario **ogni giocatore registrato**, oltre ai non registrati: non l'admin, che non gioca. Fino a questa data un registrato compariva solo se aveva sbloccato le sfide individuali, e chi aveva giocato molti tornei senza sbloccarle non si trovava. Lo sblocco decide chi può **avviare** una sfida, non chi può esserne l'avversario: chi viene scelto conferma o rifiuta il risultato come sempre. La **proposta per una data** resta riservata a chi ha sbloccato le sfide, perché va accettata da lì.

_Nota del 2026-12-27, decisa dall'utente (ADR-105)._ **Le funzioni non si sbloccano più**: sfide, esercizi, schede, esami, referto TPA e richiesta dei ruoli sono di chiunque sia registrato, dal primo giorno. Una sfida la avvia e la riceve chiunque, anche come proposta per una data. Un **esercizio** lo crea e lo disegna qualunque registrato, e lo corregge, duplica o toglie solo chi l'ha creato, oltre all'admin. Prima ogni funzione chiedeva partite, livelli o esercizi, e per creare un esercizio serviva essere direttore.

_Regola nuova del 2026-10-17, decisa dall'utente (ADR-085)._

_Nota del 2026-10-19, richiesta dall'utente («quando un direttore di gara iscrive gli utenti alla gara, può contestualmente alla ricerca creare un nuovo utente placeholder e aggiungerlo alla gara?», ADR-085): fino a questa data il modulo stava a parte, sotto la ricerca, e andava aperto e riempito da capo._

_Emendamento del 2026-10-18, deciso dall'utente («l'aggiunta dell'esterno deve essere possibile anche dai match singoli», ADR-085): fino a questa data il giocatore non registrato non era un avversario delle sfide individuali, e chi voleva segnare la propria partita contro di lui non aveva una strada._

_Secondo emendamento del 2026-10-18, deciso dall'utente («quando un match con giocatore aggiunto finisce non deve aspettare la conferma da parte del giocatore aggiunto», ADR-085): fino a questa data la sfida contro un non registrato restava «in attesa del riscatto», e dopo il riscatto aspettava la firma di chi l'aveva riscattato, bloccandolo sulle sfide nuove._

##### Il riscatto

Chi si registra e si riconosce in un giocatore non registrato lo **riscatta**: chiede di prenderne le partite, e qualcuno conferma che è proprio lui.

- Nelle pagine pubbliche, accanto al nome di un giocatore non registrato, c'è **«Sei tu? Riscatta»**. Lo vede chiunque, anche senza account, tranne il giocatore stesso e chi l'ha creato; sparisce quando una richiesta è già in attesa.
- Chi non ha un account sceglie **Accedi** o **Crea un account**: la richiesta parte **da sola appena entra**, senza un secondo gesto.
- Decide **chi ha creato il giocatore**, che lo conosce di persona. Per un giocatore **senza creatore** — quelli presenti prima di questa regola — il creatore si ricostruisce dalla **prima gara** a cui ha partecipato: è chi ce l'ha iscritto, se è un direttore o l'amministratore; altrimenti l'**unico direttore** di quella gara. Se quella gara aveva **più direttori**, decide **uno qualsiasi di loro**. Senza nessuno di questi, o col creatore cancellato, decide l'amministratore.
- L'**amministratore può decidere ogni richiesta in attesa**, anche quelle che toccano a un direttore, se il direttore non risponde: in «Riscatti» le vede tutte, con scritto chi le dovrebbe decidere. La **notifica** però gli arriva solo quando non c'è nessun altro a cui mandarla.
- Chi chiede il riscatto non decide la propria richiesta: se è uno dei direttori che lo confermerebbero, decidono gli altri, o l'amministratore.
- C'è **una sola richiesta in attesa** per giocatore. Dopo un rifiuto se ne può fare un'altra.
- Chi ha chiesto può **ritirare** la richiesta finché aspetta una risposta; nessun altro la ritira (chi decide ha già «rifiuta»). Dopo il ritiro se ne può fare un'altra, anche dalla stessa persona, e chi doveva decidere riceve un avviso. Una richiesta già decisa non si ritira, e una ritirata non si decide.
- Non lo riscatta chi l'ha creato, né l'amministratore, né un altro giocatore non registrato. Un giocatore si riscatta **una volta sola**.
- **Non serve l'email verificata**: chi decide vede nome utente ed email di chi chiede, e se l'email è verificata.
- Se chi decide **conferma**, tutto passa all'account di chi l'ha chiesto: iscrizioni, partite, classifiche ed ELO. Se i due si sono affrontati in una partita, il riscatto si ferma e non sposta niente.
- Chi chiede riceve l'esito; chi decide riceve la richiesta. Le notifiche arrivano nella lingua di chi le legge.
- Nell'onboarding, chi scrive nome e cognome vede i giocatori non registrati che si chiamano come lui, accenti e maiuscole a parte.

_Regola nuova del 2026-10-17, decisa dall'utente (ADR-086): conferma il creatore, l'amministratore per i giocatori senza creatore._

_Emendamento del 2026-10-18, deciso dall'utente (ADR-086): la richiesta si ritira. Prima una richiesta sbagliata teneva fermo il giocatore finché chi decide non la rifiutava._

_Emendamento del 2026-10-19, deciso dall'utente (ADR-086): «per gli utenti esistenti che non si sono mai collegati, non si riesce a risalire a chi è il direttore che li ha creati sulla base della prima gara a cui hanno partecipato? Così quello può confermare i riscatti» e «admin potrebbe essere colui che conferma i riscatti di tutti, nel caso i direttori non lo facciano». Fino a questa data i giocatori senza creatore li decideva solo l'amministratore, e l'amministratore non decideva quelli che un creatore lo avevano. Che con più direttori decida uno qualsiasi di loro, e che l'amministratore riceva la notifica solo come ripiego, sono scelte prese nell'implementazione._

##### L'attivazione dall'email

Un giocatore non registrato che ha un'email si **attiva** da quella casella, senza chiedere il riscatto a nessuno.

- Chi **si registra** con quell'email, o chiede il **recupero password** per quell'email, riceve un link di **attivazione**. Il link vale **24 ore** e **una volta sola**; chiederne uno nuovo spegne quelli di prima.
- Aprendolo sceglie **nome utente e password**. Il giocatore diventa un account normale — non più «non registrato», email verificata — con **tutte le sue partite**: è lo stesso account, non serve nessuna unione.
- **Aver ricevuto l'email è la prova**: non serve la conferma di chi aveva creato il giocatore, né dell'amministratore.
- Se un'altra persona aveva chiesto il riscatto di quel giocatore e la richiesta aspetta ancora, la richiesta si chiude **rifiutata**, decisa dal giocatore stesso; chi l'aveva fatta riceve l'esito, e chi doveva decidere non trova più niente da decidere.
- Un giocatore già riscattato, o cancellato, non si attiva più: il link non vale.

##### La registrazione non rivela gli indirizzi

- La registrazione con un'email **già presente** risponde **esattamente come una registrazione riuscita**: stesso messaggio, stessa pagina dopo, tempi simili. Non nasce nessun account.
- All'indirizzo arriva un'email: per un **account normale** l'avviso che qualcuno ha provato a registrarsi con quell'indirizzo, con i link per accedere e per recuperare la password; per un **giocatore non registrato** il link di attivazione.
- Lo **username** già preso invece si dice: gli username sono pubblici, e il messaggio non parla dell'email.
- Il recupero password risponde allo stesso modo che l'email esista o no.
- Da collegato, cambiando l'email nel profilo, un indirizzo che è già di un altro account si rifiuta, senza dire di chi sia.
- Le email partono nella lingua di chi le riceve.

_Regola nuova del 2026-10-19, decisa dall'utente: «non è compliant con GDPR dire che c'è già un utente con quella email», e il giocatore non registrato con l'email «non va bene che sia bloccato» (ADR-086, emendamento del 2026-10-19). Fino a questa data la registrazione rispondeva «email già in uso», e il recupero password dava al non registrato una password che il login rifiutava. Che una richiesta di riscatto in attesa si chiuda come rifiutata, e che il cambio email da collegato si rifiuti, sono scelte di default prese nell'implementazione: la regola non lo diceva._

##### La revisione delle partite

Chi ha riscattato un giocatore non registrato può **rivedere** le partite che altri avevano registrato contro di lui.

- Approvato il riscatto, riceve un invito — **uno solo**, nella sua lingua — a rivedere le partite. Se non ce n'è nessuna l'invito non parte.
- Da rivedere sono le **sfide individuali registrate da un solo giocatore** contro il non registrato, e le **partite di altri due** in cui il non registrato era uno dei giocatori e che aspettano ancora la sua decisione. Le **partite di gara** restano fuori: le certifica il torneo. Quali partite erano del non registrato si annota quando il riscatto è approvato: una partita di altri due in cui chi ha riscattato era un giocatore **già prima** non è da rivedere, e la decide dalla sua pagina come sempre.
- Nella pagina della revisione sceglie fra tre esiti: **riconoscerle tutte**, **contestarle tutte**, o **contestare solo quelle spuntate** e riconoscere le altre. Le stesse due scelte, una partita per volta, stanno nella pagina di ciascuna sfida.
- Una sfida **riconosciuta** diventa confermata da entrambi: livello *Confermata*, ELO globale.
- Una sfida **contestata resta a chi l'ha registrata**, segnata «contestata»: nelle sue liste e nel suo profilo, al livello *In attesa*, e conta **solo nel calcolo più generale** — vista *Tutte* ed ELO di *Tutte*. Chi l'ha registrata riceve un avviso.
- Per chi l'ha contestata la sfida **sparisce**: dalle sue liste, dal suo profilo e dalle sue statistiche. L'ELO di *Tutte* è una misura a coppie e la conta per tutti e due.
- Nella **partita di altri due** valgono le regole già in vigore: riconoscere è **confermarla per sé**, contestare è **rifiutarla** — e un rifiuto basta, per tutti e due.
- La revisione è **facoltativa e senza scadenza**, e **non blocca** niente: chi non la fa può giocare e proporre sfide. Le partite non rivedute restano come sono, *In attesa*. In «Le mie sfide» un avviso ricorda quante ne restano.

_Regola nuova del 2026-10-18, decisa dall'utente: «se qualcuno riscatta l'utente, allora gli si può chiedere se vuole rivedere tutti i match passati ed eventualmente contestarne alcuni oppure riconoscerli tutti oppure contestarli tutti. I match contestati rimangono all'utente che li ha registrati come contestati e contribuiscono a ELO solo nel calcolo più generale» (ADR-086). Che la contestata sparisca per chi l'ha contestata, e che le non rivedute restino come sono senza scadenza, sono scelte di default prese nell'implementazione: la regola non lo diceva._

_Nota del 2026-10-18 (sera): fino a questa data la pagina della revisione mostrava **tutte** le partite di altri due che aspettavano una decisione di chi aveva riscattato, comprese quelle in cui era un giocatore dall'inizio, perché dopo l'unione non restava traccia di quali fossero del non registrato. Ora si annotano all'approvazione. Per i riscatti approvati prima la traccia non si può ricostruire: lì da rivedere restano le sole sfide registrate da uno — che si chiudono così solo contro un non registrato, quindi vengono per forza dal riscatto — e le partite di altri due si decidono dalla pagina di ciascuna._

## Campionati

La app permette di organizzare campionati. ``admin`` o un utente ``director`` possono creare nuovi campionati. Un **campionato** è una collezione di ``n`` **gare**, con una **classifica** complessiva. 
Un **campionato** può avere anche dei **playoff** che possono essere giocati alla fine del **campionato** (dopo che si è conclusa l'ultima **gara** del campionato). La logica dei **playoff** può essere di tipo diverso e viene impostata da ``admin`` o da un utente ``director``. 

> **Nota (2026-09-14).** Le **gare previste** di un campionato sono quelle della stagione: la gara di playoff **non è una di queste**, è la conclusione. Ogni conteggio mostrato — pagina del direttore, vetrina, tessere, elenchi — conta le gare regolari e aggiunge la finale a parte: «5 gare + finale», «2 di 2 · finale». Una gara è di playoff se è collegata a una configurazione dei playoff, non per il nome. Fino a questa data la finale finiva nel numeratore e la pagina del direttore scriveva «3 di 2».

``admin`` o un utente ``director`` creano, modificano e cancellano un **campionato**. Non sempre le modifiche e le cancellazioni sono possibili: ad esempio, se una **gara** è in itinere (i giocatori stanno giocando le partire della **gara**) allora non è possibile modificarla. 

> **Nota (2026-09-29, ADR-075).** Fino a questa data una **gara** non si poteva modificare appena aveva **un** iscritto, anche prima di cominciare: la finale dei playoff, che nasce con gli iscritti dentro, non si correggeva mai. Ora una gara si modifica **fino all'avvio del primo turno**, anche con gli iscritti, e ogni modifica resta nella sua **storia delle modifiche** (chi, quando, cosa, motivo facoltativo). **A gara avviata** (aggiornato il 2026-09-29) si cambiano ancora la logistica — nome, data, ora, sala, quota, descrizione — che vale subito, e le **regole di gioco** — distanza, «al N» o «esattamente N», disciplina, chi apre, chi spacca, handicap e categorie, dispari, ritiri, anche per singolo turno non ancora avviato — che valgono **dal turno successivo**: i match già nati hanno le regole fissate. La **struttura** (strategia, numero di turni, sistema di classifica, primo turno, set, anti-reincontro, opzioni del tabellone, minimo e capienza) si cambia solo annullando l'avvio. Con la strategia casuale, dove tutti i turni nascono all'avvio, le regole di gioco restano quelle dell'avvio. Lo spareggio si cambia finché non è cominciato. Il dettaglio sta in [`docs/usecases/regolamento-di-gara.md`](../usecases/regolamento-di-gara.md) e in `models/competition/campi_modificabili.py`.

Nel caso di cancellazione di un **campionato** con alcune **gare** già giocate, si opera un _soft delete_ e i **match** giocati vengono mantenuti per le **statistiche** personali dei vari **player**.
Un **campionato** può avere 0 o più direttori di gara. Se ne ha zero allora viene gestito dall'``admin``. 

### Stati di un campionato

Lo stato di un campionato non è un dato salvato: si **calcola** dalle sue gare e
da `terminated_at`, l'istante in cui il direttore lo chiude consolidando la
classifica generale. Le due domande sono distinte e vanno tenute distinte:
«si può ancora giocare?» e «il direttore ha chiuso?».

| Stato | Etichetta mostrata | Vale quando |
|---|---|---|
| `SETUP` | Setup | non c'è ancora niente di aperto |
| `REGISTRATION_OPEN` | Iscrizioni aperte | almeno una gara raccoglie iscrizioni **adesso**: è nella fase iscrizioni *e* la finestra è aperta |
| `IN_PROGRESS` | In corso | almeno una gara si sta giocando, **oppure** restano gare da creare rispetto a quelle pianificate, **oppure** il campionato è già cominciato (qualche gara conclusa) e ne restano da giocare |
| `AWAITING_CLOSURE` | **In attesa di chiusura** | tutte le gare previste sono finite, ma `terminated_at` è NULL: la classifica generale **non è consolidata** |
| `AWAITING_PLAYOFF` | **In attesa dei playoff** | il direttore ha chiuso, e restano playoff da giocare |
| `COMPLETED` | Completato | non c'è più niente da giocare: nessun playoff previsto, o tutti conclusi |

Cinque regole, e la ragione di ciascuna:

1. **`COMPLETED` è l'unico stato finale.** Fino alla issue #242 copriva anche
   «gare esaurite ma nessuno ha premuto Termina»: due situazioni diverse sotto
   la stessa parola, e chi guardava l'elenco non poteva distinguerle.
2. **Ogni etichetta constata un fatto, nessuna impartisce un ordine.** Il badge
   non lo legge solo il direttore: lo vedono il giocatore iscritto e il
   visitatore anonimo, nella lista pubblica e in homepage. Per questo lo stato
   nuovo si chiama «In attesa di chiusura» e non «Da chiudere», che sarebbe un
   promemoria rivolto a qualcun altro. I due stati non finali dicono **che
   cosa** si sta aspettando, e letti in fila sono una scala:
   *In attesa di chiusura → In attesa dei playoff → Completato*.
3. **`AWAITING_CLOSURE` non è uno stato terminale.** Un campionato che lo porta
   resta fra gli **attivi** nella dashboard del direttore ed è elencato fra
   quelli «in corso» nella lista pubblica. È così che il pulsante «Termina»
   torna sotto gli occhi di chi deve premerlo, invece di finire in archivio.
4. **«Raccoglie iscrizioni» è una domanda sull'orologio, non sulla colonna.**
   `status = INSCRIPTION` dice che la gara è *nella fase* delle iscrizioni;
   quando la finestra si apre lo dicono `inscription_start` e
   `inscription_end`. Fino al 2026-09-04 il campionato guardava la sola colonna
   e la gara la finestra, quindi nella stessa schermata il campionato mostrava
   «Iscrizioni aperte» e le sue due gare «Iscrizioni programmate» — visto in
   produzione. La distinzione la fa già `Gara.get_real_status()`, ed è a lui che
   va chiesta invece di riscriverla una terza volta.
5. **Un campionato cominciato non torna in Setup.** Quando le gare giocate
   stanno alle spalle e la prossima non ha ancora aperto le iscrizioni, nessuna
   delle prime tre righe della tabella si applicava e lo stato cadeva su
   `SETUP`: il campionato sarebbe passato da «Campionati in corso» a «in
   preparazione» a metà stagione. Da qui il terzo ramo di `IN_PROGRESS`,
   aggiunto il 2026-09-04 insieme alla regola 4.

> **Nota storica (2026-08-29).** Lo stato che oggi si chiama `AWAITING_PLAYOFF`
> si chiamava `TERMINATED`, etichetta «Terminato», e significava il contrario di
> quello che sembrava: non «finito», ma «chiuso, con i playoff ancora da
> giocare». In italiano *terminato* suona più definitivo di *completato*, cioè
> l'opposto della semantica del codice, e la pagina del campionato mostrava le
> due parole a pochi pixel di distanza. Il **valore** persistito nelle URL resta
> `terminated`; è cambiato il nome del membro, come già fatto per `MatchStatus`.

## Gare

Una **gara** è parte di un **campionato**. È formata da uno o più **turni** e da zero o più **challenge**. Il numero di turni e di challenge di default dipende dal toreno a cui appartiene la gara. 
Durante un **turno** i giocatori vengono abbinati e giocano un **match** sulla base del risultato del **match** si ottiene una **classifica** di **turno**. 
La app permette anche ad ``admin`` o un utente ``director`` di organizzare **gare _standalone_**. Una **gara _standalone_** è una **gara** non collegata ad un **campionato**. Una **gara _standalone_** può avere zero o più direttori di gara. Se non ha direttori di gara allora viene gestita da ``admin``. 

#### Chi organizza una gara

_Regola del 2026-12-20, decisa dal committente (ADR-089, `docs/redesign-7c/accoglienza/README.md`). Sostituisce «partecipato a ≥2 gare, poi approvazione» di GAMIFICATION_V3 §8._

- **Niente approvazione.** Qualunque player registrato che ha finito l'onboarding può creare una **gara singola** e ne diventa il **direttore di gara**: il ruolo di director lo prende da sé, nel momento in cui crea la gara. Il **campionato** resta senza approvazione (_confermato il 2026-12-20: da rivedere insieme alla gamification_): chi il ruolo l'ha preso da sé lo crea dopo **tre gare organizzate** — non annullate, non cancellate, non di prova —, e la regola vale sul server, non solo sul pulsante. Chi il ruolo l'ha avuto da un amministratore crea campionati come prima. Un giocatore non ancora registrato non organizza.
- Chi non ha ancora **portato a termine** una gara — cioè diretto una gara **conclusa**, non annullata e non di prova, singola o di campionato — è **alla prima gara**. Finché lo è:
  1. la sua gara porta l'etichetta **«PRIMA GARA»**, accanto a chi organizza, nella pagina della gara e negli elenchi;
  2. può avere aperta **una sola gara singola alla volta** (aperta = né conclusa né annullata);
  3. la gara **si gioca solo da 3 iscritti** in su: l'avvio resta spento, e la pagina della gara dice «Con 3 iscritti la gara si gioca» col conto. Se il minimo della gara è più alto, vale quello (l'eliminazione diretta ne chiede comunque 4). _Era 4 fino al 2026-12-20, quando il committente l'ha abbassato a 3._
- Nei 3 iscritti contano **anche i giocatori non ancora registrati** (ADR-085) creati e iscritti da chi organizza: una gara si può fare anche solo con loro. _Decisione del committente del 2026-12-20, che corregge la scelta dell'implementazione per cui contavano solo gli account veri._
- Le **gare di prova** (ADR-058) non contano in nessuno di questi conti e non sono limitate. **Creare una prova non dà il ruolo di director** (_decisione del 2026-12-20_): chi ha solo prove resta player e la sua home resta quella del giocatore, ma la prova la dirige lo stesso fino in fondo — la apre, la popola, la avvia, ne segna i punteggi, la elimina. Il ruolo lo dà la prima gara vera.
- È **esente** chi il ruolo di director l'ha avuto da un amministratore — approvazione della richiesta o nomina diretta —, e lo è l'amministratore: quell'approvazione era la garanzia che la prima gara sostituisce. _Scelta presa nell'implementazione, da confermare._

##### La gara di chi non è ancora garante

_Regola del 2026-12-20, decisa dal committente (ADR-093). Vale solo per le gare di chi il ruolo di director l'ha preso da sé: per i direttori nominati da un amministratore e per l'amministratore non cambia niente._

Le iscrizioni fatte dal direttore e i giocatori non ancora registrati restano permessi anche alla prima gara. La difesa contro le gare finte è il tempo e la **contestazione**, che agisce da sola e non arriva all'amministratore.

- Chi organizza da sé diventa **garante** quando il suo voto è visibile, cioè da **5 giudizi** (la soglia del voto, «Il giudizio dopo la gara»). Da lì le sue gare contano subito, come quelle di un direttore nominato.
- La gara di chi non è ancora garante **attende la garanzia**. Lo si decide quando la gara **parte** e non si rilegge dopo: chi diventa garante a gara in corso non cambia quella gara.
- Le partite di una gara in attesa **non muovono l'ELO**, in nessuna delle tre viste, finché la gara è in corso e per **7 giorni** dalla conclusione. Passati i 7 giorni senza che la gara sia contestata diventano **definitive da sole**, anche per chi non apre mai l'app: vale il silenzio, non la conferma. Da quel momento entrano nell'ELO, al momento della scadenza.
- La **contestazione** è «non ho giocato», il gesto del giudizio. La fa ogni **iscritto** alla gara, a gara conclusa, **in qualunque momento**, anche senza aver giocato una partita; non chi la organizza o la dirige, non un giocatore non registrato. Le partite di chi contesta, in quella gara, **non contano nel suo profilo** — né ELO né statistiche — e **non muovono l'ELO** dei suoi avversari in quelle partite. Entro i 7 giorni non c'è niente da disfare; dopo, l'ELO si ricalcola da capo.
- Quando contestano **almeno 2** iscritti, e **più della metà di quelli registrati** — senza contare chi organizza o dirige —, la gara è **contestata**: chiunque la apra lo legge, non conta per l'ELO di nessuno e **non conta fra le gare organizzate** — non fa uscire dalla prima gara, non vale per il campionato dopo tre gare, e i suoi giudizi non fanno diventare garanti. _Nota del 2026-12-27: fino a quella data bastavano 2 contestazioni, e due account qualsiasi spegnevano la gara di chi aveva appena cominciato a organizzare. Regola del committente (emendamento all'ADR-093). Chi è rimasto in lista d'attesa o si è ritirato prima di giocare non conta né fra i registrati né fra chi contesta. Le gare già contestate restano come sono._
- La **classifica** della gara, il **podio** e il **campionato** non si toccano mai.
I **player** si iscrivono/disiscrivono alle **gare**, quando le iscrizioni sono aperte. ``admin`` o un utente ``director`` apre le iscrizioni definendo data di inizio e fine. La fine delle iscrizioni deve essere antecendente alla data e ora di inizio della gara. 
Una **gara** si svolge in una **sala biliardi** con una data e ora di inizio. 

> **Nota (2026-12-27, ADR-102).** Una sala che non c'è ancora la aggiunge chi organizza la gara, con la sua **città**, e da quel momento la può scegliere chiunque: non serve che l'amministratore la verifichi. Una sala è **un nome più una città**: lo stesso nome nella stessa città, a parte maiuscole e spazi, è la stessa sala. Fra le **sale vicine** una sala aggiunta così compare quando ci si è giocato, cioè dopo una gara conclusa o una sfida confermata; prima si vede solo la sua gara. Finché la sala non ha un gestore, la sua scheda la corregge chi l'ha aggiunta. Una gara di prova non aggiunge sale.

> **Nota (2026-12-28, ADR-102).** Una sala senza **gestore** la gestisce, da subito, chi dice di gestirla: nessuno approva. Se un gestore c'è, la richiesta va **a lui**, che passa la sala o rifiuta; chi gestisce può lasciarla quando vuole, e allora torna libera. L'amministratore può rispondere al posto del gestore e togliere un gestore. **Ogni modifica alla scheda** di una sala, compreso chi la gestisce, **resta scritta** con chi, quando e che cosa: tutti vedono chi l'ha toccata per ultimo, chi può correggerla vede tutta la storia.

> **Nota (2026-12-30, ADR-102, emendamento).** Nel confronto fra due nomi di sala contano **solo lettere e cifre**: «Bingostar», «Bingo-Star» e «bingo star» sono la stessa sala, nella stessa città. Che gli spazi non contassero era già scritto qui sopra, ma il codice toglieva solo quelli doppi, e «Bingostar» era un'altra sala; trattini, apostrofi e accenti si aggiungono adesso. Se si scrive un nome che somiglia a una sala dell'elenco, il modulo la propone sotto il campo, e non blocca niente.

> **Nota (2026-12-30, ADR-130).** L'amministratore **unisce** un doppione alla sala vera: gare, sfide, campionati, esami e disponibilità passano alla sala che resta, la cui scheda non cambia, e il doppione sparisce. Il gestore del doppione passa solo se l'altra sala non ne ha uno. L'unione resta scritta nella storia della sala che resta, e non si annulla. Una sala **si cancella** solo se nessuna gara, sfida, campionato o esame la usa; dove si è giocato si disattiva.

La **gara** ha un numero minimo e massimo di iscritti (opzionali) e una quota di iscrizione in euro.

> **Nota (2026-10-06, ADR-079).** Oltre alla quota unica, una **gara singola** o un **campionato** può avere un **listino delle quote per categoria** (es. «Serie A 30 € · Serie B e C 20 € · Amatori 15 €»). Ogni voce è una **categoria** della competizione: scriverla nel listino la crea, toglierla la toglie dal listino senza cancellarla. Il listino di un campionato vale per tutte le sue gare. È **solo informazione**: si mostra al posto della quota unica dove la quota si vede, ordinato dalla quota più alta alla più bassa e, a parità di quota, in ordine alfabetico; la categoria la assegna il direttore, quindi il giocatore vede il listino e non «la sua» quota. Niente incasso, niente «ha pagato». Le categorie così esistono **anche senza handicap**, e lì non cambiano niente per l'ELO: la categoria pesa sull'ELO solo nelle gare con handicap. Ogni cambio del listino resta nella storia delle modifiche.
Una **gara** con un masssimo di iscritti ha anche una **lista di attesa**. I giocatori che si iscrivono alla **gara** dopo che il massimo numero è stato raggiunto vengono messi in coda. Se uno degli iscritti si disiscrive, viene iscritto il primo della lista d'attesa e gli viene inviata una notifica. 

> **Nota (2026-09-29, ADR-075).** Lo stesso vale quando il direttore **alza la capienza** prima dell'avvio: entrano dalla lista d'attesa, in ordine, tanti giocatori quanti sono i posti nuovi, ciascuno con la sua notifica. Fino ad allora la lista si muoveva solo quando qualcuno si toglieva.

> **Nota (2026-09-16).** La finestra di iscrizione vale per i **giocatori**. Il direttore iscrive e toglie un giocatore **anche a iscrizioni chiuse**, finché la gara non è avviata: chi arriva in sala senza essersi iscritto in tempo entra lo stesso, e chi avvisa che non viene si toglie. Un'iscrizione fatta dal direttore resta riconoscibile — «iscritto da X» nell'elenco, come «registrato da X» per gli inviti ai playoff — e rispetta posti e parità come tutte le altre: oltre il massimo si va in lista d'attesa anche se a iscrivere è il direttore. Nasce dal campionato 4 (15/09/2026), dove la finale è finita in una gara a parte perché nessuno poteva più aggiungere chi si era presentato.

Una gara ha una **strategia di abbinamento** tra turni, una policy per definire l'abbinamento del primo turno (ad esempio casuale oppure sulla base della classifica) e una policy per la gestione del numero dispari di giocatori (NO, Bye, Bye+Challenge, Bye+N rack, o Trio). Tutti questi valori hanno un default che dipende dal campionato a cui appartiene la gara.

Una gara ha un **sistema di classifica** che può essere RACK (rack totali vinti), WINS (match vinti + differenza rack), POINTS (punti per risultato: vittoria, pareggio, sconfitta) o POSITION (punti per posizione nel tabellone). Il sistema di classifica determina i vincoli sulle altre opzioni (distanza, multi-set, gestione dispari). Vedi [CLASSIFICATION_SYSTEM.md](CLASSIFICATION_SYSTEM.md) per i dettagli completi.
Una gara ha una **classifica** finale con un eventuale meccanismo per definire gli spareggi. Ad esempio una gara potrebbe definire gli spareggi solo per le prime tre posizioni con uno "_spot shot rally_": se nelle prime tre posizioni ci sono 2 o più giocatori pari merito, allora si affrontano in una **challenge** di tipo spot shot. Un altro tipo di spareggio potrebbe essere un match con un solo rack. 
Una **gara** ha una **policy per il forfait** il cui valore di default è definito dal campionato. La policy definisce come trattare un giocatore che ha dichiarato forfait negli abbinamenti e nei match successivi:
- **EXCLUDE**: il giocatore viene eliminato dagli abbinamenti futuri (ma resta in classifica con i punti accumulati). Se questo cambia la parità dei giocatori, si applica la gestione dispari configurata. Nel **girone all'italiana** invece chi viene escluso resta al suo posto nel calendario, e il suo avversario dei turni successivi **vince a tavolino**, come contro un forfait: vittoria e rack pieni fino alla distanza di quel turno. Se l'escluso era chi riposava in quel turno, o se sono esclusi tutti e due i giocatori di una coppia, quel posto non produce nessun match (nota del 2026-10-11 qui sotto, «Turno»).
- **FORFEIT**: il giocatore rimane negli abbinamenti e fa vincere per forfait i giocatori che capitano con lui (con rack pieni fino alla distanza).

Nel match in cui avviene il forfait, l'avversario vince tutti i rack rimanenti fino alla distanza. Nel trio, gli altri due giocatori vincono i rack rimanenti.

### Il giudizio dopo la gara

> **Nota (2026-12-20, ADR-091).** Regole nuove, dal progetto dell'accoglienza (`docs/redesign-7c/accoglienza/`).

A gara **conclusa**, ogni giocatore registrato che ci ha giocato almeno una partita finita (la X non conta) dà **un giudizio** sulla gara: un **voto da 1 a 5**, disegnato a cinque bilie, più etichette facoltative prese da un vocabolario fisso — *Puntuale*, *Ben organizzata*, *Tavoli a posto*, *Bel clima*. Al posto del voto può dire **«La gara non si è giocata»**, e la pagina chiede conferma prima di registrarlo.

- **Un giocatore, un giudizio per gara**, e un giudizio dato non si cambia.
- Non giudica chi **organizza o dirige** la gara (titolari, co-direttori, amministratori), non si giudicano le **gare di prova**, e non giudicano i **giocatori non ancora registrati**.
- A gara conclusa chi può giudicarla riceve una notifica nell'app, nella sua lingua. Niente email. _Nota del 2026-12-29 (ADR-114): fino a questa data anche «niente notifiche push»; ora ogni notifica arriva anche sul telefono a chi ha attivato gli avvisi._
- Il **voto di chi organizza** è la media dei voti delle gare di cui è titolare (gare singole che ha creato, gare dei campionati che dirige) e si mostra solo da **5 giudizi** in su: prima si legge quanti ne mancano. Si calcola, non si salva.
- Quando almeno **2** giocatori, e **più della metà di quelli registrati** (nota del 2026-12-27, «La gara di chi non è ancora garante»), dicono che la gara non si è giocata, la gara è **contesa**. Nessun effetto su classifiche e podio. _Nota del 2026-12-20 (ADR-093): fino a quella data la contesa mandava una notifica all'amministratore, che poi decideva. Tolta: la contestazione agisce da sola. Sulla gara di chi non è ancora garante dirlo lo può ogni iscritto e ha gli effetti di «La gara di chi non è ancora garante»; sulle altre gare resta un fatto senza effetti._
- Nel profilo di chi organizza compaiono le gare dirette fino alla fine, le gare **non disputate** — mai avviate (né annullate) con la data passata da più di **24 ore** *(scelta da confermare)* — e il voto. Anche le non disputate si calcolano.
- Un giudizio non tocca l'ELO.
- Si giudicano solo le gare **concluse dopo l'arrivo del giudizio** su quel database: conta il momento in cui la gara è stata conclusa, non la sua data in calendario. Una gara conclusa prima — o di cui il momento della conclusione non è registrato, come tutte quelle chiuse prima di questa funzione — non reindirizza al giudizio, non mostra il richiamo, non manda la notifica, e non accetta né voti né segnalazioni. _Nota del 2026-12-20: decisione del committente. Il confine non è una data scritta nel codice ma il momento in cui la migration porta la funzione su quel database (ADR-091)._

### Segnalare un contenuto

> **Nota (2026-12-27, ADR-109).** Regole nuove, approvate dal committente.

Sale, gare, esercizi e nomi delle persone hanno il comando **«Segnala»**.

- Un contenuto segnalato da **3 persone diverse**, con l'email verificata, è **nascosto**: la sala esce dagli elenchi e dalle sale vicine, la gara dagli elenchi (gli iscritti e chi la dirige la vedono come prima), l'esercizio dal catalogo; al posto del nome compare «Giocatore» con un numero.
- **Una persona segnala un contenuto una volta sola**, e non segnala i propri.
- Chi lo cura riceve un avviso con i motivi, senza i nomi di chi ha segnalato. Torna in vista quando lo **corregge** o dice **«È tutto a posto»**.
- **La seconda volta** servono altre 3 persone, e il contenuto resta nascosto finché non lo guarda un amministratore. Un contenuto che non cura nessuno aspetta l'amministratore già la prima volta.
- **«I dati sono sbagliati»**, per una sala, avvisa chi ne cura la scheda e non conta fra le 3.
- **«È illegale»** arriva subito agli amministratori, da chiunque, anche senza un account; senza un account non conta fra le 3.
- Al login valgono il nome utente, l'email e il nome nascosto.

### Turno

Un turno è legato ad una gara. È dato da un abbinamento di giocatori che giocano contemporanemente un match di tipo uguale (non è possibile, ad esempio, che in un turno due giocatori giochino a palla 9 e altri tue a palla 8, oppure che due giochino al meglio di 5 e altri al meglio di 7; tutti i match hanno le stesse caratteristiche. L'unica eccezione sono i match a tre, nella strategia di abbinamento casuale con classifiche basate sulla differenza di rack, descritti più avanti).
Una possibile **strategia di abbinamento** è **_amalfi_**. Un'altra possibile strategia di abbinamento è _round robin_. Il **_round robin_** (girone all'italiana) fa incontrare ogni giocatore con ogni altro esattamente una volta. Con `N` giocatori servono `N-1` turni se `N` è pari e `N` turni se `N` è dispari: nel dispari ogni giocatore riposa una volta. **Il riposo nel girone non vale niente**: zero vittorie, zero punti, zero rack, e non è un match giocato; chi riposa resta in classifica, e il riposo resta visibile nel turno. Vale con ogni sistema di classifica ammesso dal girone (WINS, RACK, POINTS), e per questo nel girone il riposo è ammesso anche col sistema RACK: ognuno riposa esattamente una volta, e lo zero tocca tutti allo stesso modo. Nel girone il dispari si gestisce **solo col riposo**: la X con esercizio non si può scegliere, e se il campionato la propone a una gara a girone, la gara ripiega sul riposo. Il calendario si fissa all'avvio, dal sorteggio del primo turno, e non cambia più. _Nota del 2026-10-06: il numero di turni del caso dispari è scritto qui per la prima volta; fino a quella data una delle due funzioni che lo calcolavano dava `N-1` anche con `N` dispari. Lo stesso giorno è stata scritta la conseguenza della policy EXCLUDE (più sopra, «policy per il forfait») sul girone: chi viene escluso resta al suo posto nel calendario e il suo avversario di quel turno riposa, invece di ricalcolare il calendario su chi resta, che spostava le coppie dei turni successivi._ _Nota del 2026-10-11: fino a questa data nel girone dispari si riposava «con la X», che vale una vittoria e zero differenza (più sotto, «policy per la X»), e l'avversario di un escluso riposava allo stesso modo. È cambiato con il piano dei gironi multipli: fra gironi di taglia diversa la X regalava una vittoria a chi stava nel girone dispari. L'utente ha deciso che nel girone all'italiana il riposo non vale niente, che l'avversario di un escluso vince a tavolino, e che la X con esercizio nel girone non c'è più (avrebbe dato in classifica qualcosa al posto di un riposo che non vale niente). In produzione non c'erano gare a girone giocate, quindi la regola nuova vale per tutte. Le strategie _amalfi_ e _casuale_ non cambiano: lì la X vale ancora una vittoria._

**Gironi multipli** (2026-10-11, ADR-076). Il girone all'italiana può dividere gli iscritti in più **gironi**, giocati in parallelo: ognuno incontra tutti gli altri del **suo** girone, una volta, con le regole del paragrafo qui sopra (riposo che non vale niente, avversario dell'escluso che vince a tavolino).

- La gara dice un **tetto**, «gironi: fino a N», da 1 a 8; vuoto o 1 vuol dire **girone unico**, cioè il girone all'italiana di sempre. Il campionato **a piazzamenti** lo propone alle sue gare (il campionato propone, la gara decide); una gara singola lo sceglie da sé. In un campionato che **somma i totali** (vittorie, rack o punti) le gare restano a girone unico: il tetto non si sceglie, e una gara con più gironi viene rifiutata (vedi «Classifica», nota del 2026-10-11). Le altre strategie non hanno gironi.
- Il **numero esatto** lo fissa il direttore all'avvio, sugli iscritti presenti: da 1 al tetto, con almeno **3 giocatori per girone**. La proposta è **un girone ogni 6 iscritti, arrotondato per eccesso**, dentro quei limiti: con 11 iscritti e tetto 2, due gironi. Con troppo pochi iscritti il massimo scende (8 iscritti: al più 2 gironi).
- Le **taglie** differiscono al più di uno, e il giocatore in più va ai primi gironi: 11 iscritti in 2 gironi fanno 6 e 5, in 3 gironi 4, 4 e 3.
- La **composizione dei gironi** si sceglie fra tre voci: **sorteggio**, **per ELO** (dal più alto; chi non ha ELO in fondo), **per categoria** (nell'ordine del listino, dalla quota più alta, poi le categorie senza quota per nome; chi non ha categoria in fondo; dentro la categoria per ELO). A pari merito decide il sorteggio della gara. La fila si distribuisce **uno per girone a turno, andata e ritorno**: con due gironi il 1° va in A, il 2° e il 3° in B, il 4° e il 5° in A, e così via. Così i primi della fila finiscono in gironi diversi. Se la gara separa i compagni di squadra, i compagni si spostano fra gironi della stessa passata, quando possibile.
- I gironi si fissano all'avvio e **non cambiano più**: un ritiro non sposta nessuno, e chi si ritira resta nel suo girone. Annullare l'avvio annulla anche i gironi, che si ricompongono al riavvio.
- **Turni paralleli**: il turno `r` contiene il turno `r` del calendario di ogni girone. I turni della gara sono quelli del **girone più numeroso**; un girone che ha finito il suo calendario non gioca più, nemmeno un riposo. 11 iscritti in 6 e 5: entrambi i gironi giocano 5 turni (il girone da 5 riposa una volta a testa, quello da 6 no). 13 iscritti in 7 e 6: 7 turni, e il girone da 6 si ferma dopo il quinto.
- Anche nel **girone unico** il numero di turni si fissa all'avvio sugli iscritti presenti (con `N` iscritti, `N-1` o `N`), come per il tabellone: il valore scritto alla creazione era una stima sui posti dichiarati.

**Fase finale dopo i gironi** (2026-10-11). Il girone all'italiana — a uno o più gironi — può finire con una **fase finale**, scelta fra tre: **nessuna** (la gara finisce coi gironi, ed è il default), **tabellone** fra i primi `K` di ogni girone, **finali per piazzamento** (il p-esimo di un girone contro il p-esimo dell'altro, con **due** gironi: vedi sotto). La sceglie la gara, anche una gara singola; il campionato a piazzamenti la propone. Il **tabellone** esiste solo nelle gare che possono avere **più gironi** («gironi: fino a 2» o più): con il girone unico non si sceglie. Se una gara col tabellone parte con **un girone solo**, perché gli iscritti sono pochi, il tabellone **non si gioca**: la gara finisce col girone, e la classifica del girone è quella finale (con lo spareggio SSR, se la catena di gara lo prevede). In un campionato che **somma i totali** la fase finale non c'è: la classifica di una gara col tabellone viene dal tabellone, non dai totali. Il campionato a piazzamenti **propone** alle sue gare a girone la fase finale, i qualificati per girone, la finalina e il limite di tempo della fase finale: la gara li riceve quando nasce e li può cambiare (il campionato propone, la gara decide); una gara che nasce a girone unico non riceve il tabellone. Un campionato che passa a **sommare i totali** toglie la fase finale alle gare non ancora avviate, come i gironi tornano uno, e lo scrive nella loro storia. _Nota del 2026-10-12: proposta del campionato e moduli, con l'interfaccia della fase finale._

- **Chi passa**: i primi `K` di ogni girone (di norma 2), fra chi è ancora in gara: chi si è ritirato lascia il posto al successivo del suo girone. `K` va da 1 al numero di giocatori del girone più piccolo. Se all'avvio i gironi composti non lo permettono — 7 iscritti in due gironi da 4 e 3 con `K` = 4 — l'avvio si ferma e il direttore sceglie meno gironi o meno qualificati.
- **Pari merito al taglio**: chi passa fra il `K`-esimo e il `K+1`-esimo di un girone si decide **come in una classifica di turno**: con la **catena di turno** della gara all'ultimo turno dei gironi (di norma principale → differenza → posizione al turno precedente → sorteggio), che lascia sempre un ordine completo. Niente spareggio SSR a metà gara. Lo stesso ordine dice chi è migliore fra i primi dei gironi. _Nota del 2026-10-11: decisione dell'utente («si decide con la catena di criteri: è come se fosse una classifica di turno»), presa sulla prima versione della PR, che usava la catena di gara senza lo SSR e poi il sorteggio._
- **Il tabellone** è a eliminazione diretta, con la taglia della potenza di 2 subito sopra i qualificati (da 2 in su: con due gironi e un qualificato si gioca la sola finale). _Nota del 2026-10-11: «solo con più gironi» è una decisione dell'utente; la prima versione della PR ammetteva il tabellone anche col girone unico._. Le teste di serie si leggono **per colonne**: prima tutti i primi dei gironi, poi tutti i secondi, e così via; dentro una colonna i migliori nell'ordine della classifica a gironi (per partita giocata). Chi viene dallo **stesso girone** si tiene lontano il più a lungo possibile, come nel tabellone finale della formula FISBB: con due gironi e `K` = 2 le semifinali sono **1ºA–2ºB** e **1ºB–2ºA**. Se la gara separa i compagni di squadra, si separano le squadre. Quando i qualificati non sono una potenza di 2 i **bye** vanno alle prime teste di serie: con tre gironi e `K` = 2, ai due migliori primi.
- **La finalina** 3°/4° si gioca se la gara la prevede, nel turno della finale.
- **Regole del tabellone, per fase.** Oltre al limite di tempo (vedi «Limite di tempo»), la fase finale ha una **distanza** sua: **come i gironi** (il default) oppure «al N» — sempre «al N», perché nel tabellone qualcuno deve passare. E la **sola finale** può avere regole sue: **limite di tempo** (come la fase finale, senza limite, oppure N minuti) e **distanza** (come la fase finale, oppure «al N»): per esempio «finale senza limite», «finale al 7». La **finalina** segue la fase finale, non la finale. Queste regole si scelgono **per fase nel modulo, prima dell'avvio**, e non turno per turno: prima dell'avvio non si sa quale numero di turno sarà la finale, perché dipende da quanti gironi sceglie il direttore nel foglio di avvio. L'ordine è: l'override del singolo turno (se c'è), poi la finale, poi la fase finale, poi la gara. Si fissano sulla partita quando nasce, e a gara avviata si cambiano come le altre regole di gioco: valgono per le partite che devono ancora nascere. Le propone il campionato a piazzamenti, come gli altri valori della fase finale. _Nota del 2026-10-12: decisione dell'utente («le regole dei turni del tabellone si impostano per fase, nel modulo, prima dell'avvio»)._
- **Turni**: quelli dei gironi più quelli del tabellone, fissati all'avvio: due gironi da 4 con `K` = 2 fanno 3 + 2 turni. Il primo turno del tabellone si avvia, come ogni turno, quando i gironi sono chiusi.
- Nel tabellone **il pareggio non esiste**: le partite si giocano «al N» (con «esattamente N» la gara col tabellone viene rifiutata, come ogni tabellone), e una partita interrotta a tempo in parità la decide il direttore indicando chi passa (vedi «Limite di tempo»).

**Finali per piazzamento** (2026-10-12). Dopo l'ultimo turno dei gironi il p-esimo del girone A gioca contro il p-esimo del girone B: **1ºA–1ºB** per il 1°/2° posto, **2ºA–2ºB** per il 3°/4°, e così via. _Nota del 2026-10-12: la formula era nel piano dal 2026-10-11 («regola in arrivo»); questa è la sua prima versione._

- **Solo con due gironi**: la gara deve poter avere al massimo due gironi («gironi: fino a 2»); con «fino a 3» o più la formula non si sceglie, perché con più gironi non è ancora definita chi gioca contro chi. Nei moduli la voce compare solo con «Gironi: fino a 2», per la gara e per il campionato a piazzamenti che la propone; con le finali non si scelgono qualificati né finalina, perché giocano tutti e ogni posto ha la sua finale. Se la gara parte con **un girone solo** le finali non si giocano e la gara finisce col girone, come col tabellone.
- **Le posizioni nel girone** che decidono gli incroci si leggono come per il taglio del tabellone: con la **catena di turno** della gara all'ultimo turno dei gironi, che lascia sempre un ordine completo.
- **Gironi di taglia diversa**: chi avanza nel girone più numeroso non ha avversario e si classifica **direttamente**, dietro alla coppia della finale precedente. Con 5 + 4 iscritti il 5º del girone da cinque è 9º.
- **Tutte le finali sono un turno solo**, giocato in parallelo: due gironi da 4 fanno 3 + 1 turni, 5 + 4 ne fanno 5 + 1. Le partite si chiamano «Finale 1°/2° posto», «Finale 3°/4° posto», e così via.
- **Il pareggio non esiste**: le partite si giocano «al N» (con «esattamente N» la gara viene rifiutata), come nel tabellone. Le regole della fase finale valgono anche qui — limite di tempo, distanza — e la **finale**, per le regole della sola finale, è la partita per il 1°/2° posto; le altre seguono la fase finale.
- **Chi si ritira** perde la sua finale a tavolino, come nel tabellone; se si sono ritirati tutti e due, la finale non si gioca e i due restano a pari merito sui loro posti.
- **Nelle pagine** (2026-10-12): finiti i gironi, accanto a ogni riga delle classifiche per girone la finale che giocherà — «→ finale 3°/4° posto con Andrea Ferri (2° girone B)» — e, con gironi di taglia diversa, «9° diretto»; giocate le finali, com'è andata. Il turno delle finali si chiama «Finali per piazzamento» e ogni partita ha il suo nome. Con una fase finale, tabellone o finali, **lo spareggio SSR non si gioca**: il regolamento della gara non lo promette.

Una volta che tutti i match del turno sono terminati, è possibile modificare la classifica della gara. Quindi un turno prende la classifica precedente al turno, i risultati dei match e restituisce la classifica aggiornata.

**Cosa deve essere chiuso prima del turno successivo** (2026-09-13). Il turno successivo si avvia solo quando il turno precedente è chiuso davvero: tutte le sue partite concluse, **la prova giocata al posto della X convalidata dal direttore** — è come una partita non ancora validata, perché il suo punteggio è la differenza rack di quel turno — e **ogni esercizio fra i turni agganciato a quel turno registrato**, con almeno un tentativo, per ogni iscritto ancora in gara. Chi ha dato forfait non ha esercizi da registrare. Lo stesso vale per l'**ultimo turno** e la **chiusura della gara**: «Termina la gara», e lo spareggio che porta alla chiusura, non partono finché la prova della X e gli esercizi dell'ultimo turno non sono a posto — sono punteggi della classifica finale. La regola vale per le strategie che costruiscono ogni turno sulla classifica: con la strategia _casuale_, dove i turni nascono tutti all'avvio, né la prova della X né gli esercizi bloccano qualcosa, né il turno dopo né la chiusura.

**Correggere un risultato** (2026-12-27). A gara in corso il direttore può correggere il risultato di una partita chiusa in **ogni turno**, anche se i turni dopo sono già partiti o giocati.

- **Gli abbinamenti già fatti restano**. Le classifiche si ricalcolano dal turno corretto in poi, e il turno che deve ancora partire si abbina sulla classifica corretta.
- **Nel tabellone** (eliminazione diretta, doppio KO, tabellone dopo i gironi), se il turno dopo è già partito, si corregge il punteggio ma **non chi ha vinto**: il vincitore è già passato. Per cambiarlo si annulla prima l'avvio del turno dopo.
- **I gironi seguiti da una fase finale** si correggono finché la fase finale non è partita.
- Ogni correzione è **tracciata e visibile a tutti** sulla partita: chi, quando, punteggio di prima e di dopo, motivo facoltativo.
- **Azzerare** una partita, che la riapre, si può solo nel turno corrente. Nemmeno i giocatori riaprono una partita confermata da tutti se il turno dopo è partito.
- Con uno **spareggio** in corso i risultati sono fermi.
- A gara **conclusa** il direttore della gara e l'amministratore correggono ancora, senza scadenza. Prima di confermare vedono **che cosa cambia**: classifica della gara e del campionato, ELO, inviti. Nel tabellone solo l'ultimo turno può cambiare vincitore; i gironi di una gara con la fase finale sono fermi.
  - Se cambia **chi ha vinto la gara** il motivo è obbligatorio. Vittoria e podio passano a chi li merita ora, e chi entra, esce o cambia posto sul podio lo viene a sapere.
  - Gli **inviti ai playoff** già mandati restano: l'app propone di aggiornarli e decide il direttore. Partita la finale, i partecipanti non cambiano.
  - I punteggi dello **spareggio** già giocato valgono solo fra chi è ancora a pari merito. Se a pari arriva qualcun altro non decidono più: il pari resta, e il direttore può registrare lo spareggio nuovo anche a gara conclusa.
- Il **registro dei risultati** di una gara, pubblico, elenca dal più recente ogni partita corretta o azzerata, con il punteggio cancellato, e ogni avvio di turno o spareggio annullato: chi, quando, che cosa. Resta anche quando le partite del turno annullato non ci sono più.

_Regola nuova del 2026-12-27, decisa dall'utente: «deve sempre essere possibile correggere perché altrimenti si rischia di avere dati sbagliati. L'importante è che le correzioni siano tutte tracciate e visibili» (ADR-101). Fino a questa data la specifica non diceva niente, e l'app fermava le correzioni all'avvio del turno successivo. Le regole a gara conclusa sono dello stesso giorno (ADR-104)._

Un tentativo di esercizio fra i turni registrato per sbaglio si può **togliere** (2026-09-13), a gara in corso e finché il turno successivo non è partito; con la strategia _casuale_ per tutta la gara. Il tentativo esce dalla classifica degli esercizi e i tentativi rimasti si rinumerano.

#### Strategia di abbinamento

Una **strategia di abbinamento** abbina un elenco di giocatori in match. 

Ad esempio la **strategia di abbinamento _amalfi_** dipende da quanti turni mancano alla fine della gara e, dato un elenco ordinato di giocatori, abbina il giocatore `n`-esimo con il giocatore `n+i`-esimo con i pari al numero di turni che mancano da giocare per terminare la gara. 
_Amalfi_ evita che due giocatori si incontrino più di una volta, quindi se l'abbinamento derivante dalla logica generale `(n, n+i)` è stato già giocato in un turno precedente, allora scorre l'elenco in modo ciclico fino a trovare un giocatore `(n+i+j)%lunghezza_elenco` con cui il giocatore `n` non ha già giocato.

Una **strategia di abbinamento per _eliminazione diretta_**, invece, abbina tra loro i vincitori del turno precedente.

Una **sttategia di abbinamento per _doppio ko_** abbina tra loro i vincitori e ripesca una sola volta i perdenti.

> **Quanti turni dura un doppio KO** (nota del 2026-08-29, issue #239). Con un
> tabellone di `S` posti (`S` potenza di 2, minimo 8) e `k = log₂ S`, i turni
> **programmati** sono `2k`: `k` per il winners bracket, `2k - 2` per il
> losers — che si intercalano — e la finale. La **bella** e' un turno in piu',
> il `2k + 1`, e si gioca **solo se la finale la vince chi arriva dal losers
> bracket**: chi e' imbattuto non puo' essere eliminato da una sola partita,
> quindi in quel caso si rigioca da pari; se invece la finale la vince
> l'imbattuto, la gara e' conclusa e quel turno non esiste.
>
> Nella variante con **fase a gironi** (formula FISBB) non c'e' mai una bella.
> Il girone e' un doppio KO da `2^(w+1)` giocatori che **non deve produrre un
> vincitore**: si ferma appena i qualificati sono determinati — due imbattuti
> e due ripescati, quattro per girone — e quindi dura `2w - 1` turni, tre in
> meno del doppio KO completo della stessa taglia (gli mancano la finale e gli
> ultimi due round del recupero, che servirebbero a stringere i quattro fino a
> uno). Il tabellone finale e' a eliminazione diretta. I turni della gara sono
> `(2w - 1) + log₂` della taglia del tabellone finale.

La **strategia di abbinamento _casuale_** abbina a caso i giocatori assicurandosi solo che non ci sia mai lo stesso abbinamento più di una volta in turni diversi della stessa gara. Questo tipo di strategia può calcolare tutti gli abbinamenti subito e non ha bisogno di aspettare la conclusione dei match per l'abbinamento successivo.

Una strategia di abbinamento è associata anche ad una **strategia per il _primo abbinamento_** che può essere _casuale_ (in questo caso limitata al primo turno) oppure _basato su classifica_ oppure _basato su rating_ (elo).

Una strategia di abbinamento è associata anche ad una **policy per la X** che decide come trattare il caso in cui ci siano meno giocatori rispetto a quelli necessari. 
Ad esempio la strategia di _eliminazione diretta_ seleziona casualmente il numero di giocatori che eccede la potenza del 2 più alta e li fa passare tutti automaticamente al secondo turno (perché li abbina alla X e vincono atuomaticamente). 
La strategia di abbinamento _amalfi_ con classifiche basate su (match vinti, differenza rack vinti-persi) nel caso in cui i giocatori siano dispari abbina un giocatore alla X assegnando il match vinto, ma con zero differenza punti. In questo modo chi ottiene la X con l'abbinamento ottiene in classifica un posizionamento migliore di tuttii perdenti e peggiore di tutti i vincenti. 
Una variante, sempre per _amalfi_ (e per la strategia _casuale_, ma non per il _round robin_, dove il riposo non vale niente: vedi la nota del 2026-10-11 più sopra) consiste nel gestire la X con una challenge che possa dare un punteggio da zero alla massima differenza rack raggiungibile in quella gara. In questo modo il giocatore abbinato con la X, invece di stare fermo il turno, gioca la challenge e in classifica ottiene il match vinto e un differenza rack pari al punteggio nella challenge. 

**A chi tocca la X nel primo turno** (2026-08-26). Normalmente la decide il sorteggio insieme agli abbinamenti. Quando però la gara usa la strategia _amalfi_ o _casuale_, il primo turno è a sorteggio e i dispari sono gestiti con la X (o con la X con esercizio), all'avvio il direttore può assegnare la X **all'ultimo iscritto** invece di lasciarla al caso: è la risposta a una situazione ricorrente, in cui l'ultimo arrivato è quello che ha completato il numero all'ultimo momento. Il resto degli abbinamenti resta casuale: chi riceve la X viene scambiato di posto con chi l'aveva sorteggiata, e nient'altro si muove. Nella strategia casuale, dove tutti i turni nascono insieme, lo scambio vale per l'intero calendario, così ognuno continua ad avere una sola X e nessuno reincontra nessuno.

Se il numero di giocatori è dispari, si può gestire con diverse opzioni:
- **NO**: i giocatori che rendono dispari vanno in lista d'attesa fino a quando non si iscrive un altro giocatore
- **Bye**: un giocatore salta il turno (solo per sistema WINS: ottiene 1 vittoria, 0 diff rack; vale anche per il sistema POINTS, dove la vittoria dà i suoi punti)
- **Bye+Challenge**: un giocatore esegue una challenge che determina il suo punteggio
- **Bye+N rack**: un giocatore ottiene automaticamente N rack (solo per sistema RACK)
- **Trio**: tre giocatori giocano insieme mini gironi

Il **trio** è possibile solo per le distanze da 2 a 7. I giocatori nel trio giocano uno o più mini gironi all'italiana (round robin) in cui tutti giocano con gli altri un solo rack:

_Nota del 2026-10-12: nell'interfaccia e nella guida ogni mini girone del trio si chiama **giro** («Trio · 2 giri», in inglese «laps»). «Girone» resta la fase a gironi della gara: la card del trio diceva «Trio · 2 gironi», in inglese «2 groups», con la stessa parola dei gironi multipli._

| Distanza | giri (mini gironi) | rack giocati da ogni giocatore | rack totali | punteggio (RACK) |
| --- | --- | ---| ---| --- |
| 2 | 1 | 2 | 3 | rack vinti |
| 3 | 1 | 2 | 3 | 1 + rack vinti |
| 4 | 2 | 4 | 6 | rack vinti |
| 5 | 2 | 4 | 6 | 1 + rack vinti |
| 6 | 3 | 6 | 9 | rack vinti |
| 7 | 3 | 6 | 9 | 1 + rack vinti |

Per il sistema WINS, nel trio vince chi ha il punteggio più alto (1 vittoria), gli altri ottengono 0 vittorie. Se il punteggio più alto è di due o tre giocatori, nessuno prende la vittoria: il pari in testa non si scioglie con lo scontro diretto. Chi si ritira dal trio non vince, e il pari si guarda fra gli altri due. La differenza rack è sempre calcolata dai risultati effettivi. _Nota del 2026-09-13: la frase «se c'è pareggio» è stata riscritta perché ambigua. Il codice scioglieva il pari in testa con lo scontro diretto, per una scelta presa il 2026-05-10 durante una sessione di prove e mai riportata qui, `docs/_archive/2026-05-10-test-session.md`; la decisione del 2026-09-13 conferma la specifica e supera quella scelta. Lo stesso giorno è stata decisa la regola del ritiro: chi si ritira dal trio non vince mai, nemmeno col totale più alto, e il pari si guarda solo fra gli altri due; prima lo scioglieva lo scontro diretto fra i due rimasti. Esempi alla distanza 6, nove triangoli: Marco 3, Luca 3 e Gianni ritirato con 3, nessuno vince; Marco 3, Luca 2 e Gianni ritirato con 4, vince Marco, anche se Gianni ha il totale più alto._

Per il sistema POINTS il trio dà i punti dell'esito: la vittoria al vincitore e la sconfitta agli altri due; senza vincitore, il pareggio a chi è a pari merito in testa e la sconfitta al terzo staccato (vedi «Classifica», «La classifica a punti»).

Per distanze superiori a 7, i rack totali da giocare diventano troppi rispetto a quelli che giocano le coppie e quindi il trio allungherebbe troppo i tempi della gara.
### Gare amalfi

Una gara **amalfi** è una gara in cui non c'è eliminazione e tutti i giocatori giocano lo stesso numero di turni.
Inizialmente gli iscritti vengono abbinati casualmente. Una variante prevede un abbinamento iniziale basato sulla classifica del campionato (comunque nella prima gara, in cui la classifica è assente, l'abbinamento è casuale). Un'altra variante prevede che l'abbinamento iniziale sia basato sull'_Elo rating_. Il _Fargo rating_, previsto nelle prime stesure, non viene implementato (2026-08).
Amalfi abbina ad ogni turno i giocatori partendo dalla classifica precedente e saltando un numero di posizioni pari ai turni che mancano alla fine.

#### Garanzia anti-rematch nel caso pari

Quando il numero di giocatori è **pari** e l'opzione `anti_rematch_enabled` è attiva, l'algoritmo Amalfi **garantisce zero rematch quando matematicamente possibile**, ovvero quando esiste un matching perfetto sul grafo complementare degli incontri già giocati. La garanzia è raggiunta sostituendo il greedy salto con un _maximum weighted matching_ sul grafo complementare:

- **Cardinalità massima** — gli archi del grafo sono solo le coppie di giocatori che NON si sono ancora incontrati; un matching perfetto (cardinalità `N/2`) implica zero rematch.
- **Pesi per spirito Amalfi** — gli archi sono pesati per minimizzare lo scostamento dal salto target (`max_turni - turno + 1`): tra tutti i matching perfetti possibili, viene scelto quello che meglio rispetta il salto Amalfi.
- **A parità, dall'alto** — fra gli abbinamenti con lo stesso scostamento complessivo vince quello del salto: si scorre la classifica dall'alto e ogni giocatore prende il bersaglio `n+i` o, se non può, il primo libero andando avanti in modo ciclico, come nella regola generale. Quando il salto non incontra reincontri, l'abbinamento **è** quello del salto.
- **Fallback** — quando il matching perfetto sul complementare non esiste (rematch matematicamente inevitabile), l'algoritmo accetta il numero minimo di rematch e usa il greedy salto come tie-breaker.

_Nota del 2026-11-19: la regola «a parità, dall'alto» è scritta qui per la prima volta. Fino a questa data il matching pesava solo **quanto** ci si scosta dal salto, non **chi** si scosta, e fra abbinamenti di pari peso ne sceglieva uno qualsiasi. Con un numero pari di giocatori e il salto pari capita quasi sempre, perché le coppie esattamente a distanza di salto non bastano per tutti: alla Ronin Cup 2, gara 3 (18/11/2026, dieci giocatori, turno 2 di 3, salto 2) la classifica chiedeva 1º–3º, 2º–4º, 5º–7º, 6º–8º, 9º–10º, senza nessun reincontro, e in sala si è giocato 1º–2º, 3º–5º, 4º–6º, 7º–9º, 8º–10º. Vale anche nel caso dispari con la X, dopo la regola della X (sezione seguente)._

Per il caso **dispari con il trio** la priorità è descritta nella sezione successiva (selezione trio): la rotazione equa dei trii vince sull'anti-rematch.

#### Caso dispari con la X

_Nota del 2026-11-12._ Quando il numero di giocatori è **dispari** e i dispari si gestiscono con la X, la X entra nell'abbinamento come un posto in più in fondo alla classifica, e si usa lo stesso _maximum weighted matching_ del caso pari. Ne discendono tre regole:

- **Una X sola a turno, sempre.** Tutti gli altri giocano.
- **Zero eccezioni quando è possibile.** Le eccezioni sono due: un reincontro, e una seconda X a chi l'ha già avuta. Se esiste un abbinamento che le evita tutte, è quello scelto; altrimenti si sceglie quello che ne ha il numero minimo.
- **A parità, lo spirito Amalfi.** Fra gli abbinamenti con lo stesso numero di eccezioni vince quello più vicino al salto, e la X resta a chi dista dal fondo esattamente il salto. Se resta ancora una parità, decide l'ordine dall'alto del caso pari (nota del 2026-11-19).

Fino a questa data il caso dispari usava il greedy del salto, che non segnava la X come assegnata: quando il primo giocatore ci arrivava scartando un reincontro, ci arrivavano anche altri, e nello stesso turno uscivano più X con una partita in meno.

#### Selezione trio nell'algoritmo Amalfi

Quando il numero di giocatori è dispari e la policy è "trio", la selezione dei 3 giocatori per il trio segue un algoritmo a 3 step:

**Step 1 — Salto con BYE sentinel.** Il salto Amalfi standard gira con un BYE sentinel al posto del giocatore mancante. Chi atterra sul BYE diventa l'"ancora" del trio. Le restanti coppie formano la rappresentazione intermedia.

**Step 2 — Swap dell'ancora per rotazione.** Se l'ancora ha un conteggio trio superiore al minimo tra tutti i giocatori, viene scambiata con il giocatore in coppia che ha il conteggio trio più basso; a parità, quello più basso in classifica (più "spirito Amalfi"). Nessun check anti-rematch in questo step.

**Step 3 — Selezione compagni per score.** Tra tutte le combinazioni C(N-1, 2) di 2 giocatori dal pool delle coppie, si calcola uno score a tuple:
1. `companion_count_sum` — somma dei conteggi trio dei 2 compagni (rotazione equa)
2. `trio_rematches` — quante delle 3 coppie nel trio si sono già incontrate (anti-rematch)
3. `orphan_rematch` — 1 se i 2 orfani (giocatori rimasti senza partner) si sono già incontrati, 0 altrimenti
4. `-position_sum` — somma delle posizioni in classifica dei 2 compagni (spirito Amalfi — preferisce entrambi i compagni bassi in classifica, non solo uno dei due)

Si sceglie la combinazione con score minimo (lessicografico). La ricomposizione produce i Pairing finali: un trio con i 3 giocatori ordinati per classifica, le coppie invariate, e l'eventuale coppia orfani.

**Ordine di sacrificio** (cosa si cede per prima quando i vincoli confliggono):
1. Posizione in classifica — si devia dallo spirito Amalfi pur di evitare rematch
2. Anti-rematch — si accetta un rematch nel trio pur di garantire rotazione equa
3. Rotazione equa (ultima a cedere) — la differenza di conteggio trio tra giocatori deve restare minima


## Match

Un **match** è una parte di una gara. È formato da uno o più **set**.
Il **match** ha una **regola di inizio** e una **regola di apertura**, entrambe ereditate dalla gara a cui appartiene: sul singolo match non si scelgono.

> **Nota (2026-09-29, ADR-075).** «Ereditate» vuol dire **copiate quando il match nasce**, non rilette dalla gara a ogni accesso: vale per le due regole qui sopra e per tutte le regole di gioco del match (distanza, «al N» o «esattamente N», disciplina, triangoli per set, handicap, X con prova, categorie dei giocatori per l'ELO). Un cambio della gara vale così per i match che nasceranno, e un match giocato resta con le regole con cui è stato giocato. Una **correzione** di un dato scritto male (gli script `set_gara_*`, la riassegnazione di un partecipante) invece arriva anche ai match già giocati, e resta nella storia della gara.

La **regola di inizio** dice chi esegue il tiro di apertura del primo rack e può essere:
- **"primo giocatore"**: apre il primo dei due, senza sorteggio;
- **"acchito"**: si tira l'acchito. Chi lo vince **sceglie chi** esegue il tiro di apertura, e può scegliere l'avversario. È il default.

La **regola di apertura** dice come il tiro di apertura passa da un rack al successivo e può essere:
- **"spacca chi ha vinto"** (`winner_breaks`): apre chi ha vinto il rack precedente;
- **"a turno"** (`alternate`): tiri di apertura alternati, la regola standard FIBiS. È il default;
- **"a turno ogni due"** (`alternate_two`): due rack a testa, poi si cambia;
- **"spacca chi ha perso"** (`loser_breaks`): apre chi ha perso il rack precedente.

Un rack chiuso in **una sola visita** è un **run-out**; se a quel rack l'apertura era di chi l'ha vinto è un **break and run**. Non si sceglie: si deduce da chi apriva. Nelle statistiche del giocatore i due numeri si mostrano come insieme e sottoinsieme («Runout: 26, di cui 9 break and run»).

> **Nota del 2026-08-28 (ADR-056).** Questo paragrafo emenda la versione precedente, che diceva: «Il match ha una regola di inizio che può essere "primo giocatore" oppure "acchitto". Si gioca con "break continuo" o "break alternato". Entrambi questi valori hanno un default che dipende da quello che è impostato nella gara a cui appartiene il match.» Quattro cose non tornavano.
> 1. La specifica prevedeva **due** modalità di apertura; il codice ne aveva già **tre** (`alternate`, `winner_breaks`, `loser_breaks`), sulle sole sfide individuali. «A turno ogni due» è **nuova**.
> 2. La regola di inizio lasciava intendere che chi vince l'acchito cominci. Il regolamento FIBiS («Regole generali pool», 1.2) dice altro: «Il giocatore che vince l'acchito **sceglie chi** eseguirà il tiro di apertura.» Sono due domande, non una.
> 3. Sui match di **gara** non esisteva nulla: né le due regole su `Campionato`/`Gara`/`Match`, né il posto dove scrivere chi avesse aperto un rack. Esisteva solo sulle sfide individuali, dove il match **è** la radice perché una gara da cui ereditare non c'è.
> 4. Il default della regola di apertura è `alternate` perché è quello che le sfide individuali avevano già dal 2026-02: cambiarlo riscriverebbe il passato di quelle partite.
>
> **Nota del 2026-09-24.** La regola di inizio predefinita è l'**acchito**. Prima di questa data la specifica non ne indicava una e il codice proponeva «primo giocatore», che nei tornei il direttore doveva cambiare ogni volta (rilievo della gara del 2026-09-23). Il default vale per ciò che nasce: una gara senza campionato creata prima dell'ADR-056, che non ha una regola scritta, continua a cominciare dal primo giocatore.
>
> Nota lessicale, dallo stesso regolamento: «acchito» ha **due** significati — il primo tiro che decide l'ordine di gioco (1.2) e la preparazione delle bilie nel triangolo (1.4, «Acchito delle bilie», «Riacchito»). Qui vale sempre il primo. Per *run-out* e *break and run* un termine italiano nel regolamento non c'è, e «serie» è già occupato (indica il **gruppo** di bilie assegnato): restano in inglese.

Il **match** ha una distanza (numero di **set** necessari per vincere un match). Di solito il set è uno solo e quindi si definisce la distanza come numero di rack necessari per vincere, ma possono essere anche più set e in questo caso vince il match il giocatore che vince per primo il numero di set prefissato (la distanza del match).  La distanza di default viene definito dalla gara a cui appartiene il match.
La distanza del **set** è il numero di **rack** che devono essere vinti per aggiudicarsi il set. La distanza può essere:
- **"Race to N"** (al meglio di): vince il giocatore che per primo vince N rack. Produce sempre un vincitore.
- **"Exactly N"** (esatto numero): si giocano esattamente N rack, vince chi ne ha vinti di più. Se N è pari, sono possibili pareggi (gestiti con 0 vittorie e 0 diff rack per entrambi nel sistema WINS).

Il tipo di distanza ha implicazioni sul sistema di classifica:
- Sistema RACK: preferisce "Exactly N" (tutti giocano lo stesso numero di rack). "Race to N" è permesso con warning.
- Sistema WINS: preferisce "Race to N" o "Exactly N dispari" (serve un vincitore). "Exactly N pari" ammette pareggi.
- Sistema POSITION: richiede "Race to N" o "Exactly N dispari" (serve sempre un vincitore).

Il valore di default per la distanza dei set viene dalla gara a cui appartiene il match.
Di solito la disciplina dei rack che compongono un set è la stessa, ma una variante prevede che la distanza sia da coprire con più discipline diverse. Ad esempio vince chi arriva prima a 7, ma i primi 5 rack sono a palla 8 e gli altri a palla 9.
Un'altra variante, che si accompagna al break continuo per il set (il giocatore che vince il rack è lo stesso che apre il successivo), prevede che chi spacca decide la disciplina tra un predeterminato insieme di discipline possibili (ad esempio un match al 5, break continuo, scelta tra palla 8 o palla 9).

Un **match** può essere con handicap o no. Se c'è l'handicap allora dipende dalla differenza di categoria dei giocatori o dalla differenza di rating (elo) dei giocatori. Un esempio di handicap può essere questo: se un giocatore di categoria A è abbinato con uno di categoria C, parte da -2, se è abbinato con uno di categoria B parte da -1 come pure un giocatore di categoria B abbinato con uno di C.

> **Nota (2026-12-24, ADR-095).** L'handicap di una gara ha un **tipo**. **Concordato al tavolo**, il default: il vantaggio lo decidono i giocatori e l'app non tocca i punteggi. **In triangoli, per categoria**: ogni categoria ha un **livello** (1 è la più forte) e chi è di categoria inferiore parte da **+n**, con n la differenza dei livelli. È il vantaggio dell'esempio qui sopra, dato a chi è più debole invece che tolto a chi è più forte: il punteggio non è mai negativo.
>
> - Si giocano sempre **esattamente r triangoli**, quindi la partita si chiude quando la somma dei punteggi fa **r + n**. Se finisce pari valgono le regole del pareggio: zero vittorie e zero differenza.
> - Il **+n conta nella differenza triangoli** della classifica. Senza, chi vince potrebbe avere una differenza negativa e stare dietro a chi ha avuto la X. Non conta fra i triangoli **vinti** nelle statistiche del giocatore.
> - La **X** resta com'è: una vittoria e zero differenza. A chi non si presenta la partita si dà persa **r–0**, senza vantaggio; chi abbandona a partita cominciata lascia all'avversario i triangoli ancora da giocare.
> - Non si combina con «al N», i set, il trio, i tabelloni.
> - Il turno **non parte** se un iscritto non ha la categoria o se una categoria in uso non ha il livello. Categorie e livelli cambiati a gara avviata valgono dal turno successivo.

> **Nota (2027-01-01, ADR-131).** Terzo tipo: **in triangoli, per ELO**. Il più debole dei due parte dal **+n che porta la partita più vicino al 50%**, con il pareggio che vale mezza vittoria. Con 5 triangoli: +1 da circa 27 punti di differenza, +2 da 85, +3 da 146, +4 da 232.
>
> - La differenza non è quella dell'ELO pubblico, ma di una **forza per l'handicap**: le stesse partite e lo stesso calcolo, con ogni giocatore che **parte dalla sua categoria**. Ogni livello vale **100 punti**, e la gara può cambiarli. L'ELO pubblico non cambia.
> - La forza impara anche dalle partite fra categorie diverse giocate con i triangoli di vantaggio, **mai** da quelle fra categorie diverse con l'handicap concordato al tavolo. Le partite fra **pari categoria** contano sempre, come per l'ELO: lì nessuno concede niente.
> - Il vantaggio può esserci anche fra due della **stessa categoria**. Quella partita muove l'ELO, che conta i triangoli **vinti**, senza il vantaggio.
> - Chi dirige può cambiare il vantaggio di una partita **finché non si è segnato niente**; il cambio resta nella storia della gara.
> - Per il resto vale la nota qui sopra: esattamente r triangoli, chiusura a r + n, +n nella differenza, categoria e livello obbligatori.

La app permette anche agli utenti ``player`` di organizzare **match _standalone_** (casual match) con un altro utente. Questi match utilizzano la stessa interfaccia di gestione dei rack dei match di torneo tramite un componente unificato (**BaseMatchMixin**), garantendo una UX coerente.

### Limite di tempo

Un **match** può avere un **limite di tempo**, in minuti, **oltre** alla distanza: la distanza resta, e una partita che ci arriva si chiude come sempre. Il limite è facoltativo — senza, il match è quello di sempre — e segue la stessa catena delle altre regole: lo **propone il campionato**, lo **decide la gara** (anche una gara singola), si **fissa sul match quando nasce**. A gara avviata si cambia e vale per i match dei turni successivi. Come la distanza, si può cambiare anche **per un singolo turno**, con tre scelte: come la gara, senza limite, oppure un numero di minuti diverso.

Nelle gare col **tabellone dopo i gironi** la fase finale ha un limite **suo**, con tre scelte: **come i gironi** (il default), **senza limite**, oppure un numero di minuti diverso. L'ordine è: l'override del singolo turno, poi il limite della fase finale, poi quello della gara. I turni del tabellone si conoscono quando si fissano i gironi, all'avvio, e da lì si possono sovrascrivere uno per uno come gli altri. _Nota del 2026-10-11: regola nuova, con la fase finale dopo i gironi._

La **sola finale** del tabellone dopo i gironi può avere un limite **suo**, scelto nel modulo prima dell'avvio: **come la fase finale** (il default), **senza limite**, oppure N minuti — per esempio «finale senza limite». La finalina segue la fase finale. L'ordine diventa: override del turno, poi la finale, poi la fase finale, poi la gara. _Nota del 2026-10-12: decisione dell'utente; prima «finale senza limite» si poteva dire solo sovrascrivendo il turno, che prima dell'avvio non si conosce._

Il **conto alla rovescia** parte una volta sola:
- con la regola di inizio **"acchito"**, quando si registra chi l'ha vinto;
- con la regola **"primo giocatore"**, quando uno dei due giocatori o il direttore preme **«Avvia partita»**. Il direttore può premerlo con qualunque regola.

Il timer è **solo un riferimento visivo**, uguale per i due giocatori, per il direttore e sullo schermo in sala. **A tempo scaduto non succede niente da sé**: il match resta in corso, e per il direttore la sua card sale fra quelle da guardare. In questa versione il limite non si applica ai match a set, al trio e alla X.

Il direttore può **interrompere** un match con il limite di tempo, anche prima dello scadere (l'app lo avverte di quanti minuti mancano). Il match si chiude sul punteggio di quel momento:
- chi è avanti **vince**;
- a parità è **pareggio** dove il pareggio è ammesso, cioè fuori dal tabellone (girone all'italiana, Amalfi, casuale);
- nel **tabellone** il pareggio non esiste: a parità il direttore indica chi passa il turno.

Il match interrotto porta il segno **«a tempo»** nei risultati. Il segno vuol dire solo «interrotto dal direttore prima della distanza»: un match che a tempo scaduto arriva comunque alla distanza si chiude come sempre, **senza** il segno. Un match interrotto si corregge come gli altri, con un punteggio che può restare sotto la distanza ma non superarla; corretto fino alla distanza perde il segno.

_Nota del 2026-10-06 (ADR-077): regole nuove, nate dalla gara settimanale «30 minuti per incontro, poi vale il punteggio maturato»._

### Ciclo di vita dei Match

Tutti i match (sia di torneo che individuali) condividono un set unificato di stati (**MatchStatus**):

- **Stati Torneo**: `pending` (in attesa di inizio) -> `playing` (in corso) -> `completed` (finito, attesa conferma) -> `validated` (confermato).
- **Stati Individuali**: `scheduled` (proposto/accettato) -> `in_progress` (giocato) -> `completed` (finito).
- **Stati Comuni**: `cancelled` (annullato).

Questa unificazione permette di tracciare le statistiche e gestire i risultati in modo centralizzato.

Una sfida a due si chiude con la **conferma di entrambi i giocatori** (ADR-051). Raggiunta la distanza chi vince conferma d'ufficio; nel formato libero conferma chi dichiara finita la partita. Da quel momento la partita è **in attesa di conferma** dell'altro giocatore.

- La partita in attesa di conferma è **giocata, non in corso**: non compare e non si etichetta mai come «in corso» — né fra le sfide della dashboard, né in «Stai già giocando» dell'avvio rapido, né fra le partite da giocare di `/match/`, né nell'elenco delle sfide, né nella sua pagina. Il suo stato è «In attesa di conferma». Nell'elenco delle sfide sta fra le **giocate** per chi aspetta e fra le **da confermare** per chi deve firmare. Lo stesso vale per la partita di altri due già dichiarata, che aspetta le decisioni dei giocatori. _(Modificato il 2026-10-18 su richiesta dell'utente: fino ad allora la partita restava in dashboard per **un giorno** dalla prima conferma, e in alcuni posti si leggeva «In corso».)_
- Chi ha almeno una partita in attesa della **propria** conferma non può lanciare una nuova sfida (proposta, avvio rapido) né accettarne una ricevuta, finché non la conferma o la rifiuta. Il blocco vale da subito, non dopo il giorno. Invece di un errore il sistema gli propone le partite da chiudere, ognuna con conferma e rifiuto, e chiusa l'ultima lo riporta a quello che stava facendo. Chi aspetta la conferma dell'avversario non è bloccato.
- Chi ha confermato ha chiuso la sua parte: può aprire **un'altra sfida con lo stesso avversario**, anche se quello non conferma mai la precedente. Le sfide in attesa si accumulano, e all'avversario si chiedono tutte. Finché nessuno dei due ha confermato, invece, i due stanno ancora giocando quella partita: un secondo avvio rapido fra loro riporta a lei, e lo stesso vale per chi deve confermare.
- Chi ha confermato può **ritirare** la sfida finché l'avversario non la conferma: la sfida è annullata, non conta per nessuno dei due in nessuna vista né per l'ELO, e l'avversario riceve un avviso. Lo può fare **solo chi ha firmato**: chi deve ancora firmare ha già il rifiuto. Dopo la conferma di entrambi la sfida non si ritira più, e una sfida senza firme si annulla, come prima, solo finché non è stato segnato niente.
- Alla prima firma l'avversario riceve una notifica che gli chiede di confermare o rifiutare. Quando le firme si **azzerano** — un rifiuto, un triangolo tolto, il referto TPA riaperto annullando l'ultima annotazione — la richiesta ancora da leggere si **ritira**: chiedeva di firmare un punteggio che non c'è più. Alla firma successiva ne parte una nuova, col punteggio nuovo. Lo stesso vale per la partita di altri due: riaperto il referto, le richieste ai due giocatori si ritirano, e alla nuova chiusura ripartono.
- La sfida **confermata da entrambi è conclusa**: il punteggio non si cambia più, né togliendo un triangolo dal segnapunti né annullando dal referto TPA, e i pulsanti per farlo non si mostrano. Lo stesso vale per ogni sfida conclusa — chiusa con un forfait, annullata, rifiutata, registrata da uno e già riscattata. Finché la sfida contro un non registrato non è riscattata, invece, chi l'ha registrata la può ancora correggere: un triangolo tolto la rimette in corso.
- La **sala** di una sfida si corregge in ogni stato, anche a sfida conclusa, da uno dei due giocatori o da chi ha segnato la partita di altri due. Non è il risultato: punteggio, firme ed ELO restano fermi e l'altro giocatore non deve confermare di nuovo, né riceve un avviso. La partita passa alla sala nuova in tutte le statistiche, anche per i mesi passati, e nella pagina della sfida resta scritto chi ha cambiato la sala, quando, e da quale a quale. _(Regola del 2026-12-31, decisa dall'utente.)_

_Nota del 2026-10-18: le ultime due regole sono scritte dopo due difetti trovati dall'utente. Togliere un triangolo da una sfida confermata da entrambi azzerava le firme e la lasciava confermata — uno stato che non esiste, con l'ELO globale già mosso da un punteggio che non c'era più. La specifica non prevedeva correzioni dopo la doppia firma, nemmeno il ritiro: la correzione è stata impedita, non resa possibile. E la richiesta di conferma partita alla chiusura del referto restava fra le notifiche dell'avversario anche dopo la riapertura, e portava a una sfida di nuovo in corso._

**La partita di altri due** (2026-10-17, ADR-084). Un **istruttore** o un **direttore** — non l'admin — può segnare la sfida fra due altri giocatori, tenendone il referto TPA: chi segna non può essere uno dei due. Il punteggio discende dal referto come sempre; quando chi segna lo chiude — a distanza raggiunta, o dopo almeno un triangolo nel formato libero — la partita è **dichiarata** e i due giocatori ricevono un avviso, con la descrizione della partita.

- **Nessuna firma d'ufficio**: né chi vince né chi segna firma al posto dei giocatori.
- Ogni giocatore **conferma** o **rifiuta**, una volta sola. Il rifiuto vuol dire «non la riconosco», e non toglie triangoli.
- **Un rifiuto basta**: se uno dei due rifiuta, prima o dopo la conferma dell'altro, la partita è **rifiutata** per tutti e due. Non conta per nessuno dei due, in nessuna vista né per l'ELO, e **non compare più ai due giocatori**: né fra le loro sfide, né nello storico, nel profilo o nelle statistiche. L'altro giocatore e chi l'ha segnata ricevono un avviso, con la descrizione della partita.
- Chi l'ha segnata la vede ancora, marcata «rifiutata», e può **correggerla** — il referto si riapre, conferme e rifiuti si azzerano e, quando lo richiude, i due ricevono di nuovo la richiesta di conferma — oppure **cancellarla**. Nessun altro può fare nessuna delle due cose.
- Con la conferma di **entrambi** la sfida è confermata (`validated`), come ogni sfida a due.
- La sfida di un terzo **non blocca** i due giocatori (non è una sfida che hanno chiesto) e non si **ritira**: lì i giocatori hanno conferma e rifiuto. Chi segna può **annullarla** finché nessuno dei due ha confermato, anche a triangoli segnati; dopo la prima conferma no, a meno che l'altro l'abbia rifiutata.

_Nota del 2026-10-17: regola nuova, decisa dall'utente (ADR-084, che emenda ADR-044 e ADR-083). Fino a questa data il referto lo teneva solo uno dei due giocatori, e chi vince firmava d'ufficio. Casi d'uso in `docs/usecases/sfide-e-certificazione.md`, UC12._

_Nota del 2026-10-18: il rifiuto e l'admin sono cambiati per decisione dell'utente (emendamento dell'ADR-084). Fino a questa data il rifiuto valeva solo per chi lo faceva — chi aveva confermato si teneva la partita — e con una conferma e un rifiuto la partita restava in corso per sempre, senza che nessuno potesse chiuderla. Lo stesso giorno l'admin ha smesso di poter segnare: «admin non dovrebbe segnare partite». Le partite già scritte con una conferma e un rifiuto sono diventate rifiutate con una migration, senza toccare l'ELO, da cui erano già fuori._

_Nota del 2026-10-17: le ultime due regole sono nuove, decise dall'utente. Fino a questa data una sfida firmata da uno solo restava in attesa per sempre se l'altro non firmava mai: l'annullamento era possibile solo prima del primo triangolo, e chi l'aveva firmata non aveva modo di toglierla. Il ritiro non è un secondo rifiuto: il rifiuto contesta il risultato e riapre la partita, il ritiro la toglie del tutto. Una sfida ritirata è una sfida annullata, e per la tabella dei livelli qui sotto non ha nessun livello. Prima della notifica all'avversario arrivava solo l'aggiornamento in tempo reale, che vede solo chi ha la pagina aperta. Casi d'uso in `docs/usecases/sfide-e-certificazione.md`, UC10._

_Nota del 2026-10-16: la regola sull'altra sfida con lo stesso avversario è nuova, decisa dall'utente. Fino a questa data l'avvio rapido riportava chiunque alla partita in corso fra i due, firmata o no: con un avversario che non usa l'app, aspettarne la firma voleva dire non poter più segnare una partita contro di lui. La doppia conferma resta la difesa contro chi bara — nessuno firma al posto dell'altro — e cambia solo che una firma mancante non blocca più chi ha già firmato. Casi d'uso in `docs/usecases/sfide-e-certificazione.md`._

_Nota del 2026-09-14: regole nuove, decise dall'utente. Prima una partita mai confermata restava «in corso» a tempo indeterminato, in dashboard e fuori, come l'ADR-051 aveva messo in conto fra le conseguenze negative; e nulla impediva a chi non confermava di aprire altre sfide. Il giorno si conta dalla prima conferma perché è il momento in cui la partita smette di aspettare un gioco e comincia ad aspettare una firma: una partita ancora da finire non è in attesa di nessuno._

### Livelli di certificazione

Un risultato vale quanto chi lo garantisce. Ogni partita ha un **livello di certificazione**, o nessuno:

| Partita | Livello | Conta per l'ELO |
|---|---|---|
| Partita di torneo conclusa | **Torneo** — l'ha garantita il direttore di gara | se ammessa (vedi «Rating» e ADR-049) |
| Sfida confermata da entrambi i giocatori | **Confermata** | sì, se non è un pareggio |
| Sfida chiusa con un forfait | **Confermata** — chi abbandona ammette la sconfitta | **no**, come il walkover nei tornei |
| Sfida firmata da un solo giocatore, in attesa dell'altro | **In attesa** | sì, se non è un pareggio |
| Sfida contro un non registrato, **registrata da un solo giocatore** (anche contestata, per chi l'ha registrata) | **In attesa** | sì, se non è un pareggio — anche contestata |
| Sfida contestata, per chi l'ha **contestata** | nessuno | (l'ELO di *Tutte* è di coppia: la conta) |
| Sfida senza firme, programmata, annullata o ritirata | nessuno | no |
| Sfida di un terzo, per il giocatore che l'ha **confermata** | **Confermata** | solo se l'hanno confermata **entrambi** |
| Sfida di un terzo, dichiarata, per il giocatore che non ha **ancora deciso** | **In attesa** | nella vista *Tutte* |
| Sfida di un terzo **rifiutata** da uno dei due | nessuno, per tutti e due | no |
| Partita di una gara che **attende la garanzia**, in corso o conclusa da meno di 7 giorni (ADR-093) | **Torneo** — lo storico lo segna «in attesa fino al …» | **no**, in nessuna vista, fino alla scadenza |
| Partita di una gara in attesa **definitiva** (passati i 7 giorni) | **Torneo** | sì, dalla scadenza |
| Partita di una gara **contestata** | **Torneo** — lo storico lo segna «gara contestata» | no |
| Partita di una gara in attesa, per chi ha detto **«non ho giocato»** | nessuno | no, per nessuno dei giocatori della partita |

Le prestazioni di un giocatore — ELO, vittorie, sconfitte e pareggi, TPA, runout — si leggono in **tre viste cumulative**:

1. **Tornei**: solo le partite di livello Torneo.
2. **Confermate**: Tornei più le sfide confermate. È la vista predefinita.
3. **Tutte**: Confermate più le sfide in attesa.

Ogni vista ha il suo ELO. Il TPA esiste solo nelle sfide, quindi ha due valori (Confermate e Tutte); nella vista Tornei non c'è. Una sfida in attesa vale il risultato dichiarato da chi l'ha firmata: il punteggio che ha accettato.

Nella sfida di un terzo il livello è **per giocatore** finché nessuno la rifiuta: la stessa partita può essere *Confermata* per chi l'ha confermata e *In attesa* per l'altro. Un rifiuto la toglie a tutti e due. L'ELO è una misura a coppie e resta per partita: conferma di entrambi → ELO di *Confermate*; dichiarata e nessun rifiuto → ELO di *Tutte*; rifiutata → fuori dall'ELO per tutti e due. _Nota del 2026-10-17 (ADR-084), emendata il 2026-10-18: fino a quella data chi aveva confermato teneva la partita anche se l'altro la rifiutava._

_Regola nuova del 2026-10-17, decisa dall'utente (ADR-083). Prima i numeri mescolavano i livelli senza dirlo, e TPA e runout contavano anche partite annullate o mai firmate. Casi d'uso in `docs/usecases/sfide-e-certificazione.md`._

### Quali partite contano nei numeri di un giocatore

_Regola del 2026-12-24, ADR-096._ I numeri di un giocatore contano le **stesse partite dello storico** nella vista predefinita: le partite di gara giocate e le sfide **confermate**, a due o a tre. La **X non conta mai**, e non è un avversario.

- Una partita **pari** è giocata: conta nel numero di partite e non è né vinta né persa.
- Nel testa a testa la linea segue l'ordine in cui le partite sono **finite**: sale di uno con una vittoria, scende di uno con una sconfitta, e col pari **resta dov'è**.

_Emendamento del 2026-12-28 (ADR-111): prima c'era la serie di vittorie, che il pari interrompeva. La pagina nuova non la mostra più._

### Settimane attive e «Per la community»

_Regola del 2026-12-27, decisa dall'utente (ADR-108)._ **XP, livelli, badge, missioni, serie di giorni e le loro classifiche non ci sono più**, con tutte le regole che li riguardavano. Classifiche delle gare ed ELO non cambiano. Al loro posto due letture dei fatti:

- **Settimane attive**: quante delle ultime **12** settimane, compresa quella in corso, una persona ha giocato una partita di gara o una sfida, o si è allenata con un esercizio, una scheda o un esame. Contano anche le sfide non ancora confermate. Chi salta una settimana scende di uno e non perde altro.
- **Per la community**, nel profilo: quanti giocatori hanno fatto la **prima gara** in una diretta da quella persona, quante **altre** persone hanno provato i suoi esercizi, quante sale che ha aggiunto sono state usate per giocare. Nessuna soglia e nessuna graduatoria; chi non ha niente da mostrare non vede la sezione.

## Rack

Un **rack** è relativo ad una disciplina come, ad esempio, "palla 8", "palla 9", "palla 10", "pool continuo", "one pocket". Il valore di default della disciplina viene dal set, che a sua volta prende il valore di default del match, che lo prende da turno, che lo prende come valore di default da gara.

> **Le regole numeriche di questo documento sono eseguibili.**
> Punteggi, classifiche, valore della X, cascata dei rifiuti ai playoff: ogni
> regola con un numero dentro ha un test che la cita in
> `tests/new/unit/test_specifiche_conformita.py`. Se cambi una regola qui,
> cambia il test nello stesso commit; se trovi che il codice diverge, il test
> va scritto `xfail(strict=True)` invece che adattato al codice. Il perché sta
> in `CLAUDE.md`, sezione «Prima di tutto: la specifica, se c'è».

### Classifica

Una **classifica** può essere collegata ad un turno, una **gara** o ad un **campionato**.

Esistono quattro sistemi di classifica:
- **RACK**: ordina per rack totali vinti (decrescente), poi spareggio
- **WINS**: ordina per match vinti (decrescente), poi differenza rack (decrescente), poi spareggio
- **POINTS**: ordina per punti (decrescente), poi la catena degli spareggi; ogni match dà i punti del suo esito — vittoria, pareggio, sconfitta — di norma **3, 1 e 0**
- **POSITION**: assegna punti per posizione nel tabellone (solo per gare a eliminazione). Come sistema **di un campionato** vuol dire **a piazzamenti**: ogni gara entra nella classifica generale col suo posto finale, qualunque sia il suo formato (vedi più sotto, nota del 2026-10-11)

**La classifica a punti** (2026-10-07, ADR-078). Il criterio principale sono **solo i punti**: le vittorie non contano da sole, e fra chi è a pari punti decide la catena degli spareggi. Quanto vale ogni esito lo **sceglie la gara**, anche una gara singola: punti per la vittoria, per il pareggio e per la sconfitta, numeri interi da 0 a 99, con la vittoria che vale almeno il pareggio, il pareggio almeno la sconfitta, e la vittoria più della sconfitta. Di norma 3, 1 e 0. Il campionato li **propone** alle sue gare, che li ricevono quando nascono (il campionato propone, la gara decide); come il sistema di classifica, a gara avviata non si cambiano. Gli esiti:

- una **vittoria** dà i punti della vittoria, una **sconfitta** quelli della sconfitta;
- la **X** vale una vittoria: i punti della vittoria e zero differenza rack; con l'esercizio al posto della X, i punti della vittoria e la differenza pari al punteggio della prova (la regola della X più sopra, «Strategia di abbinamento»). Nel **girone all'italiana** il riposo vale **zero punti** (nota del 2026-10-11, «Turno»);
- il **pareggio** — a esattamente N rack con N pari, o un match interrotto a tempo a parità fuori dal tabellone (vedi «Limite di tempo») — dà i punti del pareggio a entrambi;
- nel **trio** con un vincitore, lui prende i punti della vittoria e gli altri due quelli della sconfitta. **Senza vincitore**, chi è a pari merito in testa prende i punti del pareggio e il terzo, se è staccato, quelli della sconfitta: a 4-4-1 due pareggi e una sconfitta, a 3-3-3 tre pareggi. Chi si ritira dal trio non è mai in testa, e prende la sconfitta.

Le catene di default sono quelle a vittorie, col principale cambiato: nel turno punti → differenza rack → posizione al turno precedente → sorteggio; nella gara punti → differenza rack → spareggio SSR fino al 3° posto; nel campionato punti → differenza rack → SSR (somma) → posizione dopo la gara precedente → sorteggio. La **classifica generale** di un campionato a punti somma i punti delle classifiche finali delle gare, ciascuno moltiplicato per il peso della gara, come ogni altro numero. I vincoli sono quelli del sistema WINS: X semplice ammessa, match a set, pareggi a distanza pari, strategie _amalfi_, _casuale_ e _round robin_; il tabellone resta a piazzamenti (POSITION). _Nota del 2026-10-07: sistema nuovo, nato dalla gara settimanale «a pari punti conta lo scontro diretto»; nessuna gara esistente lo usa._

**Come si risolvono i pari merito** (2026-10-07, ADR-078). Il sistema dà il **criterio principale** (vittorie, rack vinti o punti); fra chi è pari sul principale decide una **catena di criteri**, applicati uno dopo l'altro. Le classifiche sono tre — del **turno**, della **gara** e del **campionato** — e ognuna ha la sua catena:

| Classifica | WINS | RACK | Chi resta pari |
|---|---|---|---|
| Turno (serve agli abbinamenti) | vittorie → differenza rack → posizione al turno precedente → sorteggio | rack vinti → posizione al turno precedente → sorteggio | nessuno: l'ordine è sempre completo |
| Gara (classifica finale) | vittorie → differenza rack → spareggio SSR fino al 3° posto | rack vinti → spareggio SSR fino al 3° posto | condivide la posizione (1, 2, 2, 4) |
| Campionato (classifica generale) | vittorie → differenza rack → SSR (somma) → posizione dopo la gara precedente → sorteggio | rack vinti → SSR (somma) → posizione dopo la gara precedente → sorteggio | nessuno: l'ordine è sempre completo |

Il **sorteggio** è deterministico: la stessa classifica a ogni lettura, ma non l'ordine di iscrizione. Nel turno e nella gara discende dal seme del sorteggio della gara, nel campionato dal campionato. Lo **spareggio SSR** non entra nella classifica di turno: si gioca a gara finita. Nella gara vale fino al posto indicato (di norma il podio) e, se la gara non prevede lo spareggio, non c'è. Chi non ha tirato viene dopo chi ha tirato e fatto zero.

**Come si mostra il pari merito** (2026-10-11). Sono **a pari merito** i giocatori uguali su tutti i criteri della catena **tranne il sorteggio**. Il sorteggio ordina le righe e decide dove serve una posizione sola — gli abbinamenti del turno, chi passa al tabellone dopo i gironi, gli inviti e la zona playoff, i punti del piazzamento, i premi — ma non toglie il pari merito alla posizione **mostrata**: chi è pari merito si mostra alla **posizione più alta** del gruppo, e lo si dice. Due giocatori con 2 vittorie e +6 che il sorteggio ha messo 1° e 2° sono mostrati entrambi al 1° posto, e il terzo al 3° (1, 1, 3); nella tessera ognuno dei due legge «Sei 1° pari merito su 4» (nel girone, «Sei 1° pari merito su 4 nel girone B»). Vale per ogni posizione mostrata: classifiche del turno e della gara (anche per girone), schermo in sala, tessere, podio, classifica generale del campionato e storico; la freccia di tendenza confronta posizioni mostrate. L'ordine delle righe resta quello della catena, e dove la posizione decide qualcosa decide quella col sorteggio: se due giocatori pari merito all'8° posto si contendono l'ultimo posto nella zona playoff, sono mostrati entrambi all'8° e la riga «Fuori dai playoff» passa fra i due. Chi la catena lascia pari senza sorteggio condivide già la posizione che decide (1, 2, 2, 4), e lì niente cambia. Lo stesso per le **bande del tabellone** (eliminazione diretta, doppio KO, tabellone dopo i gironi): i quattro quartifinalisti si mostrano «5° pari merito» e i due semifinalisti sconfitti senza finalina «3° pari merito», con gli stessi punti del posto condiviso. _Nota del 2026-10-11, sulle bande: fino a questa data mostravano l'intervallo «5°–8°» e «3°–4°» (issue #240); l'utente ha deciso che seguono la regola di tutte le classifiche (ADR-040, emendamento)._ _Nota del 2026-10-11: fino a questa data la posizione mostrata era quella del sorteggio, quindi uno dei due pari merito leggeva «Sei 2°». L'utente ha deciso: «Il pari merito va sempre sulla posizione più alta. Se uno è pari merito col primo allora è primo pari merito, non secondo. La tessera deve dire che è n-esimo pari merito.» Le righe già calcolate si correggono al ricalcolo successivo._

_Nota del 2026-10-07: le catene di turno RACK, l'ultima risorsa del turno e la coda della classifica generale sono cambiate per decisione dell'utente. Prima il turno RACK era «rack → SSR → differenza rack → posizione precedente → id del giocatore», cioè con due criteri che la regola qui sopra non nomina; l'ultima risorsa del turno era l'id, cioè l'ordine di registrazione; nella classifica generale due giocatori pari restavano nell'ordine in cui comparivano nei dati, con posizioni progressive. La classifica di turno WINS e le due classifiche di gara restano quelle di prima._

**Le catene si configurano** (2026-10-07, ADR-078). Quelle della tabella sono le catene **di default**. Il direttore le può cambiare, per ogni gara e per ogni campionato, aggiungendo, togliendo e spostando i criteri: scontri diretti, differenza triangoli, triangoli vinti, vittorie, spareggio SSR fino al N° posto, posizione precedente, sorteggio (la classifica generale di un campionato a piazzamenti ha criteri suoi, vedi «Come una gara entra nel campionato»). Regole:

- il **criterio principale** non entra nella catena: due giocatori ci arrivano proprio perché lì sono pari (a vittorie, «vittorie» non si sceglie);
- il **sorteggio** è sempre l'ultimo; nel turno e nel campionato c'è sempre, anche se nessuno lo sceglie, perché l'ordine dev'essere completo;
- lo **spareggio SSR** compare al massimo una volta e mai nella catena di turno; nella gara ha il suo posto «fino al N°» (di norma 3), nel campionato è la somma degli spareggi delle gare;
- una catena di gara **vuota** è ammessa: chi è pari sul principale resta pari.

La **gara** ha la catena di turno e la catena di gara; il **campionato** le propone alle sue gare, che le ricevono quando nascono e le possono cambiare (il campionato propone, la gara decide), e ha in più la catena della **classifica generale**, che è solo sua. Una gara singola parte dalle catene di default. La catena di gara si cambia finché lo spareggio non è cominciato e vale subito; la catena di turno è una regola di gioco e, a gara avviata, vale **dal turno successivo**: la classifica di un turno già cominciato si fa con la catena di allora, anche se la si ricalcola dopo una correzione. Cambiando il sistema di classifica, una catena che era quella di default del sistema vecchio diventa quella del nuovo; una catena scelta resta, senza il criterio diventato principale. Sul tabellone (POSITION) le catene di turno e di gara non si usano; la catena della classifica generale sì, anche nei campionati a tabellone (2026-10-11). La frase «A pari vittorie conta …, poi …» che ne discende compare nel regolamento e nella pagina pubblica della gara e del campionato.

**Lo scontro diretto** (2026-10-07). Fra i giocatori a pari merito, ogni coppia che si è incontrata dice chi sta davanti: chi ha vinto più scontri fra i due — più partite fra gli stessi due, anche in gare diverse del campionato, si contano tutte; a parità, o con un pareggio, quella coppia non dice niente. La X e il trio non sono scontri, e nel campionato non contano le gare che pesano zero. Chi si è battuto a vicenda in giro (A ha battuto B, B ha battuto C, C ha battuto A) resta pari sullo scontro. Poi si mettono in fila: a ogni passo, fra chi non ha più nessuno davanti per gli scontri, decide il criterio successivo della catena. Così nessun risultato diretto viene rovesciato, e fra chi non si è incontrato decide il criterio dopo. Con due giocatori pari è la regola semplice: se si sono affrontati sta davanti chi ha vinto, altrimenti decide il criterio dopo.

_Nota del 2026-10-07: fino a questa data, fra tre o più pari lo scontro diretto era una mini-classifica sulle partite fra loro, che non decideva se non si erano incontrati tutti. Nessuna gara lo usava: non è nelle catene di default._

_Nota del 2026-10-07: fino a questa data lo spareggio era un interruttore della gara («spareggio sì/no, fino al N° posto») e le catene non si sceglievano. Ogni gara esistente ha ricevuto la catena di gara che riproduce il suo interruttore: con lo spareggio, `differenza → SSR fino al N°` (a vittorie) o `SSR fino al N°` (a triangoli); senza, la stessa catena senza lo spareggio. Nessuna classifica già vista cambia._

**La classifica a gironi** (2026-10-11, ADR-076). In una gara a più gironi le classifiche di turno e di gara sono due classifiche in una:

- **dentro il girone** ognuno si ordina col sistema e la catena della gara, come in un girone unico. Lo scontro diretto vale fra i pari dello stesso girone, che si sono incontrati;
- **nella gara** (senza fase finale) vengono prima tutti i **primi** dei gironi, ordinati fra loro, poi tutti i **secondi**, e così via. Fra gironi di taglia diversa i totali non si confrontano: un girone da 6 gioca 5 partite a testa, uno da 5 ne gioca 4. Il confronto si fa **per partita giocata**: vittorie, rack vinti, differenza rack e punti divisi per le partite giocate davvero. Il riposo non è una partita giocata e non entra né nei numeri né nel divisore; la vittoria a tavolino contro un escluso sì. Esempio: il primo del girone da 6 con 4 vittorie su 5 (12 punti, 2,4 a partita) viene **dopo** il primo del girone da 5 con 4 su 4 (12 punti, 3 a partita), e **prima** di quello con 3 su 4 (9 punti, 2,25 a partita). Fra gironi diversi lo **scontro diretto non decide** — non si sono incontrati — e si passa al criterio dopo; chi resta pari condivide la posizione, come in ogni classifica di gara, e lo spareggio SSR, se c'è, guarda la posizione vera nella gara (i secondi di due gironi sono al 3° posto).

Con il **tabellone dopo i gironi** la classifica finale della gara si compone così (2026-10-11):

- prima chi ha giocato il tabellone, nell'ordine in cui ne è uscito: 1° e 2° dalla finale, 3° e 4° dalla finalina; **senza finalina** i due semifinalisti sconfitti sono **terzi a pari merito**;
- chi esce allo stesso turno prima della semifinale (quarti, ottavi) si ordina per **piazzamento nel girone** — prima i secondi, poi i terzi — e a pari piazzamento come nella classifica a gironi, per partita giocata; chi resta pari condivide il posto;
- poi i **non qualificati**, nell'ordine della classifica a gironi.

Esempio: due gironi da 4, `K` = 2, con finalina. La finale la vince 1ºA su 1ºB, la finalina 2ºB su 2ºA: 1º 1ºA, 2º 1ºB, 3º 2ºB, 4º 2ºA, poi i terzi dei due gironi e infine i quarti. Il sistema di classifica della gara (vittorie, rack o punti) ordina i gironi; il podio lo dà il tabellone, e per questo **lo spareggio SSR non si gioca**, come sul tabellone (ADR-040). Mentre il tabellone si gioca, la classifica del turno mette in cima chi è ancora in corsa, nell'ordine dei gironi; i numeri (vittorie, rack, punti) restano quelli dei gironi. Nel campionato a piazzamenti la gara entra con questo posto.

Con le **finali per piazzamento** ogni finale assegna **due posti**, nell'ordine delle coppie: il vincitore della finale 1°/2° è 1°, il perdente 2°; il vincitore della finale 3°/4° è 3°, e così via; chi si è classificato direttamente viene dopo l'ultima coppia. Pari merito non ce ne sono, perché ogni finale ha un vincitore, tranne la coppia che non ha giocato perché ritirata per intero. Esempio: due gironi, 5 + 4. 1ºA–1ºB la vince 1ºB, 2ºA–2ºB la vince 2ºA, 3ºA–3ºB la vince 3ºB, 4ºA–4ºB la vince 4ºA: 1º 1ºB, 2º 1ºA, 3º 2ºA, 4º 2ºB, 5º 3ºB, 6º 3ºA, 7º 4ºA, 8º 4ºB, 9º 5ºA. **Lo spareggio SSR non si gioca**. Mentre si giocano le finali, la classifica del turno mette ogni coppia ai suoi due posti, nell'ordine dei gironi finché la finale non è decisa; i numeri restano quelli dei gironi. _Nota del 2026-10-12._

La classifica di gara conserva per ognuno il **girone** e la **posizione nel girone**. Nella classifica del campionato una gara a più gironi entra col suo **piazzamento**: i gironi esistono solo nei campionati a piazzamenti (vedi sotto, nota del 2026-10-11).

**Come una gara entra nel campionato** (2026-10-11, ADR-080). Un campionato sceglie fra due modi:

- **sommando i totali** (sistema WINS, RACK o POINTS): la classifica generale somma vittorie, rack o punti delle classifiche finali delle gare, ciascuno moltiplicato per il peso della gara. Le gare usano tutte il sistema del campionato e restano a **girone unico**;
- **a piazzamenti** (sistema POSITION): ogni gara dà al giocatore i **punti del posto** che ha preso nella sua classifica finale, con la tabella dei punti per posizione del campionato (di norma 25, 18, 15, 12, poi 8 dal 5° all'8° e 4 dal 9° al 16°), moltiplicati per il peso della gara. Le gare possono avere **formati diversi** nello stesso campionato — _amalfi_, _casuale_, girone all'italiana a uno o più gironi, tabellone — perché ognuna produce una classifica finale completa. Il sistema della gara serve solo a ordinare quella serata: lo **propone il campionato** (vittorie, rack o punti; di norma vittorie) e la gara lo può cambiare; sul tabellone è il piazzamento del tabellone. Chi non gioca una gara prende **zero** punti da quella gara. Chi è a **pari merito** nella classifica finale di una gara — le fasce del tabellone, o chi la catena di gara lascia pari — prende i punti del posto che condivide: due secondi prendono entrambi i punti del 2°. Un posto oltre l'ultimo della tabella vale **zero**. Per le gare più grandi il direttore può **aggiungere alla tabella le fasce successive** — 17°-32°, 33°-64°, 65°-128° — che nascono a zero *(aggiunto il 2026-12-27, issue #237: prima il modulo si fermava al 16°)*. Nella classifica generale a piazzamenti si ordina per **punti**; a pari punti decide la **catena della classifica generale**, che il direttore sceglie come negli altri campionati, ma con criteri suoi:

- **migliori piazzamenti**: chi ha più primi posti; a pari primi posti, chi ha più secondi; poi più terzi, e così via. Il posto è quello della classifica finale della gara: due secondi a pari merito contano entrambi come un secondo posto. Un piazzamento pesa come i punti della gara: una gara a peso zero non conta, una gara a peso 2 conta due volte;
- **posizione dopo la gara precedente**;
- **scontri diretti**, con la regola di sempre (più sotto, «Lo scontro diretto»);
- **sorteggio**, sempre ultimo.

Vittorie, rack e differenza rack **non** sono criteri ammessi, e nemmeno lo spareggio SSR. Di norma: migliori piazzamenti, poi sorteggio. L'ordine è sempre completo, come in ogni classifica generale. _Nota del 2026-10-11: fino a questa data, a pari punti decidevano vittorie e differenza rack sommate su tutte le gare, e chi restava pari condivideva il posto. L'utente ha deciso che non va bene: con gironi di taglia diversa chi sta nel girone più numeroso gioca una partita in più, e porta più vittorie a parità di bravura. In produzione nessun campionato era a piazzamenti, quindi nessuna classifica già vista cambia._

Un campionato che propone il tabellone è sempre a piazzamenti. _Nota del 2026-10-11: fino a questa data il campionato a piazzamenti esisteva solo per i campionati a tabellone, e la regola qui sotto — «tutte le gare usano lo stesso sistema» — valeva per tutti. L'utente ha deciso che sommare i totali di gare con gironi di taglia diversa non è sensato, perché chi sta nel girone più numeroso gioca una partita in più: chi vuole i gironi in un campionato sceglie i piazzamenti, che ammettono ogni formato; chi somma i totali resta a girone unico. I campionati a tabellone già esistenti non cambiano: erano già a piazzamenti._

Nei campionati che **sommano i totali** tutte le gare devono usare lo stesso sistema di classifica *(modificato il 2026-10-11: prima valeva per ogni campionato)*. La gara di playoff lo segue quando il suo punteggio **si somma** a quello del campionato (modalità «Campionato + gara di playoff»), e per questo in quella modalità non può essere a tabellone se il campionato non lo è; quando invece la classifica finale è **solo quella dei playoff** della finale conta soltanto l'ordine d'arrivo, quindi può avere un sistema e una strategia diversi, tabellone compreso (e allora è POSITION, l'unico sistema che un tabellone ammette). Per questo non si passa alla modalità sommata se la finale ha già un sistema diverso da quello del campionato, o una strategia a tabellone. In un campionato **a piazzamenti** la finale entra col suo posto come ogni altra gara, quindi si somma qualunque sia il suo formato. Il resto della finale — turni, distanza, disciplina, gestione dei dispari — si eredita come valore iniziale e si può cambiare in entrambe le modalità. Il sistema del campionato — anche il passaggio fra «sommando i totali» e «a piazzamenti» — si può cambiare finché nessuna gara del campionato è stata **avviata**, anche se ha già degli iscritti *(modificato il 2026-09-29, ADR-075: prima bastava una gara con le iscrizioni aperte)*: dopo, cambierebbe le regole a chi ha già giocato; prima, il cambio arriva a tutte le gare e resta nella storia di ciascuna — passando ai piazzamenti ogni gara tiene il sistema della sua serata; passando a sommare i totali le gare ricevono il sistema del campionato e il girone unico, e una gara a tabellone ferma il cambio *(precisato il 2026-09-14: fino ad allora la gara di playoff nasceva a vittorie qualunque fosse il sistema, e il cambio sul campionato lasciava le gare già create col sistema vecchio)*. La classifica del campionato aggrega sommando le classifiche delle singole gare.

> **Nota (2026-10-15), classifica decisa dalla finale.** Quando la classifica finale è **solo quella dei playoff**, chi ha giocato la finale occupa le prime posizioni nell'ordine d'arrivo della finale e gli altri seguono nell'ordine del campionato. Chi in finale è arrivato **pari merito** (stessa posizione mostrata nella classifica della gara) resta pari merito anche nella classifica del campionato, alla posizione più alta, e fra loro le righe vanno in **ordine alfabetico**. In pagina la parte decisa dalla finale ha un colore suo e le colonne **della finale**, nel sistema della finale; i totali del campionato stanno sotto il nome, e la nota dice che la colonna Gare conta anche la finale. Decisione dell'utente: fino a questa data i pari della finale erano separati dall'id del giocatore (campionato 5: MARCO e FLAVIO, sesti pari in finale, risultavano 7° e 6°), e le colonne mostravano solo il campionato, che da solo non spiegava l'ordine.

Per i dettagli completi sul sistema di classificazione, vincoli e combinazioni valide, vedi [CLASSIFICATION_SYSTEM.md](CLASSIFICATION_SYSTEM.md).

### Playoff

I **playoff** sono una **gara** speciale a cui per iscriversi occorre avere alcune caratteristiche. Ad esempio un campionato può definire un playoff per i primi 6 classificati. Oppure un playoff Elite per i primi 6 e Academy per i secondi 6. Oppure, ancora, un playoff solo per i giocatori dal terzo posto in giù che hanno partecipato ad almeno 5 gare del campionato.
Alla fine del campionato i giocatori che soddisfano i criteri del playoff ricevono una notifica di accesso ai playoff e possono iscriversi o rifiutare. Nei playoff con un numero limitato di partecipanti (ad esempio i primi 6), se un giocatore rifiuta, la notifica passa al primo degli esclusi e così via fino a quando un numero di giocatori pari ai posti disponibili ha dato l'ok oppure sono finiti i giocatori. 

La gara di playoff **non ha una fase di iscrizioni**: gli iscritti sono chi ha accettato l'invito, quindi la gara nasce in preparazione e il direttore la avvia da lì, senza aprire nessuna finestra; se annulla l'avvio, torna in preparazione. Il playoff si gioca con chi ha accettato, anche se sono meno dei posti: la gara di playoff chiede almeno **due** iscritti, non il minimo delle gare di serata. Gli inviti partono prima che il direttore crei la gara, e le risposte non arrivano tutte insieme: chi accetta dopo la creazione — compreso il primo degli esclusi chiamato da un rifiuto — **entra fra gli iscritti** fino all'avvio del primo turno, e allo stesso modo il direttore aggiunge o toglie qualificati fino all'avvio. **All'avvio** gli inviti ancora senza risposta scadono e nessun altro viene chiamato: la finale è cominciata. Se il direttore **annulla l'avvio**, gli inviti chiusi proprio da quell'avvio tornano in attesa, purché la loro scadenza non sia ancora passata, e chi non aveva risposto può accettare ed entrare come prima; gli inviti scaduti per la loro scadenza o già sostituiti restano come sono. Il limite dei posti vale **per la cascata degli inviti**: chi accetta tardi e trova i posti pieni va in lista d'attesa. Un giocatore **aggiunto a mano dal direttore** entra invece sempre, prima e dopo la creazione della gara, anche oltre i posti, e il massimo della gara non ne blocca l'avvio: è una sua decisione esplicita. La **parità** invece vale anche per lui: se la gara non ammette un numero dispari di giocatori — né X né trio — chi renderebbe dispari gli iscritti aspetta in lista d'attesa come gli altri, finché non arriva un secondo giocatore, e intanto la gara resta avviabile.

> **Nota (2026-09-13).** Fino a questa data la gara di playoff nasceva col minimo di sei iscritti, quindi un playoff da quattro posti non partiva nemmeno con quattro sì; e la lista si congelava alla **creazione** della gara, per cui chi accettava dopo restava confermato ma fuori, senza modo di rientrare. L'ordine «prima gli inviti, poi la gara» resta: cambia il momento in cui la lista si chiude.

> **Nota (2026-09-13, sera).** Fino a questa data per avviare il playoff il direttore doveva **aprire le iscrizioni**, con inizio e fine, su una gara a cui non si iscrive nessuno: inviti, accettazioni e rifiuti erano già avvenuti. Ora la gara di playoff si avvia dalla preparazione e aprirne le iscrizioni è rifiutato. Le gare di playoff già aperte prima di questa data si avviano come prima.

> **Nota (2026-09-16).** Un invito **scaduto** non è definitivo per il direttore: fino all'avvio della gara di playoff può **accettarlo per conto del giocatore**, e chi rientra così entra d'ufficio, anche oltre i posti, con scritto chi ha registrato la risposta. Rifiutarlo non ha senso, perché il posto è già libero e il sostituto, se c'era, è già stato chiamato alla scadenza. Nasce dal campionato 4: la scadenza coincideva con l'orario di gioco, dieci inviti sono scaduti quando il direttore ha aperto la pagina per avviare la finale, e la lista non gli offriva più niente — la finale è stata giocata in una gara a parte. Per lo stesso motivo il foglio della data avverte quando la scadenza coincide con l'orario di gioco o lo supera.

### Challenge

Una **challenge** è una gara di abilità che un giocatore può affrontare da solo. Consiste in una immagine, che mostra la disposizione delle biglie sul tavolo e un testo di spiegazione. È identificata da un nome. 
Ha un punteggio minimo e massimo oppure un superato/non superato. 
I risultati delle **challenge** compaiono nelle statistiche individuali dei giocatori.  
``admin`` può vedere le statistiche delle **challenge** (numero di giocatori che hanno tentato, numero di tentativi, punteggio medio, numero di giocatori con punteggio massimo, punteggio mediano)
Un giocatore può scegliere una **challenge** da un elenco generale o da quelle che ha già provato o dalle sue preferite.
Un giocatore può aggiungere/togliere una **challenge** dalle sue preferite.

> **Nota (2026-09-19) — il profilo dell'esercizio.** Oltre a *come si valuta*, un esercizio dice **che cosa allena**. Ha zero, una o più **abilità** (Fondamentali, Tiro, Battente, Posizione, Sponde, Difesa, Spaccata), **al più tre**, e zero, uno o più **gesti** (stop, stun, follow, draw, spin, forza, bank, kick, jump, massé), senza tetto: i due vocabolari sono fissi di piattaforma. Ha un **livello dichiarato da 1 a 5**, facoltativo; una **famiglia** con un **passo** (da 1 in su), liberi di chi lo crea; e dice se **la bianca** si rimette a ogni tiro o resta dove si ferma. Può avere **varianti** etichettate (destra e sinistra, A e B): sono lo stesso esercizio, e le prove si registrano separate. Una variante che ha già delle prove si rinomina, non si toglie. Gli esercizi nati prima restano senza profilo finché chi li ha creati non lo scrive.
>
> Un giocatore può dare a un esercizio un **voto da 1 a 5**, uno solo, che può cambiare; **vota solo chi l'ha provato**, cioè chi ha almeno una prova conclusa, dal catalogo o in gara. Accanto al voto si mostra **quanti giocatori l'hanno provato**, contati allo stesso modo.

> **Nota (2026-09-20) — la prova fatta di colpi.** Un esercizio dice anche **come si registra**: *col totale* — il punteggio, o l'esito, scritto a fine prova, com'è sempre stato — oppure **colpo per colpo**. Colpo per colpo la prova è una sequenza di **N colpi**, con N fissato da chi crea l'esercizio (da 1 a 100), e ogni colpo ha un esito: **non imbucata**, che vale zero e **non ha una posizione**, oppure **imbucata**, con il punto in cui si è fermata la battente. Il disegno dell'esercizio porta **un bersaglio**, uno solo: un centro sul panno e da uno a cinque **anelli** concentrici di uguale spessore — lo spessore si misura in **quarti di diamante** — ciascuno col suo valore in punti, dal centro verso l'esterno. Il colpo imbucato vale i punti dell'anello in cui si ferma la battente; **sul confine fra due anelli vale quello esterno**; fuori dall'ultimo anello vale zero. I punti si fissano sul colpo quando lo si registra: se poi l'autore sposta il bersaglio, i colpi già tirati valgono quello che valevano. Il punteggio della prova è la **somma dei colpi** e non si scrive a mano; il massimo dell'esercizio è N per il valore più alto. La prova si chiude **con un gesto**, dopo l'ultimo colpo; finché è aperta si può annullare l'ultimo colpo, e una prova lasciata a metà si riprende. Una prova aperta non conta in nessuna statistica.
>
> Da una prova così nascono due percentuali distinte. **Imbucate** = colpi imbucati su colpi tirati. **Posizione** = media, sui **soli colpi imbucati**, di `1 − distanza dal centro ÷ raggio esterno del bersaglio`, mai sotto zero: un colpo non imbucato non ha un punto, quindi non entra. In **esami e gare** un esercizio colpo per colpo si registra ancora col totale digitato, sul massimo derivato.

> **Nota (2026-09-20) — l'esercizio con estrazione.** Un esercizio può avere una **componente casuale, estratta dall'app prima di ogni colpo**. Chi lo crea dichiara da una a tre **liste** di voci già scritte a parole («1 sponda», «2 sponde», «3 o più sponde»; «bilia 1» … «bilia 10»), ciascuna con almeno due voci, e una **scala di esiti**: da due a otto voci con un nome e un valore in punti da 0 a 99, di cui almeno una maggiore di zero. Prima di ogni colpo l'app pesca **una voce da ogni lista, indipendentemente**, e le compone in una consegna: «3 o più sponde, bilia 7». A colpo tirato si sceglie l'esito, e il colpo vale i punti di quella voce. Il punteggio della prova è la somma dei colpi e il massimo è i colpi per il valore più alto della scala. La consegna in attesa **si persiste**: ricaricare la pagina non la cambia, e annullare un colpo la rimette in attesa com'era.
>
> **In esami e gare un esercizio con estrazione non si può mettere**: a due persone uscirebbero consegne diverse, quindi prove non confrontabili, e lì si certifica e si fa classifica. Nell'allenamento in autonomia quella stessa casualità è il senso dell'esercizio.

### Esame

Un **esame** è una sequenza ordinata di **challenge**, ciascuna con il proprio
punteggio massimo *per quell'esame* — lo stesso drill può valere 10 in un esame e
15 in un altro.

L'esito è **booleano**: superato o non superato. Niente voto, niente griglia di
valutazione, nessuna nota. La ragione sta in ADR-042: chi certifica lo fa in
piedi accanto a un tavolo, e un sì/no è un fatto che si registra in un gesto,
mentre un voto è un giudizio che va argomentato e che il giorno dopo si contesta.

Un esame si può affrontare in due modi:

- **in autonomia**, come allenamento. Non certifica mai, nemmeno a posteriori;
- **davanti a un esaminatore**, di persona. È l'unica modalità che certifica, e
  il candidato deve **accettare esplicitamente l'inizio** prima che qualsiasi
  punteggio sia registrabile.

_Nota del 2026-12-29 (ADR-119)._ Un esame può avere un **livello**, da 1 a 9, che
decide chi lo compone. Gli esami a livelli formano una scala: il prossimo è il
gradino dopo il più alto superato. Il livello mette in ordine e non vincola: un
esame si chiede anche senza aver superato quello prima.

A comporre e somministrare un esame è un **esaminatore** — un ruolo *concedibile*
e ortogonale a quello primario (ADR-041), non un `director`: chi lo riceve resta
player, e continua a iscriversi alle gare e a sostenere esami altrui. Il ruolo lo
concede un admin oppure un altro esaminatore.

Il creatore di un esame può aggiungere **co-esaminatori**, così che i candidati
non dipendano da lui solo.

L'esame certificato richiede un **appuntamento**: il candidato chiede a uno o più
esaminatori, si concorda data, ora e sala con controproposte a oltranza, e il
primo esaminatore che accetta chiude la richiesta per gli altri.

Gli esami compaiono nelle statistiche di ``admin`` e dell'esaminatore che li
somministra. Nel profilo del giocatore, quelli certificati portano il badge
«certificato da …»; quelli in autonomia no.

## Casi d'uso

### Utente guest

#### Registrazione

L'utente si registra scegliendo uno username (case sensitive, unico), email, telefono (opzionale), password

#### Login

Inserisce userid e password del proprio account. Gli utenti devono verificare la propria email per attivare completamente tutte le funzionalità dell'account (invio email, notifiche avanzate).

#### Verifica Email

Dopo la registrazione, il sistema invia un'email automatica con un link di verifica. L'utente può anche richiedere l'invio di un nuovo link dal proprio profilo. Lo stato di verifica è tracciato tramite il campo `is_verified`.

#### Recupero Password

Se un utente dimentica la propria password, può richiederne il reset fornendo l'email. Riceverà un link sicuro e temporaneo per impostare una nuova password.

#### Vista complessiva

Dalla home accede alla lista dei campionati e delle gare standalone con informazioni generali e relative classifiche.

#### Vista campionato

Scegliendo un campionato può vedere le gare giocate e le informazioni sulle gare future con informazioni e relative classifiche.

#### Vista gara

Scegliendo una gara può vedere l'elenco dei giocatori iscritti (username), i turni passati, le classifiche di turno, i risultati dei match finiti, gli eventuali accoppiamenti del turno successivo, i risultati dei match in tempo reale. 

### Utente player

#### Cancellazione

Soft delete con pseudonimizzazione. Vengono cancellati i dati dell'anagrafica e l'utente non può più loggarsi. Vengono mantenute le partite già giocate. 
Il vecchio userid viene mostrato solo nelle statistiche personali degli utenti `player` che hanno giocato con lui. 
Nella vista relativa alle vecchie gare e vecchi campionati, viene mostrato solo lo pseudonimo.
Le iscrizioni a nuove gare che non sono ancora iniziate vengono cancellate. Se la gara è iniziata, la cancellazione viene gestita come se fosse un forfait.

#### Dashboard 

La home mostra le attività in corso: campionati in corso, gare standalone in corso, match singoli programmati, proposte di match da parte di altri utenti.

_Nota del 2026-09-14: un match singolo in attesa di conferma da più di un giorno non è più un'attività in corso e non compare nella home; resta fra le sfide. Vedi «Ciclo di vita dei Match»._

_Nota del 2026-10-18: non compare nella home nemmeno nel primo giorno. Una sfida giocata fino alla fine che aspetta solo una firma non è in corso (richiesta dell'utente)._

##### Vista Campionato

#### Profilo

L'utente ha la possiblità di rendersi disponibile a giocare match individuali in una o più sale biliardo. Nell'elenco di tutte le sale disponibili imposta per quali vuole gli vengano mostrate le opportunità di match individuali.

#### Statistiche personali

Sono di chi le apre, e nascono dalle partite (ADR-111). Regole, tutte del 2026-12-28:

- Il **periodo** è di 3 mesi, 12 mesi o sempre; di norma 12 mesi. Si conta nel fuso di chi legge, oggi compreso.
- Sotto le **5 partite** si mostrano i conti e non una percentuale.
- **All'ultimo triangolo** è una partita finita con un triangolo di scarto. Vale il punteggio finale, vantaggio dell'handicap compreso. Non contano le partite a set e quelle a tre.
- **Alla pari** sono due giocatori con al massimo **50 punti** di Elo di differenza, prima della partita. Contano solo le partite che hanno mosso l'Elo.
- **Contro le attese** si misura in **triangoli**: quelli vinti, e quelli attesi con la probabilità del motore dell'Elo. Con 50 punti di differenza il più forte dovrebbe vincere il 59% dei triangoli.
- **I piazzamenti** contano le gare **concluse** di cui la vista mostra almeno una partita, con almeno due giocatori in classifica. Il posto è quello mostrato («Come si mostra il pari merito»).
- **Davanti agli altri** è la parte degli altri giocatori in classifica arrivata **dopo**: chi è a pari merito non è dietro. Un quinto posto su 30 vale l'86%, un quinto su 6 il 20%. La media si dice da **5 gare** in su.
- **Quanto si è cambiati in allenamento** si misura **sugli stessi esercizi**: quelli fatti nel periodo e in quello di pari durata subito prima. Si fa la differenza per ciascuno, in punti su cento di quello che si poteva prendere, e poi la media: **ogni esercizio pesa uno**, quante che siano le prove (ADR-112). Con «Sempre» il confronto non c'è.
- Un **obiettivo su un'abilità** parte da dove si era e si muove con lo stesso cambiamento, fra l'ultimo mese e il mese prima dell'obiettivo.
- Un **record** è un punteggio più alto di tutti quelli prima: la prima prova di un esercizio non lo è.
- Il **profilo di un altro** mostra le stesse misure, con le stesse regole, e **solo ciò che la persona ha scelto**: «Statistiche» le partite e i loro giorni, «Classifiche» i piazzamenti, «Partite recenti» le ultime 10, «Statistiche esercizi» l'allenamento. L'Elo si vede con «Statistiche» ed «Elo» accesi, e solo a chi è entrato. Una partita o una gara **nascosta** non entra in nessun numero. L'amministratore vede tutto.
- Le **ore** sono quelle delle sedute chiuse. Una seduta più lunga di **8 ore** è stata dimenticata aperta e non conta.
- **Cosa dicono i numeri** sceglie al massimo tre fatti, quelli con lo scarto più grande in punti percentuali.

##### Direzioni

La sezione di chi organizza. Regole tutte del 2026-12-30 (ADR-128):

- Compare a chi ha **concluso almeno una gara di cui è titolare**. Contano le stesse gare di «Gare dirette» nel profilo: niente prove, niente gare contestate, niente gare in cui si è solo co-direttori.
- Gli **iscritti** comprendono chi si è ritirato a gara iniziata, non chi è rimasto in lista d'attesa. È **alla prima gara con te** chi non era mai stato iscritto a una tua gara conclusa, anche fuori dal periodo.
- **Chi torna** è la parte degli iscritti di una gara che c'era anche alla tua gara **successiva**. Chi dirige non si conta. Sotto i **5 iscritti** si mostrano i conti e non una percentuale.
- **Non si vede da due gare** chi è venuto ad almeno **3** tue gare e manca alle ultime **2**. Non dipende dal periodo. Si leggono al massimo 5 nomi.
- Le **finali dei playoff** hanno solo invitati: non contano per chi torna, per chi manca e per quando ci si iscrive.
- Una **serata** va dalla prima partita cominciata all'ultima finita. Conta se dura **da 1 a 12 ore**, e «di solito» è la mediana da **3 serate** in su. Una partita sotto i **3 minuti** è stata scritta a cose fatte e non entra nella durata tipica.
- Il **voto** è quello del profilo, da 5 giudizi. La linea è la media di tutti i giudizi fino a quella gara, con un punto ogni **3 giudizi nuovi**: di nessuno si può ricavare il voto.

#### Come va una sala

La pagina di chi gestisce una sala, e dell'amministratore. Regole tutte del 2026-12-30 (ADR-129):

- La vedono solo il **gestore di quella sala** e l'amministratore. Mostra **solo numeri**: mai il nome di chi gioca. Il nome di chi ha organizzato una gara si vede, perché è già pubblico.
- Contano le stesse partite dei numeri della scheda: quelle di gara e le sfide **confermate**. Le competizioni di prova no.
- Giorni e ore sono quelli **italiani**, per chiunque legga. Una partita finita **prima delle 6** è della sera prima.
- **Persone diverse**: il mese in corso si confronta con gli **stessi giorni** del mese prima, non col mese intero.
- È **abituale** chi viene in media **almeno un giorno al mese**, contando i mesi dalla prima partita del periodo, e comunque almeno **2 giorni**. Chi è venuto un giorno solo è «una volta sola», gli altri «ogni tanto».
- **Quando si gioca** ha quattro fasce, secondo l'ora in cui la partita finisce: prima delle **17**, dalle 17 alle **20**, dalle 20 alle **22**, dopo le 22.
- **I tavoli** contano le sole partite di gara, perché le sfide non dicono su quale tavolo si gioca.
- Sotto le **5 partite** si mostrano i conti e non una percentuale.

#### Avvisi sul telefono

- **Ogni notifica dell'app arriva anche sul telefono** di chi ha attivato gli avvisi. Fanno eccezione le notifiche nate da una competizione di prova, che restano nell'app.
- Gli avvisi li attiva la persona, su ciascun dispositivo. Il permesso si chiede solo dopo un suo tocco, mai all'apertura di una pagina.
- All'inizio arriva tutto. Ognuno può spegnere i **gruppi** di avvisi che non vuole: la scelta vale per tutti i suoi dispositivi, e nell'app la notifica arriva comunque.
- **Durante la gara** ogni giocatore riceve un avviso quando la sua partita ha un **tavolo**, con l'avversario e il numero, e uno nuovo se il tavolo cambia. Chi all'inizio del turno un tavolo non ce l'ha sa subito contro chi gioca; chi ha la X sa che non ha un avversario. Con la formula casuale, che crea tutti i turni all'avvio, un turno comincia quando si chiude quello prima. Se il direttore annulla il turno, i suoi avvisi spariscono. _Nota del 2026-12-29: regola nuova, chiesta dall'utente._
- Fra gli avvisi delle sfide si può togliere **una sala, un giorno della settimana, un gioco, un giocatore**. Sala, giorno e gioco valgono per le **proposte aperte**: un invito diretto arriva sempre, a meno di aver tolto **chi lo manda**. Il giorno è quello della sfida nel fuso di chi riceve. Chi propone non sa di essere stato tolto.
- Sulla proposta aperta toccando un avviso si chiede **«Vuoi continuare a ricevere avvisi come questo?»**. Si chiede una volta per dispositivo.
- Chi esce dall'account smette di ricevere gli avvisi su quel dispositivo.
- Nessuna email.

_Nota del 2026-12-29: regole decise dall'utente (ADR-114). «Le email non le legge nessuno. Solo push. Va bene avvisare tutti, almeno in una prima fase»._

#### Proposta di match

##### Proposta con invito per match individuale

Dal profilo utente, invia una proposta di match. Definisce il luogo, data/ora, uno o più giocatori, cercati per nome fra tutti i registrati (quelli con cui ha già giocato si offrono per primi), una data/ora di scadenza della proposta. _Nota del 2026-12-29: fino a questa data si potevano invitare solo gli "amici", che allora nell'app non esistevano (ci sono dalla #304, e non limitano chi si può invitare), e chi si era già incontrato: con un giocatore nuovo non si poteva fissare niente. Regola approvata dal committente. Chi non è registrato non riceve proposte (ADR-085)._ Se l'anticipo scelto per la scadenza è già passato, si può rispondere fino all'ora della sfida. _Nota del 2026-12-29: prima la proposta nasceva già scaduta e nessuno poteva accettarla. Scelta presa nell'implementazione: la specifica non lo diceva._
I giocatori che hanno ricevuto la proposta di match ricevono una notifica via app. La proposta viene mostrata nella dashboard e nel profilo.
Se un giocatore rifiuta la proposta prima della scadenza, viene inviata una notifica all'utente che ha inviato la proposta. Quando l'hanno rifiutata **tutti gli invitati**, la proposta si chiude subito. _Nota del 2026-12-29: prima restava «in attesa» fino alla scadenza, anche se non poteva più accettarla nessuno. Regola approvata dal committente._
A un invito si può rispondere anche con un'**altra data**: l'invito si chiude per chi risponde e ne parte uno nel verso opposto, con lo stesso gioco e la data nuova. Le due cose riescono insieme o nessuna, e chi aveva proposto riceve **un solo avviso**. Se gli invitati erano più d'uno, gli altri possono ancora accettare la proposta di partenza. A una proposta aperta a tutti si risponde solo accettandola. _Regola nuova del 2026-12-29, approvata dal committente._
Se un giocatore accetta la proposta prima della scadenza, viene inviata una notifica all'utente che ha inviato la proposta, tutte le notifiche inviate agli altri giocatori che non hanno risposto vengono cancellate. I due giocatori, quello che ha inviato la proposta e quello che ha accettato vedono il match nella loro dashboard.
Allo scadere della poposta, tutte le notifiche inviate ai giocatori che ancora non hanno risposto vengono cancellate e al proponente viene notificato che la proposta è scaduta e nessuno ha accettato.

##### Sfida fissata e non giocata

Passato il giorno di una sfida che nessuno ha cominciato, la pagina Sfide chiede ai due giocatori «L'avete giocata?»: sì, e la si segna; no, e viene annullata. Senza risposta, dopo **7 giorni** dall'ora fissata la sfida esce dalle cose da fare e si legge «Non giocata». Non conta in nessuna statistica né per l'ELO, e chi l'ha giocata davvero la può ancora segnare. _Regola nuova del 2026-12-29, approvata dal committente: prima restava «da giocare» per sempre._

##### Proposta aperta di match individuale

Dal profilo utente, invia una proposta di match aperta a tutti. Definisce il luogo, data/ora e una scadenza. 
Tutti i giocatori che hanno già giocato almeno una volta in quel luogo e quelli che hanno impostato nel loro profilo la disponibilità a giocare in quel luogo, ricevono la notifica e vedono la proposta nella dashboard. 
Se un giocatore accetta entro la scadenza, il proponente viene notificato e il match compare nella dashboard di entrambi. La proposta e le notifiche spariscono dalle dashboard di tutti gli altri.
Allo scadere della proposta, tutte le notifiche inviate ai giocatori che ancora non hanno risposto vengono cancellate e al proponente viene notificato che la proposta è scaduta e nessuno ha accettato.

### Utente director

#### Creazione di un nuovo campionato

Per creare un nuovo campionato l'utente definisce il nome, la strategia di abbinamento (che corrisponde al tipo di campionato) e se sono previsti playoff oppure no. 
Il campionato ha una descrizione opzionale. 

##### Creazione di una nuova gara all'interno di un campionato

Creare una nuova gara significa definire:
- il numero di gara, 
- il nome (opzionale), 
- la data e l'ora in cui inizierà la gara, 
- il luogo presso cui si svolgerà
- il numero minimo e massimo di iscritti (opzionali)
- la quota di partecipazione
- il numeo di turni
- la strategia di abbinamento (per default quella del campionato)
- una descrizione opzionale
- la disciplina di default per i turni
- la distanza di default per i turni

Quando un utente crea una nuova gara in un campionato, tutti i valori vengono precompilati. Ad esempio il numero di gara è incrementale, la data viene precompilata con quella di oggi per la prima gara o con quella di una settimana più avanti rispetto all'ultima gara aggiunta al campionato, gli altri valori vengono precompilati con i valori delle gare precedenti o con valori di default per la prima gara. 

> **Nota (2026-09-29, ADR-075).** «Precompilati» vale per **tutti** i valori del campionato: chi apre, chi spacca e l'handicap, che fino a questa data la gara lasciava vuoti e rileggeva dal campionato a ogni accesso, ora si copiano come gli altri. Il campionato **propone**, la gara **decide**. Quando il direttore cambia un valore del campionato, le gare già create non cambiano da sole: l'app propone a quali, fra quelle non ancora avviate, applicarlo, gara per gara, con già spuntate quelle che avevano il valore di prima. Il campionato non si blocca più alla prima gara con le iscrizioni aperte. Fanno eccezione il sistema di classifica (sotto) e locandina e link, che seguono il campionato in diretta.

#### Competizione di prova

Un direttore può creare una gara singola o un campionato **di prova** (ADR-058, specifica completa in `docs/usecases/competizione-di-prova.md`): la stessa competizione con un flag, per imparare le schermate di gestione senza toccare dati reali.

- Una prova è visibile **solo** a chi la dirige (direttore, co-direttori, admin). Non compare in nessun elenco pubblico, non ha link pubblico né vetrina.
- Un direttore può avere al massimo **3 prove aperte** contemporaneamente (gare singole e campionati sommati).
- A una prova si iscrivono **solo giocatori fittizi**, creati dalla prova stessa con nomi generici e rating iniziali fissi e diversi fra loro. Nessun utente reale, nemmeno il direttore.
- In una prova avviata il direttore **simula i risultati**: una partita, il turno o tutta la gara. Ogni rack passa dal segnapunti vero, con l'id del fittizio che lo segna, e il punteggio rispetta la distanza effettiva del turno (ADR-027). Le partite si chiudono **in entrambi i modi**, deciso dalla parità dell'id: le **pari** con la doppia conferma dei giocatori, le **dispari** restano a distanza raggiunta in attesa che il direttore le validi. «Simula tutta la gara» chiude tutto, validando le dispari come farebbe lui. Il segnapunti vero resta usabile.
- In un **campionato di prova** le gare ereditano il flag e i giocatori fittizi sono **del campionato**: la seconda gara riusa quelli della prima e ne crea di nuovi solo se non bastano, così la classifica generale si forma. Le date delle gare vengono proposte **nei prossimi giorni e in ordine** (domani la prima, il giorno dopo l'ultima le altre, ADR-016). Al playoff il direttore accetta o rifiuta l'invito **per ciascun fittizio**, con gli stessi servizi del giocatore, e può accettare tutti i rimanenti insieme; un rifiuto fa scattare il primo degli esclusi.
- Le partite di una prova **non muovono alcun rating**, e non contano nelle settimane attive, nei percorsi e in «Per la community». Le statistiche del direttore (gare organizzate) ignorano le prove.
- Le notifiche originate da una prova arrivano al direttore solo in app, con il prefisso «Prova ·».
- Una prova si può eliminare in qualunque stato; l'eliminazione è **fisica** e include partite, iscrizioni, qualificazioni e giocatori fittizi.
- Una prova non eliminata sparisce da sola **14 giorni** dopo la creazione; il direttore riceve un avviso in app **3 giorni** prima.

#### Preset

Un direttore può salvare le impostazioni di una gara o di un campionato come **preset** e ripartire da lì la volta dopo (ADR-082, piano UC8).

- «**Salva come preset**» dai moduli della gara (gara singola, nuova gara di un campionato, modifica) o dalle impostazioni di una gara che esiste già. Il preset contiene **solo la configurazione**: restano fuori nome, data, ora, sala, tavoli, note, peso nel campionato e iscritti. Il nome è unico fra i preset dello stesso direttore; con un nome già usato si può sostituire il preset che c'è.
- «**Parti da un preset**» **precompila** il modulo: ogni campo resta modificabile, i campi che il direttore ha già cambiato non si sovrascrivono senza chiedere, e al salvataggio valgono le validazioni di sempre. Un valore che il modulo non offre più resta al default, e la pagina lo dice. Dentro un campionato i valori del preset diventano valori espliciti della gara; il listino del preset vale solo per la gara singola, perché nel campionato il listino è del campionato.
- La gara creata **non resta legata** al preset: cambiarlo o cancellarlo dopo non la tocca.
- **Preset di campionato**: tiene tipo, sistema di classifica (e quello delle serate), numero di gare previste, esercizi e tutti i valori proposti alle gare — turni, numero dispari, evita reincontri, apertura, handicap, limite di tempo, gironi e fase finale, punti, le tre catene degli spareggi, punti per posizione, quota e listino. Restano fuori nome e sala. Comprende anche **i playoff** (emendamento del 2026-10-12, vedi sotto). Si salva al passo 2 del wizard (insieme al passo 1, che l'app ricorda), dalla modifica del campionato e dalle impostazioni di un campionato che esiste già, anche concluso. «Parti da un preset» al passo 1 scrive tipo e sistemi, e il passo 2 si apre già con i valori proposti alle gare del preset scelto. Il campionato creato non resta legato al preset.
- **I playoff nel preset di campionato** (emendamento del 2026-10-12, decisione dell'utente: fino ad allora restavano fuori). Il preset porta le configurazioni dei playoff del campionato — zero, una o più — con criteri di qualificazione (posizioni, posti, minimo di gare), modalità di classifica finale e peso, formula e regole della finale (disciplina, distanza, turni, abbinamento, dispari, sistema di classifica, quota). Non porta ciò che dice *quale* finale e a che punto è: date, scadenza degli inviti, sala, stato, gara creata, qualificati e inviti. Si salvano dal passo 2 del wizard (i playoff del passo 1), dalla modifica e dalle impostazioni del campionato (le configurazioni attive che il campionato ha). Al passo 1 il preset accende Elite e Academy con i loro posti: la prima configurazione va su Elite, la seconda su Academy, e il campionato nasce con criteri e regole della finale del preset; i posti restano quelli del modulo, e le posizioni seguono come sempre (Academy subito dopo Elite). Il passo 1 ne crea al massimo due: se il preset ne ha di più, la pagina lo dice e le altre si aggiungono dalla pagina del campionato. Se una configurazione del preset non passa i controlli della finale (per esempio una finale sommata che conta un'altra cosa del campionato), il campionato non nasce. Nella **modifica** di un campionato il preset non tocca i playoff, che si cambiano dalla pagina del campionato con i loro blocchi (a inviti partiti chi si qualifica non si cambia più): la pagina dice che il preset li comprende e, se lì gli inviti sono già partiti, lo dice. Un preset salvato prima dell'emendamento dei playoff non sa niente: applicato, **non li tocca** (gli interruttori restano come sono), mentre un preset salvato dopo da un campionato senza playoff li spegne. «I miei preset» dice se un preset di campionato ha i playoff, e quali, o che non ne ha; di un preset salvato prima non dice niente; la copia condivisa li porta con sé.
- Ogni preset ha **un solo proprietario**, l'unico che lo vede, lo usa, lo rinomina, lo duplica, lo cancella e lo condivide. Per chiunque altro non esiste (404); un giocatore non ha preset (403). La pagina «**I miei preset**» li elenca tutti, di gara e di campionato.
- **Condividere crea una copia** per ogni destinatario, e solo verso direttori di gara (o admin), mai verso sé stessi. La copia è del destinatario a tutti gli effetti, ricorda da chi arriva e quando («ricevuto da Paolo, 06/10») e da lì le due copie sono indipendenti: cambiare o cancellare l'una non tocca l'altra. Non esiste «togliere la condivisione»: per aggiornare qualcuno si condivide di nuovo. Se il destinatario ha già un preset con quel nome, la copia prende il suffisso «(da Paolo)», e un numero se anche quello è preso. Il destinatario riceve una notifica nella propria lingua. Se l'autore viene cancellato, la copia resta e perde solo la provenienza.

## Internazionalizzazione

La piattaforma supporta più lingue:
- **Italiano** (lingua predefinita)
- **Inglese** (completo)

La lingua viene rilevata automaticamente dalle impostazioni del browser dell'utente.

## Scelte architetturali

### Privacy

Ogni giocatore sceglie **a chi** mostrare ogni dato del suo profilo, su una scala ordinata:

| Livello | Chi vede |
|---|---|
| **Solo io** | la persona stessa e l'amministratore |
| **Amici** | chi è amico della persona (vedi sotto) |
| **Giocatori** | chi ha un account ed è entrato |
| **Tutti** | chiunque, anche senza account |

- I dati con un livello sono sette: email, telefono, statistiche, partite recenti, classifiche, Elo, statistiche esercizi.
- Chi non sceglie niente tiene tutto a «solo io», tranne l'**Elo**, che nasce a «giocatori»: è il numero con cui due avversari si misurano prima di cominciare.
- **Email e telefono** non arrivano a «tutti».
- La curva dell'Elo nel profilo racconta anche i risultati: si vede solo a chi vede sia l'Elo sia le statistiche.
- Nome utente, iscrizioni e risultati ufficiali delle gare restano visibili a tutti.
- La pagina del profilo si apre anche **senza account**, e mostra solo i dati a «tutti». I motori di ricerca non la elencano.

_Regola nuova del 2026-12-29, decisa dall'utente (#303, ADR-121). Fino a questa data ogni dato era visibile o nascosto; chi l'aveva acceso è passato a «giocatori», chi l'aveva spento a «solo io»._

### Amici

- L'amicizia si **chiede e si accetta**, e vale nei due versi. La richiesta non porta un messaggio.
- **Accettare** avvisa chi ha chiesto. **Rifiutare** e **togliere** non avvisano nessuno.
- Dopo un no può richiedere **solo chi ha rifiutato**. Dopo che uno dei due ha tolto l'altro, possono richiedere tutti e due.
- Da **3 partite** giocate insieme, fra gare e sfide, l'app suggerisce l'amicizia; non la crea mai da sola.
- Non si chiede a chi non ha ancora un account né all'amministratore.
- Per ora serve solo alla privacy: non apre le schede di allenamento.

Le informazioni dell'anagrafica dell'utente sono salvate cifrate.
La chiave di cifratura è nella configurazione lato server.