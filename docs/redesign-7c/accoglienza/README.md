# Accoglienza: la home «vicino a te» e chiunque organizza

Progetto deciso con Paolo fra il 13/11 e il 20/12/2026. Questo file è la
consegna per chi implementa: dice **cosa** è stato deciso e **perché**. Il
come si trova nel codice, che va letto prima di scrivere.

## Lo scopo

L'app oggi serve una sola associazione. Deve poter crescere da sola in zone
dove non la conosce nessuno: chi arriva deve capire in pochi secondi che cosa
c'è vicino a lui, e se non c'è niente deve poter cominciare senza aspettare
un amministratore. Si parte da sale e direttori di gara; solo pool; oggi è
gratuita (non scrivere mai «gratis per sempre»).

## Le tavole

`tavole/*.dc.html` sono i sorgenti, `anteprime/*.png` le foto a 390 px
(1280 la tavola per computer). Nomi di sale, persone e numeri sono inventati.
La mappa disegnata è uno schizzo: quella vera è OpenStreetMap.
Le tavole nascono da `sorgenti/gen.py`, che vuole la cartella in cui scriverle;
`Main` è fatta a mano, e `Gara1` è stata risalvata dall'editor del canvas.

| Tavola | Cosa mostra |
|---|---|
| `Main` | Impostazione: chi arriva, percorso, chi conferma cosa |
| `Posizione1` | Primo arrivo: «Usa la mia posizione» o scrivi la città |
| `Posizione2` | Ricerca della città mentre si scrive |
| `Posizione3` | Posizione non disponibile: avviso e ricerca |
| `HomeB0` | Caso 1: niente entro il raggio |
| `HomeB1` | Caso 2: sale e giocatori, nessuna gara |
| `HomeB2` | Caso 3: una gara in programma |
| `HomeB3` | Caso 4: una gara in corso |
| `HomeBDesktop` | Caso 3 al computer |
| `Gara1` | Nuova gara, modulo semplice |
| `Gara2` | La gara di chi organizza per la prima volta, vista da un giocatore |
| `Gara3` | Dopo la gara: il giudizio |

`HomeA` e `HomeC` sono alternative scartate: la A è diventata il caso 4.

Le tavole sono scritte con valori in pixel e colori letterali perché sono
bozzetti. Nell'app valgono le regole di sempre: token di `tokens-7c.css`,
`calc(N * var(--c7-tpx))` per il testo, classi `c7-*`, skill `ui-7c`.

## Le regole decise

### Zona e posizione

1. La zona è una **città più un raggio** (30, 50 o 100 km; 30 di partenza).
2. La posizione del telefono si usa **al momento** per trovare la città più
   vicina e non si salva: si salva la città. È la regola dell'ADR-034.
3. Chi non è registrato tiene la zona scelta fra una visita e l'altra; chi è
   registrato la ritrova nel profilo (`User.home_city`).
4. Se la posizione è negata o non disponibile, la ricerca per città fa lo
   stesso lavoro. Mai un vicolo cieco.
5. L'elenco delle città è **offline**, come previsto da GAMIFICATION_V3
   §10-bis. Per ora solo l'Italia.

### La home pubblica

1. Chi arriva senza zona vede `Posizione1`: la scelta, e sotto le città dove
   si gioca già e una gara in corso. Mai una pagina vuota.
2. Con la zona, la pagina ha **un solo blocco scuro**, scelto così:
   una gara in corso nel raggio (caso 4) → altrimenti la prossima gara in
   programma (caso 3) → altrimenti la richiesta «Vorrei una gara qui» col
   conto verso sei (casi 1 e 2, è il `DemandSignal` dell'ADR-036).
3. Nel caso 1 sotto il blocco ci sono le cose che si fanno da soli (segnare
   una partita, allenarsi) e ciò che c'è più lontano.
4. I numeri di giocatori accanto a sale e città contano chi ha dichiarato di
   giocare lì.
5. La mappa è OpenStreetMap, con la citazione obbligatoria. È un servizio
   esterno: va aggiunto alla CSP, e la pagina deve funzionare anche se le
   tessere non arrivano.

### Chiunque organizza una gara

1. **Niente approvazione.** Qualunque giocatore registrato può creare una
   gara singola. Sostituisce «partecipato a ≥2 gare, poi approvazione» di
   GAMIFICATION_V3 §8, che va emendata. Il campionato resta com'è.
2. Chi non ha ancora portato a termine una gara è alla **prima gara**:
   la sua gara porta l'etichetta «PRIMA GARA», ne può avere aperta **una
   sola alla volta**, e si gioca solo da **3 iscritti** in su.
3. Le gare di prova (ADR-058) non contano in nessuno di questi conti, e chi
   crea solo una prova resta giocatore: direttore si diventa con una gara vera.

### Modulo semplice e completo

1. In cima al modulo della gara singola c'è il selettore
   **Semplice / Completa**. La scelta si ricorda **per utente**.
2. Chi ha già creato almeno una gara parte da «Completa», gli altri da
   «Semplice». Il modulo completo è quello di oggi e non cambia.
3. Il modulo semplice chiede cinque cose: quando, dove, disciplina, formato,
   distanza. I formati sono due: **Girone all'italiana** (tutti contro tutti,
   da 3 a 8 giocatori) ed **Eliminazione diretta** (da 4 a 32).
4. Tutto il resto prende i valori di partenza, e l'invio passa dallo stesso
   controllo del modulo completo: il modulo semplice precompila, non è una
   seconda strada (stesso principio dei preset, ADR-082).
5. «Provala prima» porta alla gara di prova che esiste già.

### Il giudizio dopo la gara

1. A gara conclusa ogni giocatore che l'ha giocata dà **un voto da 1 a 5**,
   disegnato a cinque bilie (non stelle), più etichette facoltative:
   Puntuale, Ben organizzata, Tavoli a posto, Bel clima.
2. Al posto del voto può dire **«La gara non si è giocata»**. Lo dice chi
   risulta averla giocata: è il caso dei risultati scritti per una gara mai
   disputata. La gara mai avviata non ha bisogno di segnalazioni: passate 24
   ore dalla sua data conta da sola come non disputata.
3. Il voto di chi organizza è la media dei voti delle sue gare e si vede
   solo da **5 giudizi** in su. Prima si legge che mancano.
4. Chi organizza non vota la propria gara. Un giocatore, un giudizio per gara.
5. All'amministratore arrivano solo le contese: almeno due giocatori dicono
   che la gara non c'è stata.

## Cosa resta fuori

Chi conferma i dati di una sala e chi ne diventa gestore; la gamification;
la pagina dei numeri per l'admin; notifiche push, traduzioni nuove, cambio
di nome, hosting.

## Le cinque PR

1. Zona e posizione (ADR-088).
2. Home pubblica «vicino a te», telefono e computer, con la mappa. Dopo la 1.
3. Chiunque organizza (ADR-089).
4. Modulo Semplice / Completa (ADR-090).
5. Giudizio dopo la gara (ADR-091).
