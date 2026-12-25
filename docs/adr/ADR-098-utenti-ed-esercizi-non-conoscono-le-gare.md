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
   né le sfide individuali. Lo controlla `test_confini_dei_moduli.py`, che
   legge anche gli import locali. Le dipendenze ancora da togliere sono
   elencate lì per file, e l'elenco può solo accorciarsi.
2. **I processi che attraversano tutto stanno sopra.** L'unione di due account
   e il riscatto di un non registrato spostano iscrizioni, partite, classifiche
   ed ELO: vanno in `models/identita/`, che nessun dominio importa.
3. **Le righe restano dove si leggono.** `ClaimRequest` resta in `models/user`:
   parla di utenti e la legge anche la revisione delle sfide. Resta lì anche
   l'attivazione dall'email, che usa token e password e non sposta partite. Gli
   avvisi del riscatto, che servono a entrambi, sono in
   `models/user/avvisi_riscatto.py`.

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

## Conseguenze

### Positive

- `user` si legge senza conoscere gare e classifiche.
- Una dipendenza nuova nella direzione sbagliata fa fallire la CI.

### Negative

- Chi cerca l'unione degli account in `models/user` non la trova più:
  `UserService.merge_users` non c'è, e si chiama
  `UserMergeService.merge_users`.

## Riferimenti

- [ADR-004](ADR-004-challenge-gara-decoupling.md): la direzione per gli esercizi
- [ADR-086](ADR-086-riscatto-dei-giocatori-non-registrati.md): il riscatto
- File: `models/identita/`, `models/user/avvisi_riscatto.py`,
  `tests/new/unit/test_confini_dei_moduli.py`
