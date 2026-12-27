# [104] A gara conclusa si corregge guardando prima che cosa cambia

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

«Deve sempre essere possibile correggere perché altrimenti si rischia di avere
dati sbagliati» (ADR-101). La gara conclusa restava fuori: per un punteggio
scritto male serviva uno script da console, a web app spenta.

A gara in corso una correzione sposta solo la classifica. A gara conclusa la
chiusura ha già tirato le somme: posizioni finali, classifica del campionato,
ELO, esperienza di vittoria e di podio, traguardi, inviti ai playoff. Chi
corregge un triangolo può cambiare chi ha vinto senza accorgersene.

## Decisione

Le prime quattro scelte sono del committente.

1. **Può cambiare anche chi ha vinto.** L'anteprima lo dice per primo e il
   motivo diventa obbligatorio. Vittoria e podio passano a chi li merita ora,
   con la loro esperienza, e chi entra, esce o cambia posto sul podio riceve
   una notifica che dice chi ha corretto e perché.
2. **Gli inviti ai playoff già mandati restano.** L'app propone di aggiornarli
   (`models/playoff/proposta_inviti.py`) e il direttore decide. Partita la
   finale, i partecipanti sono fissati.
3. **I punteggi dello spareggio restano e contano solo fra chi è ancora a
   pari.** Se a quel posto arriva chi non ha tirato, non decidono più niente:
   si tolgono, con la traccia, e il pari resta finché il direttore non
   registra lo spareggio nuovo. Lo stesso comando corregge punteggi scritti
   male: la voce del registro porta quelli di prima e quelli di dopo.
4. **Correggono il direttore della gara e l'amministratore, senza scadenza.**
5. **L'anteprima è la correzione vera, annullata.** `anteprima`
   (`models/match/correzione_gara_conclusa.py`) la esegue nella transazione e
   la fa tornare indietro. Non può dire una cosa diversa da quella che
   succederà.
6. **I premi si spostano, non si rifanno.** Si confronta chi li merita prima e
   dopo, e si muove solo la differenza: un registro già disallineato per altre
   ragioni non viene toccato.
   _Nota del 2026-12-27 (ADR-108): XP e traguardi non ci sono più, quindi da
   spostare resta solo chi sta sul podio, e la sua notifica._
7. **L'ELO si riavvolge e si rigioca** dalla partita corretta in poi, nello
   stesso ordine (`models/rating/rigioco.py`). Il risultato è quello del
   ricalcolo da zero. Vale anche a gara in corso, dove l'ADR-101 accettava
   un'approssimazione.

Resta fermo quello che lo era a gara in corso: nel tabellone chi ha vinto un
turno prima dell'ultimo, e i gironi di una gara con la fase finale.

## Alternative Considerate

### Alternativa 1: riaprire la gara, correggere e richiuderla

- **Pro**: nessun codice dedicato.
- **Contro**: la chiusura rifarebbe tutto, notifiche e premi compresi, e fra
  la riapertura e la chiusura il campionato perderebbe una gara.

### Alternativa 2: calcolare l'anteprima con funzioni proprie

- **Pro**: nessuna scrittura da annullare.
- **Contro**: due calcoli della stessa cosa, che prima o poi divergono proprio
  dove il direttore si fida dell'anteprima.

### Alternativa 3: ricalcolare tutto l'ELO a ogni correzione

- **Pro**: è già scritto.
- **Contro**: costa quanto l'intera storia, più dei due secondi concessi a
  un'operazione.

## Conseguenze

### Positive

- Un dato sbagliato si corregge dall'app, da chi ha diretto la gara, e la
  traccia è pubblica.
- `scripts/correggi_risultato_gara_conclusa.py` chiama lo stesso servizio.

### Negative

- Gli abbinamenti dei turni e delle gare dopo possono non corrispondere alla
  classifica corretta. L'anteprima lo dice.
- L'esperienza della **partita** resta a chi l'ha ricevuta alla prima chiusura,
  come per ogni correzione.

### Rischi

- Correzione e anteprima tengono la scrittura su SQLite per tutto il calcolo:
  1,2 secondi con 600 partite giocate dopo quella corretta, di solito molto
  meno. Un'altra transazione che ha già letto e poi vuole scrivere in quel
  momento riceve subito «database is locked», senza aspettare il
  `busy_timeout`. Vale per ogni scrittura dell'app, qui la finestra è più
  lunga. Il rimedio è generale (`BEGIN IMMEDIATE` per chi scrive) e va deciso
  a parte. *Nota dello stesso giorno: deciso con ADR-106, ora chi arriva
  secondo aspetta.*

## Riferimenti

- ADR-040 (pari merito), ADR-048 (fatti e derivati), ADR-073 (classifica
  generale), ADR-075 (tracciare invece di impedire), ADR-101, ADR-103
- SPECIFICHE.md, «Correggere un risultato»
- Test: `tests/new/integration/test_correzione_gara_conclusa.py`
