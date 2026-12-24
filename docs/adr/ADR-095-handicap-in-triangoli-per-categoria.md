# [095] L'handicap in triangoli: chi è di categoria inferiore parte in vantaggio

**Data**: 2026-12-24
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

`has_handicap` dice solo che una gara si gioca con handicap: il vantaggio lo
concordano i giocatori, l'app non tocca i punteggi e sa soltanto che l'ELO si
muove fra pari categoria (ADR-049). Serve una gara Amalfi in cui il vantaggio
lo dà l'app: si giocano sempre `r` triangoli, chi è di categoria inferiore
parte da +n, con n la differenza di categoria, e la classifica è per vittorie e
poi per differenza triangoli.

Mancavano due cose: un **ordine** fra le categorie, che sono nomi liberi e che
ADR-049 aveva rinviato, e un modo di distinguere questo handicap da quello
concordato, che resta in uso.

## Decisione

1. **La gara ha un tipo di handicap**, `Gara.handicap_type`: `al_tavolo` (il
   default, e il valore di tutte le gare esistenti) o `triangoli`. Conta solo
   se `has_handicap` è acceso.
2. **La categoria ha un livello**, `Categoria.livello`: un intero, 1 è la più
   forte, facoltativo. Il vantaggio è la differenza dei livelli.
3. **Il vantaggio si fissa sulla partita quando nasce** (ADR-075), nelle
   colonne `player1_handicap` e `player2_handicap`, che esistevano e nessuno
   usava. Categoria e livello cambiati dopo valgono dal turno successivo.
4. **Il punteggio comprende il vantaggio**: `player*_score` comincia da n e la
   partita si chiude quando la somma fa `r + n`. Classifiche, vincitore e
   pareggio leggono il punteggio come sempre e non cambiano. Il numero a cui
   fermarsi è `Match.score_limit`, i triangoli vinti davvero sono
   `Match.racks_won`.
5. **Il vantaggio conta nella differenza triangoli.**
6. **Senza categoria o senza livello il turno non parte.** Non si suppone zero:
   una partita con il vantaggio sbagliato si scopre a gara finita.
7. **Fuori, per ora**: «al N», set, trio, tabelloni, e la proposta del tipo dal
   campionato alle gare. I primi quattro li rifiuta la validazione.

## Alternative Considerate

### Il punteggio senza vantaggio, sommato quando serve

- **Pro**: `player*_score` resta «triangoli vinti».
- **Contro**: ogni lettore del punteggio (classifiche, vincitore, tabellone in
  sala, notifiche, storico) dovrebbe ricordarsi di sommarlo, e chi dimentica
  non dà errore: mostra un vincitore sbagliato. Così invece sbaglia, se
  dimentica, solo chi conta i triangoli vinti nelle statistiche.

### Il +n fuori dalla differenza triangoli

- **Pro**: la differenza misura solo il gioco.
- **Contro**: chi vince 4-3 partendo da +2 avrebbe -1, e starebbe dietro a chi
  ha avuto la X, che vale zero. Vittoria e differenza direbbero cose opposte.

### Il giocatore più forte parte da -n

È l'esempio della specifica. Equivale nella differenza, ma porta punteggi
negativi nel segnapunti e nei controlli.

### L'ordine delle categorie dal nome o dalla quota

L'alfabeto non segue la forza (E viene prima di N) e la quota è facoltativa.

## Conseguenze

### Positive

- Classifiche, spareggi e abbinamenti Amalfi non cambiano di una riga.
- Le gare con handicap esistenti restano identiche.

### Negative

- `player*_score` non vuol più dire «triangoli vinti» in queste partite: chi
  scrive una statistica deve usare `racks_won`.

### Rischi

- Che un controllo nuovo confronti la somma dei punteggi con la distanza invece
  che con `score_limit`. Lo coprono i test su tutti i modi di segnare.

## Note Implementative

Una partita data persa prima di cominciare finisce `r`-0, senza vantaggio: non
si è giocata. A partita cominciata l'avversario prende i triangoli rimasti.
Azzerare una partita la riporta al punteggio di partenza, non a zero.

L'ELO non cambia: fra categorie diverse resta fermo (ADR-049), e fra pari
categoria il vantaggio è zero.

## Riferimenti

- `docs/reference/SPECIFICHE.md`, sezione «Match»; issue #192
- ADR-027, ADR-049, ADR-075, ADR-094
- `models/match/handicap_triangoli.py`,
  `migrations/20261224_handicap_a_triangoli.py`
- `tests/new/integration/test_handicap_a_triangoli.py`,
  `tests/new/unit/test_specifiche_conformita.py`
