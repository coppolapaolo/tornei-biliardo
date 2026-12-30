# ADR-130 Unire due sale, e cancellare quelle mai usate

**Data**: 2026-12-30
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

Completa l'[ADR-102](ADR-102-sale-senza-amministratore.md), che lasciava i
doppioni all'amministratore senza dargli uno strumento.

## Contesto

Fino al 2026-12-27 il modulo della gara cercava la sala per nome identico, e se
non la trovava ne creava un'altra. In produzione una sala ha tre schede, e
decine di partite stanno su quella sbagliata. L'amministratore poteva solo
spegnere il doppione: le sue partite restavano fuori dai conti della sala vera.

## Decisione

1. **Unire** (`models/location/unione.py`) porta sulla sala che resta tutto ciò
   che punta al doppione, e poi lo cancella. Lo fa l'amministratore, dopo aver
   letto quante gare, sfide, campionati ed esami si spostano.
2. **Le colonne da spostare le dicono le chiavi esterne**
   (`models/shared/riferimenti.py`, che serve anche all'unione degli account).
   Una tabella nuova è compresa da sola; un test chiede di darle un nome per
   chi legge.
3. **Anche i riferimenti senza chiave**: il nome copiato in `location`, che per
   le gare vecchie è l'unico legame, e gli id scritti nella storia delle
   modifiche. Se due sale hanno lo stesso identico nome, una riga che ha solo
   il nome non si tocca: non si sa quale delle due intendeva.
4. **La scheda che resta non cambia.** Il gestore del doppione passa solo se
   l'altra non ne ha uno; altrimenti riceve un avviso.
5. **L'unione resta scritta** nella storia della sala che resta: chi, quando, e
   come si chiamava il doppione. La storia della scheda del doppione va con lei.
6. **Cancellare** si può solo se niente si appoggia alla sala, gare cancellate
   e di prova comprese. Dove si è giocato si disattiva.

## Alternative considerate

- **Tenere il doppione, con un rimando alla sala vera.** L'unione si potrebbe
  annullare, ma ogni query sulle sale dovrebbe seguire il rimando, per sempre.
  Scartata: il riepilogo prima di confermare costa meno.
- **Riempire i vuoti della scheda con i dati del doppione.** Scartata: chi
  unisce non vedrebbe da dove arriva un telefono. Si corregge a mano, prima.
- **Cancellare anche le sale usate, lasciando il nome alle partite.** Scartata:
  la partita resterebbe senza città, quindi fuori dalla mappa e dai conti.
- **Un elenco scritto a mano delle tabelle.** Scartata: un elenco così ha già
  dimenticato cinque posti per gli esercizi (`models/challenge/usi.py`).

## Conseguenze

- Unire e cancellare non si annullano: a rimediare c'è solo il backup.
- Un indirizzo che portava al doppione risponde 404.
- Una tabella nuova che punta a una sala ne impedisce la cancellazione, finché
  qualcuno non la dichiara accessoria: l'errore possibile è conservare troppo.
