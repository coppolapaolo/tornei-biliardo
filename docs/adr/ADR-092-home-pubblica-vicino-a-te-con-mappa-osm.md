# [092] La home pubblica è «vicino a te», con una mappa ferma di OpenStreetMap

**Data**: 2026-12-20
**Stato**: Proposed
**Decisori**: Paolo Coppola (progetto «accoglienza»), Claude
**Correlati**: ADR-088 (la zona), ADR-034 (prossimità, posizione mai salvata),
ADR-036 (segnale-domanda), ADR-028 (allowlist), ADR-085 (giocatori non
registrati); tavole HomeB0–B3, HomeBDesktop e Posizione1 in
`docs/redesign-7c/accoglienza/`

## Contesto

Chi apre `/` senza essere entrato vedeva una dashboard dell'ospite: le gare
aperte, in diretta e concluse di **tutta** l'app, in ordine di stato. Andava
bene finché i giocatori erano una sala sola; non dice niente a chi arriva da
un'altra città, che deve capire in pochi secondi se **vicino a lui** si gioca.

L'ADR-088 ha dato la risposta a «qual è la zona di chi guarda»: una città più
un raggio, nel cookie per l'anonimo. Restava da decidere cosa mostrare della
zona, come disegnare la mappa e cosa fare quando nella zona non c'è niente.

## Decisione

### 1. `/` per l'anonimo è la pagina della zona; per chi è entrato non cambia

`main.index` manda chi è entrato in `/dashboard`, come prima. Per l'anonimo:

* **senza zona** (tavola Posizione1) chiede «Dove giochi?» — posizione del
  telefono o città scritta — e sotto elenca le città dove si gioca già e le
  gare in corso adesso. Toccare una città è un modulo POST verso `/zona`, che
  funziona anche senza JavaScript;
* **con la zona** disegna uno dei **quattro casi** delle tavole, decisi da
  `VicinoATeService.vista` (`models/location/vicino.py`):

  | Caso | Quando | Blocco scuro |
  |---|---|---|
  | vuota | nessuna sala nel raggio | «Porta una gara a …», richieste N/6 |
  | senza gare | sale o giocatori, nessuna gara | «Manca una gara a …», richieste N/6 |
  | in programma | almeno una gara in iscrizione o in preparazione | la prossima gara |
  | in corso | una gara in corso da ieri in poi | la diretta, con la partita di punta |

La vecchia dashboard dell'ospite (`templates/index.html`,
`no_campionato.html`) è tolta; `DashboardService.for_guest` resta, perché la
usano i suoi test di servizio, ma nessuna route la chiama più.

### 2. Una gara è nella zona se lo è la sua sala

La gara non ha coordinate proprie: sta dove sta la sala della gara o, se manca,
la sede predefinita del campionato. La sala ha le sue coordinate o, se non le
ha, il centro della città scritta sulla sala. Una gara senza sala non compare
in nessuna zona. Le gare di prova (ADR-058), concluse, annullate o cancellate
non compaiono mai; una gara in iscrizione con la data passata nemmeno; una
gara in corso solo se la data è da ieri in poi, perché una gara dimenticata
aperta non diventi «in corso adesso» per sempre.

### 3. Privacy: sale, non persone

Nei segnaposto, nei dati della mappa e negli elenchi ci sono **sale**: nome,
coordinate della sala, se ci gioca qualcuno e quanti. Il numero dei giocatori
di una sala, e quello della zona, si scrive solo da **tre** in su: sotto, la
sala dice «si gioca» senza numero e il riquadro «Giocatori» mostra un
trattino. I giocatori non ancora registrati (ADR-085) e quelli cancellati non
contano. Le coordinate di chi guarda non arrivano mai al server: la posizione
del telefono trova la città (ADR-088) e la mappa si centra sulla città.

### 4. La mappa: Leaflet servito da noi, tessere di OpenStreetMap, ferma

* **Leaflet 1.9.4** sta in `static/vendor/leaflet/` con la sua licenza
  (BSD-2-Clause), versione fissata: nessun CDN, nessuno script di terzi.
* Le **tessere** vengono da `tile.openstreetmap.org` (`utils/mappa.py`), con
  la citazione «© OpenStreetMap contributors» sempre visibile e il link alla
  pagina del copyright. La CSP apre `img-src` a quella sola origine; `script-src`
  e `connect-src` non cambiano.
* Per rispettare la [politica d'uso delle tessere](https://operations.osmfoundation.org/policies/tiles/)
  la mappa è **ferma**: niente trascinamento, zoom, rotella o tastiera, quindi
  si chiedono solo le tessere della vista — 4 sul telefono, 12–16 sul
  computer — e nessuna in anticipo. Il browser manda come `Referer` la sola
  origine, come chiede la politica.
* **Senza JavaScript, senza Leaflet o senza tessere** la pagina funziona: il
  server disegna uno **schema SVG** con il cerchio del raggio e i segnaposto
  nelle posizioni vere in scala; Leaflet lo sostituisce solo se parte, e se le
  tessere non arrivano restano cerchio e segnaposto sul fondo della mappa.
* Le tessere sono rese in grigio: le tavole disegnano una mappa neutra dove
  parlano i segnaposto, e la mappa a colori pieni di OpenStreetMap li
  sovrastava.

### 5. Quando nella zona manca qualcosa

* **«Vorrei una gara qui»** è una richiesta vera, il segnale-domanda
  dell'ADR-036 per la **città** della zona (`DemandSignal.citta_id`, con le
  coordinate della città e mai di chi chiede). Chi è collegato la registra con
  un POST col token (`zona.vorrei_una_gara`); chi non lo è viene mandato ad
  accedere, e la richiesta parte al login dall'intenzione tenuta in sessione
  per un'ora — come il riscatto dell'ADR-086, mai da un GET. Una persona conta
  **una volta sola per città**, e lo dice lo schema: indice unico
  `(user_id, citta_id)` (migration `20261220_demand_signal_citta`), così lo
  vede anche l'unione di due account. Ripetere il gesto non fa salire il conto
  né partire avvisi; una richiesta scaduta o consumata si riaccende.
* Il conto N/6 è quello delle richieste attive nel raggio della zona. Alla
  soglia parte l'avviso ai direttori di gara la cui zona contiene la città,
  con il cooldown di sette giorni dell'ADR-036, nella lingua di chi riceve
  (ADR-062); se nessun direttore la copre, l'avviso va agli amministratori.
  La zona di un direttore ora parte dalla sua città dell'elenco (ADR-088) e
  solo in mancanza dal centroide delle sale: prima un direttore di una città
  senza sale geolocalizzate non copriva nessuna zona.
* **«Conosci una sala?»** porta alla segnalazione, perché creare una sala è
  dell'amministratore. **«Vuoi organizzare tu?»** porta a creare una gara e
  compare solo quando un giocatore può davvero crearla:
  `feature_flags.aperto_ai_giocatori` legge la matrice (ADR-028) e il
  decoratore della vista, e oggi risponde di no. Comparirà da solo quando la
  creazione si aprirà ai giocatori.
* **«Più lontano»**: la sala e la gara più vicine fuori dal raggio, entro
  200 km.

### 6. Raggio e città si cambiano dalla pagina

La città è una pastiglia che apre il foglio «Dove giochi?» (ADR-088); i raggi
30/50/100 sono pastiglie che mandano un modulo POST a `/zona`. Il foglio ha
ora anche le pastiglie dei raggi, e le righe delle città dicono quante gare ci
sono in programma.

## Conseguenze

### Positive

* Chi arriva vede la sua zona in una pagina, con le query contate: due per le
  sale, una per i giocatori per sala, una per le gare attive, una per gli
  iscritti, una per i segnali — nessuna per riga.
* Nessun servizio esterno oltre alle tessere, nessuna coordinata di persona.

### Negative

* La mappa non si sposta: per vedere oltre il raggio si cambia raggio.
* Le tessere di `tile.openstreetmap.org` non hanno garanzie di servizio; se un
  giorno il traffico crescesse oltre l'uso «leggero» della politica, servirà
  un fornitore di tessere o tessere nostre. Lo schema SVG resta la rete di
  sicurezza.
* Una gara senza sala, o in una sala senza coordinate né città riconoscibile,
  non compare in nessuna zona.

## Alternative considerate

* **Solo lo schema SVG, senza tessere**: zero dipendenze, ma una mappa senza
  strade non fa riconoscere dove sono le sale. Resta come ripiego.
* **Leaflet da CDN**: uno script di terzi in più nella CSP e una dipendenza a
  runtime per un file di 150 KB.
* **Mappa trascinabile**: più tessere a ogni gesto, contro la politica d'uso,
  per un'informazione che l'elenco delle sale dà già.
