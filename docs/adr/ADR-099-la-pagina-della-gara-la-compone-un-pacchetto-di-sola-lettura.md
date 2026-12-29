# [099] La pagina della gara la compone un pacchetto di sola lettura

**Data**: 2026-12-25
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

`gara_detail` è la pagina che tutti aprono: direttore, giocatore, ospite. La
sua route era cresciuta fino a un migliaio di righe con le funzioni di
contorno. Teneva insieme tre cose: la richiesta, alcune regole di dominio e la
composizione di circa sessanta variabili per due template diversi.

Le regole sono uscite con le due modifiche precedenti: la classifica di turno
(ADR-097), il turno chiuso e lo stato dello spareggio. Restava la composizione,
con due difetti:

- un dizionario solo per i due template. Sedici variabili non le leggeva la
  pagina del direttore, venti non le leggeva quella di chi guarda, e niente lo
  diceva. Alcune costavano query;
- «Impostazioni gara» e i passi della preparazione importavano una funzione
  dalla route della pagina, e calcolavano anche ciò che non mostrano.

## Decisione

1. **Un pacchetto, `models/pagina_gara/`**, compone quello che la pagina
   mostra. Legge soltanto, e lo usano solo le route.
2. **Due pagine, due composizioni**: `pagina_del_direttore` e
   `pagina_di_chi_guarda`. Quello che hanno in comune sta in `Base`.
3. **Una pagina è fatta di sezioni**, dataclass immutabili (`Sezione`). I campi
   sono i nomi che i template leggono. `contesto()` apre le sezioni sullo
   stesso piano e rifiuta lo stesso nome in due sezioni.
4. **Chi legge è un oggetto**, `Lettore`: l'utente, se dirige la gara, la sua
   iscrizione. Si chiede una volta, all'inizio.
5. **Alla route restano la richiesta e gli indirizzi**: i parametri, il
   passaggio dalla pagina del giudizio, i link pubblici e i passi.
6. **Un campo che nessun template legge è un errore**: lo controlla
   `tests/new/integration/test_pagina_gara.py`.

## Alternative Considerate

### Alternativa 1: passare ai template l'oggetto pagina

- **Pro**: `pagina.turno.conteggi` dice da dove viene il dato, e i nomi non
  possono scontrarsi.
- **Contro**: gli stessi componenti sono inclusi da altre pagine con i nomi di
  oggi. Andrebbero riscritti decine di template per un guadagno che
  `contesto()` dà quasi per intero.

### Alternativa 2: lasciare la composizione nelle route, divisa in più file

- **Pro**: nessun pacchetto nuovo.
- **Contro**: le funzioni dipenderebbero ancora da `current_user` e dalla
  richiesta, e per provarle servirebbe scaricare la pagina.

### Alternativa 3: mettere le sezioni in `models/competition/`

- **Pro**: sono dati della gara.
- **Contro**: la pagina legge anche giudizi, privacy, prove, tabelloni e
  dashboard. `competition` dipenderebbe da tutti loro, mentre così la
  dipendenza va in un verso solo: nessun dominio importa `pagina_gara`.

## Conseguenze

### Positive

- La route sta in una schermata, e ogni sezione si legge e si prova da sola.
- Ogni pagina calcola solo ciò che mostra.
- Un campo nuovo ha un posto e un tipo; uno abbandonato fa fallire un test.

### Negative

- Per aggiungere una variabile al template serve un campo in una sezione, non
  più una riga nel dizionario.

### Limiti

- La **classifica degli esercizi fra i turni** si calcola a ogni apertura della
  pagina del direttore. Le righe scritte dai tentativi non seguono un ritiro né
  un esercizio tolto, quindi la pagina non le può leggere e basta. *Dal
  2026-12-29 la calcola senza salvarla* (`GaraChallengeService.classifica_di_adesso`):
  prima la scriveva, e ogni ricarica metteva in fila i punteggi degli altri
  tavoli.
- Il token del link pubblico si genera, se manca, aprendo la pagina. È la rete
  per i database in cui la migration non è girata
  (`GaraService.ensure_public_token`) e sta nella route.

## Riferimenti

- ADR-059 (la pagina del direttore per fasi), ADR-096 (il lettore delle
  partite), ADR-097 (la classifica di turno)
- `tests/new/unit/test_confini_dei_moduli.py`: i modelli non importano le route
