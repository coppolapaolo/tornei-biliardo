# [103] La traccia di un risultato vale anche senza la sua partita

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

«L'importante è che le correzioni siano tutte tracciate e visibili» (ADR-101).
Fino a questa data lasciava traccia solo la correzione, e solo sulla pagina
della partita. Azzerare una partita, annullare l'avvio di un turno o annullare
lo spareggio cancellava dei risultati senza dirlo a nessuno.

La traccia inoltre apparteneva alla partita: `match_correction.match_id` era
obbligatorio. Annullare l'avvio di un turno in cui una partita era stata
corretta e poi azzerata falliva, perché la partita non si poteva cancellare.

## Decisione

1. **`match_correction` tiene ogni risultato cambiato**, con il suo tipo:
   correzione o azzeramento. Porta gara, turno e giocatori, e `match_id`
   diventa vuoto se la partita sparisce. La scrive un posto solo,
   `lascia_traccia` (`models/match/traccia_risultato.py`).
2. **Gli atti sulla gara intera stanno in `settings_change`** (ADR-075), che
   ha già autore, ruolo e motivo: `annulla_avvio`, previsto da allora e mai
   scritto, e `annulla_spareggio`, con i punteggi cancellati.
3. **Il registro legge, non copia.** `registro_della_gara`
   (`models/storia/registro.py`) unisce le due fonti per data. La pagina è
   `/gara/<id>/registro`, pubblica come il Regolamento.
4. **Azzerare vuole un autore**: `autore_id` è obbligatorio. Il trio passa
   dalla stessa strada, e così rispetta anche il blocco dei turni passati, che
   il suo indirizzo non guardava.

Una partita che non aveva ancora un punteggio non lascia traccia quando si
azzera: non si è perso niente.

## Alternative Considerate

### Alternativa 1: una tabella nuova per tutto il registro

- **Pro**: una sola lettura.
- **Contro**: ogni correzione si scriverebbe due volte, e due copie prima o poi
  divergono.

### Alternativa 2: non cancellare le partite di un turno annullato

- **Pro**: la traccia resterebbe dov'è.
- **Contro**: ogni lettura delle partite dovrebbe escluderle, e una
  dimenticanza le farebbe tornare in classifica.

## Conseguenze

### Positive

- Chiunque vede chi ha cambiato un risultato, quando e che cosa.
- Annullare un turno con una partita corretta non fallisce più.

### Negative

- SQLite non toglie un `NOT NULL`: la migration ricostruisce la tabella.
- Gli azzeramenti fatti prima di questa data non sono ricostruibili.
- Uno spareggio finito 0 non compare fra i punteggi cancellati: su
  `spot_shot_wins` lo zero è uguale a «non ha tirato».

### Rischi

- Il triangolo tolto da un giocatore prima che il direttore chiuda non è nel
  registro: è gioco in corso, e lo storico dei triangoli ce l'ha già.

## Riferimenti

- ADR-044 (registro dei comandi), ADR-075 (storia delle modifiche), ADR-101
- SPECIFICHE.md, «Correggere un risultato»
- Test: `tests/new/integration/test_registro_dei_risultati.py`,
  `tests/new/unit/test_migration_registro_dei_risultati.py`
