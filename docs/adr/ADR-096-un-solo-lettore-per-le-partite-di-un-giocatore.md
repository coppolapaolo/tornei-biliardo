# [096] Le partite di un giocatore le legge un posto solo

**Data**: 2026-12-24
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Le partite di gara stanno su `match`, il terzo di una partita a tre solo su
`trio_match`, le sfide individuali su `individual_match`. Chi vuole «le partite
di questo giocatore» deve conoscere tutte e tre le tabelle, e sapere che la X
non è una partita, che nelle partite a set `player*_score` conta i set, che il
pareggio esiste e che una partita può aver perso la sua gara.

Ogni lettore lo sapeva a modo suo. Lo stesso giocatore di prova, con 8 partite
giocate, ne aveva 8 nello storico, 7 nella home, 6 nella scheda dell'admin, 5
nei due export e 4 negli sblocchi. Nessuno di questi errori si vede da solo: la
pagina funziona e mostra un numero plausibile.

ADR-083 ha già un posto solo per **quanto** una partita è certificata
(`models/certificazione.py`). Mancava quello per **quali** partite.

## Decisione

1. **Un pacchetto, `models/partite/`, con tre responsabilità separate.**
   - `voce.py` **traduce**: `voce_da_match` e `voce_da_sfida` danno la stessa
     forma, `MatchEntry`, a una riga vista da un giocatore.
   - `lettura.py` **sceglie**: `partite_di(user_id, filtri, vista)` dà le
     partite giocate. La certificazione resta decisa da ADR-083.
   - `conteggio.py` **conta** su un elenco, senza toccare il database.
2. **Il risultato mostrato e i triangoli sono due dati.** `my_score` e
   `opponent_score` sono ciò che si scrive accanto al nome, e a set sono set.
   `racks_won` e `racks_lost` sono sempre triangoli.
3. **Tradurre non è scegliere.** L'archivio dei dati personali deve contenere
   ogni riga, anche non conclusa: usa `righe_di_gara` e `righe_di_sfida` con le
   stesse traduzioni, senza la selezione.
4. **Il confine.** Di qui passa chi chiede le partite di **una persona**. I
   conti su molti giocatori insieme restano query aggregate, con le condizioni
   di `certificazione.py`, che accettano la **colonna** del giocatore al posto
   del suo id: così l'elenco utenti dà gli stessi numeri della scheda. ELO,
   TPA, runout e le operazioni sulla gara non cambiano.
5. **Si comincia** da storico, profilo, conteggio nella pagina della gara, CSV
   e archivio dei dati personali. Dal 2026-12-25 anche badge, missioni
   ricalcolate e sblocchi, con la regola scritta in SPECIFICHE.md («Quali
   partite contano per badge, missioni e sblocchi»), e la scheda e l'elenco
   utenti dell'admin, la home e le statistiche delle sfide.
6. **Quando serve solo il numero, conta il database.** `esiti_di` dà vinte,
   perse e pari con le stesse condizioni di `partite_di`, senza caricare le
   partite: gli sblocchi si valutano per molti giocatori nella stessa pagina.
   Quando servono solo le ultime, `ultime_partite_di` le taglia nel database.

## Alternative Considerate

### Alternativa 1: unire `match` e `individual_match`

- **Pro**: una tabella, una query.
- **Contro**: hanno cicli di vita diversi (turni, tabelloni e tavoli; proposte,
  firme e contestazioni), e servirebbe una migrazione rischiosa sui dati di
  produzione per un problema che è solo di lettura.

### Alternativa 2: estendere `PlayerHistoryService`

- **Pro**: la fusione delle due tabelle era già lì.
- **Contro**: è il servizio di una pagina, con esercizi, esami, gare e grafici.
  Badge ed export dipenderebbero dalla pagina dello storico.

### Alternativa 3: una vista SQL con `UNION`

- **Pro**: paginazione e filtri nel database.
- **Contro**: il livello di certificazione dipende dalla persona, dalle firme e
  dalle contestazioni. Andrebbe riscritto in una migrazione, cioè in una
  seconda copia della regola.

## Conseguenze

### Positive

- Storico, CSV e archivio partono dalle stesse righe.
- I triangoli tornano giusti per le partite a set e a tre: lo storico
  sommava i set, e nelle partite a tre contava zero triangoli persi.
- Un modo nuovo di segnare il punteggio si insegna in un punto solo. Il
  vantaggio di partenza (ADR-095), per esempio, sta nel punteggio ma non è un
  triangolo giocato: si toglie in `_triangoli`, in `voce.py`.

### Negative

- La lettura carica le partite in memoria: 22 ms per 300 partite e 96 ms per
  1.500, misurati in locale su SQLite, con un numero fisso di query per le
  partite a due.
- Il CSV cambia: la X esce, le sfide entrano, e in fondo c'è la colonna
  `certificazione`.

### Rischi

- I KPI di comunità (`models/kpi/`) hanno ancora la loro regola: restano fuori
  finché non si rifanno insieme alla gamification.
- Gli sblocchi si valutano al momento: con la regola unica chi superava una
  soglia grazie alla X può perdere una funzione. Accettato il 2026-12-25 senza
  misurarlo sui dati di produzione: nessun dato si perde e l'accesso torna
  appena si raggiunge di nuovo la soglia. I badge già presi restano.

## Riferimenti

- ADR-083 (livelli di certificazione), ADR-093 (garanzia della gara),
  ADR-095 (handicap in triangoli)
- File: `models/partite/`, `routes/player/exports.py`
- Test: `tests/new/integration/test_partite_di_un_giocatore.py`
