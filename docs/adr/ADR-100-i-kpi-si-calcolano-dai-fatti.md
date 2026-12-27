# [100] I KPI si calcolano dai fatti, non da contatori

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

I KPI devono dire come mantenere e sviluppare l'app, e se le community vivono
senza l'amministratore. Quelli di prima non ci riescono, per il modo in cui
sono fatti:

- le funzioni si contano con una chiamata nella route, e solo 5 su 17 l'avevano:
  le altre segnavano zero, che si legge come «non la usa nessuno»;
- «utente attivo» voleva dire una partita di gara chiusa dal direttore, con la
  data dell'ultima modifica della riga. Fuori le partite confermate dai due
  giocatori, le sfide, gli allenamenti, gli esami;
- gli «utenti unici» erano le richieste;
- la tabella delle fotografie giornaliere non la scriveva nessuno.

## Decisione

1. **Un registro delle attività**, `models/kpi/attivita.py`. Ogni funzione è una
   voce: la query che dice chi l'ha usata e in che giorno. Una funzione nuova si
   aggiunge con una voce; nessuna pagina deve ricordarsi di contare.
2. **Niente fotografie.** I fatti hanno già la loro data, quindi la storia si
   ricalcola. Se cambia una definizione cambia anche il passato, e i numeri
   restano confrontabili.
3. **Le presenze** (`presenze.py`) sono la lettura «di tutti» delle due tabelle
   delle partite, con le condizioni di `models/certificazione.py`. Le partite di
   una persona restano di `models/partite/` (ADR-096).
4. **Le misure sono funzioni pure** (`misure.py`, `zone.py`): ricevono i fatti e
   non leggono il database.
5. **Definizioni.** *Persona*: un account vero, non eliminato, non
   amministratore; i non registrati si contano a parte. *Attivo*: almeno un
   fatto del registro nel periodo; entrare e basta non conta. *Giorno e
   settimana*: ora italiana, da lunedì, e la settimana in corso non si mostra.
   *Zona*: la sala con più partite e quelle entro 30 km. *Zona viva*: almeno 6
   persone in almeno 3 delle ultime 4 settimane, con partite di gara o sfide
   confermate.
6. **Una quota porta sempre i suoi due numeri**: con pochi utenti «58%» inganna
   e «7 su 12» no.

7. **Una sola eccezione: gli interventi dell'amministratore**
   (`interventi.py`). Nessun fatto del dominio li racconta, quindi si registrano
   in `intervento_admin`: che cosa, quando e quale amministratore, mai a chi.
   Contano le azioni riservate all'amministratore, riuscite, elencate in
   `INTERVENTI`; un test fallisce se ne nasce una senza ambito. Restano fuori la
   configurazione della gamification, che regola l'app, e ciò che
   l'amministratore fa in pagine aperte anche ad altri.

## Alternative Considerate

### Alternativa 1: correggere i contatori

- **Pro**: meno codice da cambiare.
- **Contro**: il difetto è il metodo. Un contatore dimenticato non dà errore, dà
  uno zero credibile.

### Alternativa 2: una fotografia ogni notte

- **Pro**: la pagina legge poche righe.
- **Contro**: congela le definizioni sbagliate e perde i giorni in cui il lavoro
  notturno non gira. Si può aggiungere dopo, se la pagina diventa lenta.

### Alternativa 3: un servizio di statistiche esterno

- **Pro**: pagine e percorsi senza scrivere codice.
- **Contro**: vede le visite e non le partite, e porta fuori i dati degli utenti.

## Conseguenze

### Positive

- I numeri valgono anche per i mesi passati, dal primo giorno.
- Le definizioni stanno in un posto solo e si provano senza database.

### Negative

- Il costo cresce con lo storico. La pagina legge circa sei mesi.
- Chi elimina l'account sparisce anche dai mesi passati.
- Ciò che non lascia un fatto non si misura: pagine viste, moduli abbandonati.

### Rischi

- Le soglie delle zone sono scelte a tavolino, da rivedere sui dati veri.
- Se poche partite hanno la sala, il numero guida è basso per mancanza di dati:
  per questo si contano anche le partite senza sala.

## Emendamento del 2026-12-27: via le tabelle vecchie

`kpi_feature_usage`, `kpi_daily_snapshot` e `kpi_milestone` escono dal database
con `20261228_togli_tabelle_kpi.py`. I contatori non si ricostruiscono, quindi
la migration copia prima le tabelle non vuote in `kpi_rimossi.db`, accanto al
database: nessuna pagina lo legge, e si può cancellare quando si vuole.

## Riferimenti

- ADR-083 (livelli di certificazione), ADR-085 (non registrati), ADR-096 (le
  partite di una persona)
- `tests/new/unit/test_kpi_misure.py`, `tests/new/integration/test_kpi_attivita.py`
