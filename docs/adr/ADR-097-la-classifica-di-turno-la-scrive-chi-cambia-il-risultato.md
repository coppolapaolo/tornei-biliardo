# [097] La classifica di turno la scrive chi cambia il risultato

**Data**: 2026-12-25
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Le righe di `round_classification` servono a tre lettori: l'abbinamento del
turno successivo, la pagina della gara e lo schermo in sala. A scriverle era
però quasi sempre un lettore: `gara_detail`, la pagina della gara, le
ricalcolava a ogni apertura. Alcune strade che chiudono una partita lo facevano
anche loro, altre no.

Verificato con un test prima di cambiare:

- se l'ultima partita di un turno Amalfi la chiudono le firme dei due
  giocatori, nessuno scrive la classifica. Lo schermo in sala resta senza, e il
  turno dopo risponde «Classificazione del round 1 non trovata» finché qualcuno
  non apre la pagina della gara;
- se il direttore riscrive un risultato a turno chiuso, le righe restano quelle
  di prima fino alla visita successiva.

Nell'uso normale non si vedeva, perché il direttore ricarica la pagina di
continuo. Era comunque una richiesta di lettura che scriveva, e un test la
teneva ferma apposta.

## Decisione

1. **Una regola: le righe di un turno esistono se e solo se il turno è chiuso**,
   e dicono quello che dicono le partite (SPECIFICHE.md, «Turno»: il turno
   prende la classifica precedente e i risultati, e restituisce quella
   aggiornata). Nella formula casuale c'è in più la complessiva, sul turno più
   alto, che si aggiorna a ogni partita.
2. **La scrive chi cambia un risultato**: chiusura, doppia firma, riscrittura,
   correzione, riapertura, azzeramento, ritiro, prova al posto della X,
   annullamento dello spareggio. Tutti chiamano `aggiorna_classifiche`
   (`models/classification/classifica_di_turno.py`), che riporta le righe allo
   stato delle partite dal turno toccato in poi. Riaprire un turno ne cancella
   le righe.
3. **Chi mostra legge**: `classifica_corrente` dà la classifica dell'ultimo
   turno chiuso. Il turno 0, che è l'ordine di partenza, non è un risultato e
   non si mostra.
4. **Chiamata diretta, nella stessa transazione.** Non un evento.
5. **Una gara conclusa non si tocca**: le sue posizioni portano l'esito dello
   spareggio, e le operazioni che la correggono ricalcolano per conto loro.

## Alternative Considerate

### Alternativa 1: un ascoltatore dell'EventBus

- **Pro**: chi chiude la partita non conosce la classifica.
- **Contro**: il bus cattura gli errori di chi ascolta. Un calcolo fallito
  lascerebbe il risultato salvato e la classifica vecchia, in silenzio, e su
  quella si farebbe l'abbinamento del turno dopo. Qui l'errore deve annullare
  anche il risultato.

### Alternativa 2: calcolare alla lettura e non salvare

- **Pro**: nessuna riga può invecchiare.
- **Contro**: la classifica di un turno usa la posizione al turno precedente e
  lo spareggio ci scrive l'esito. Servirebbe ripensare la tabella, i suoi
  lettori e lo storico: molto più di quanto il difetto richieda.

### Alternativa 3: un listener SQLAlchemy sul salvataggio di `Match`

- **Pro**: nessuna strada può dimenticarsene.
- **Contro**: scatta a ogni flush, anche a metà di un'operazione che tocca più
  partite, e nasconde una scrittura dove nessuno la cerca.

## Conseguenze

### Positive

- Il turno successivo parte e lo schermo in sala si aggiorna senza che nessuno
  apra la pagina della gara.
- La pagina non ricalcola più a ogni apertura.
- «Turno chiuso» e «classifica del turno» non possono più dire cose diverse.

### Negative

- Una strada nuova che cambia un risultato deve chiamare
  `aggiorna_classifiche`. Chi passa da `MatchStateService` ce l'ha già.

### Rischi

- I turni chiusi di gare che nessuno ha più aperto possono essere senza righe.
  Li elenca, e su richiesta li scrive,
  `scripts/scrivi_classifiche_di_turno_mancanti.py`. Non è una migration perché
  la classifica dipende dal sistema della gara, dalla catena degli spareggi e
  dal tabellone: la calcola un servizio, non una query. Per una gara in corso
  al momento del rilascio, l'avvio del turno successivo rimette in pari le
  righe da sé.

## Riferimenti

- ADR-061 (transazioni annidate), ADR-073 (classifica generale), ADR-078
  (catena degli spareggi)
- Test: `tests/new/integration/test_classifica_segue_i_risultati.py`, uno per
  strada
