# [101] Un risultato si corregge in ogni turno, e il resto si ricalcola

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Fuori dalla formula casuale, un risultato si correggeva solo nel turno
corrente. In una prova con l'Amalfi, annullato il turno 3, il committente non
ha potuto correggere una partita del turno 1: il turno 2 era giocato, e si
annulla solo dopo averne azzerato le partite una per una. Per rimediare a un
punteggio bisognava buttare un turno intero.

La regola che ne esce è sua: «deve sempre essere possibile correggere perché
altrimenti si rischia di avere dati sbagliati. L'importante è che le
correzioni siano tutte tracciate e visibili».

Il blocco nasceva da una domanda sola usata per due azioni diverse.
`can_modify_match` rispondeva sia a chi azzera sia a chi corregge.

## Decisione

1. **Due domande.** Azzerare riapre la partita: resta del turno corrente
   (`can_modify_match`). Correggere va da un risultato chiuso a un altro
   chiuso, con la traccia in `MatchCorrection`: lo decide
   `perimetro_correzione` (`models/competition/correzione_turni.py`).
2. **A gara in corso si corregge ogni turno.** Gli abbinamenti già fatti
   restano, le classifiche si ricalcolano dal turno corretto in poi (ADR-097).
   Chi corregge un turno superato lo legge prima di confermare.
3. **Resta fermo ciò che il turno dopo ha già preso.** Nel tabellone chi ha
   vinto è già passato: si corregge il punteggio, non il vincitore. Partita la
   fase finale, i gironi non si correggono: i qualificati ci stanno giocando.
4. **I giocatori non riaprono** una partita confermata da tutti se il turno
   dopo è partito (`Match.score_can_change`). Prima potevano, e il turno
   restava senza classifica.
5. **Una partita chiusa si cambia solo con la correzione.** L'indirizzo del
   risultato secco e quello che toglie un triangolo la riscrivevano senza
   traccia, anche in un turno superato.

Lo spareggio in corso ferma i risultati come prima (ADR-026). A gara conclusa
si passa dall'anteprima (ADR-104).

## Alternative Considerate

### Alternativa 1: togliere il blocco a tutto, azzeramento compreso

- **Pro**: una regola sola.
- **Contro**: una partita aperta sotto turni già giocati lascia il turno senza
  classifica, e il turno dopo non parte. La correzione ottiene lo stesso
  risultato senza passare da lì.

### Alternativa 2: rifare gli abbinamenti dei turni dopo

- **Pro**: gli abbinamenti seguirebbero sempre la classifica giusta.
- **Contro**: cancella partite giocate da persone in sala. Chi lo vuole può
  annullare un turno non ancora giocato, correggere e riavviarlo.

### Alternativa 3: nel tabellone, sostituire il giocatore nella partita dopo

- **Pro**: si correggerebbe anche il vincitore.
- **Contro**: vale solo se quella partita non è cominciata, e in quel caso
  annullare l'avvio del turno basta già.

## Conseguenze

### Positive

- Un punteggio sbagliato non costa più un turno.
- «Si può correggere?» ha una risposta sola, con il motivo e i limiti.

### Negative

- Gli abbinamenti dei turni dopo possono non corrispondere alla classifica
  corretta. L'avviso lo dice.
- L'ELO corretto in un turno superato era approssimato, perché dipende
  dall'ordine delle partite. **Risolto lo stesso giorno** (ADR-104): si
  riavvolge fino a quella partita e si rigioca il resto.

### Rischi

- «Azzera» e l'annullamento di un turno non lasciavano traccia: la lasciano
  dall'ADR-103.

## Riferimenti

- ADR-026 (azzerare conserva la coppia), ADR-075 (tracciare invece di
  impedire), ADR-097 (classifiche di turno)
- SPECIFICHE.md, «Correggere un risultato»
- Test: `tests/new/integration/test_correzione_turni_superati.py`
