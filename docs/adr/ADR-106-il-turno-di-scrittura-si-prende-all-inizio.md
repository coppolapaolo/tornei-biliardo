# [106] Il turno di scrittura si prende all'inizio, e poi si rilegge

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Se due persone salvavano nello stesso istante, una delle due poteva ricevere
subito `database is locked`. In produzione è successo undici volte fra fine
ottobre e il 18 dicembre 2026: il direttore che salva un punteggio, un
giocatore che segna un triangolo, la conferma di una sfida, una registrazione.
Dove c'è ancora il dettaglio, fra la scrittura e il rifiuto passano pochi
millisecondi: nessuno ha aspettato.

`@transactional` apriva la transazione con un `SAVEPOINT`, che per SQLite è un
inizio differito: il blocco di lettura alla prima lettura, quello di scrittura
alla prima scrittura. Quasi tutti i servizi leggono e poi scrivono, e a una
transazione che tiene già un blocco di lettura SQLite non applica
`busy_timeout` (ADR-045): chi sta scrivendo potrebbe aspettare proprio lei, e
l'attesa sarebbe uno stallo.

C'era un secondo difetto, più nascosto. La route legge la partita prima che il
servizio apra la transazione, e SQLAlchemy riusa quell'oggetto: se nel
frattempo un altro telefono ha segnato, il servizio somma al punteggio
vecchio.

Tre processi, 100 triangoli ciascuno col servizio vero, senza pause, su disco
locale:

| Variante | Partite diverse | Stessa partita | Punteggio aggiunto |
|---|---|---|---|
| Prima | 121 su 300 | 116 su 300 | 114 per 116 triangoli |
| Turno preso subito | 300 su 300 | 300 su 300 | **100 per 300 triangoli** |
| Turno preso subito e rilettura | 300 su 300 | 300 su 300 | 300 per 300 triangoli |

La seconda riga è il motivo della seconda metà della decisione: il rimedio più
noto, da solo, trasforma un errore visibile in un dato sbagliato e muto.

## Decisione

1. Il `@transactional` più esterno, se non è `read_only`, apre con `BEGIN
   IMMEDIATE`. Il blocco si chiede quando non se ne tiene nessuno, quindi
   `busy_timeout` vale e chi arriva secondo aspetta. Lo stesso fa
   `savepoint()` fuori da un decoratore.
2. Avuto il turno, gli oggetti già caricati nella sessione si segnano come
   scaduti, e il servizio li rilegge. Quelli con modifiche in sospeso no:
   rileggerli le butterebbe via.
3. Se l'attesa scade, il gestore solleva `DatabaseBusyError`: è un
   `DomainError`, quindi ogni route sa già mostrarlo, e diventa un 503 con
   «Riprova fra un momento». Nel log va a livello ERROR.
4. Dentro `@transactional` non si aspetta la rete, e le pagine che di solito
   non scrivono leggono prima di aprirlo.

## Alternative Considerate

- **Ritentare quando il database rifiuta.** Rieseguire il servizio ripete gli
  effetti già partiti, come le email, e riparte da oggetti annullati. Andrebbe
  valutato per ognuno dei 432 metodi decorati.
- **`BEGIN IMMEDIATE` per ogni richiesta** (la ricetta di SQLAlchemy sul
  motore). Più semplice, ma ogni pagina letta entrerebbe in fila con chi
  scrive: la stessa ragione per cui ADR-061 l'aveva scartata.
- **WAL.** Escluso da ADR-045, e non toglie il rifiuto immediato.
- **Un numero di versione su ogni riga.** Scopre le scritture su dati vecchi,
  ma risponde con un errore invece di aspettare, e chiede una migration per
  tabella.
- **PostgreSQL o MySQL.** La strada se il traffico cresce. La rilettura
  servirebbe anche lì.

## Conseguenze

### Positive

- Due salvataggi insieme riescono entrambi, e il secondo somma al primo.

### Negative

- Le scritture vanno in fila per tutta la durata della transazione, non più
  solo dalla prima scrittura. Le letture non aspettano più di prima.
- Qualche lettura in più per ogni scrittura.

### Rischi

- **Una transazione lunga ferma tutti i salvataggi.** Le più lunghe note sono
  la correzione a gara conclusa e la sua anteprima (ADR-104): 1,2 secondi con
  600 partite successive. Oltre i 5 secondi chi aspetta riceve il 503.
- **Non misurato sul disco di rete** di PythonAnywhere, dove i blocchi sono più
  lenti.
- **Un valore copiato prima di chiamare il servizio** resta vecchio: si
  rileggono gli oggetti, non le variabili.

## Note Implementative

- `models/transaction/manager.py`: `_prendi_il_turno_di_scrittura`,
  `_dimentica_le_letture_precedenti`, `_e_database_occupato`.
- `models/exceptions.py`: `DatabaseBusyError`.
- Presidi: `tests/new/unit/test_scritture_contemporanee.py`, con connessioni
  vere su un database su file, e
  `tests/new/unit/test_transazioni_senza_attese_inutili.py`.

## Emendamento del 2026-12-29: `@read_only` non salva

`@read_only` non prendeva il turno, ma restava un `@transactional`: apriva un
savepoint e alla fine faceva il commit. Il commit fa dimenticare alla sessione
gli oggetti già caricati, e la pagina li rileggeva uno per uno: 37 query su 136
nella dashboard di un giocatore.

Ora non apre e non chiude niente. Due conseguenze volute:

- un `@transactional` chiamato da dentro una lettura è il più esterno, quindi
  prende il turno e salva da sé;
- una funzione `@read_only` che scrivesse perderebbe le modifiche in silenzio,
  quindi solleva `RuntimeError`. Le 34 in uso sono state controllate: leggono
  soltanto.

## Emendamento del 2026-12-29: una pagina legge in una transazione sola

Misurato in produzione con `scripts/misura_disco.py`: una SELECT costa 1,9 ms
fuori da una transazione e 0,002 dentro. Sono i blocchi del file, presi e
lasciati a ogni query. Una pagina da cento query ci perdeva 190 ms.

Ora una richiesta GET apre una transazione di lettura al primo dei
`before_request`, e di nuovo dopo l'ultimo se uno di loro ha scritto, e la lascia a pagina pronta (`models/transaction/
lettura_unica.py`). La decisione di questo ADR non cambia: chi scrive non deve
tenere un blocco di lettura. Perciò la lettura si chiude

- quando `@transactional` o `savepoint()` prendono il turno, prima di
  `BEGIN IMMEDIATE`; gli oggetti già caricati si rileggono come sempre;
- prima di ogni altro comando che non sia una lettura, per i pochi salvataggi
  fatti senza il gestore.

Chiusa, non si riapre: il resto della richiesta è come prima. I POST non la
aprono mai.

**Il prezzo.** Chi salva aspetta che finiscano le pagine in lettura in quel
momento. Prova con tre processi, quattro persone che segnano e quattro che
aprono pagine, col costo per query della produzione: pagina tipica da 339 a 102
ms, salvataggio tipico invariato a 50, nessun triangolo perso. Col server saturo
i salvataggi restano come prima, le pagine più lente passano da 0,8 a 1,2 s.

**Alternative scartate.** Escludere le pagine di gara: il blocco è di tutto il
database, quindi non proteggerebbe i salvataggi. Tenerla aperta anche nei POST:
è il caso che SQLite rifiuta. Ridurre soltanto le query: resta utile, ma va
fatto pagina per pagina.

**Per spegnerla** senza un deploy: `LETTURA_UNICA=false` nel file WSGI, poi
Reload. Presidio: `tests/new/unit/test_lettura_unica.py`.
