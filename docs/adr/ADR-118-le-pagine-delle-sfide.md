# [118] Le pagine delle sfide le compone un pacchetto di sola lettura

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

La pagina «Sfide» elencava le partite per stato, e il template decideva in quale
sezione metterle, con che nome e con quali pulsanti. «Le mie sfide» rifaceva gli
stessi ragionamenti per conto suo, in un'altra forma. Il disegno nuovo mette
davanti quello che aspetta chi legge e aggiunge la mappa dei rivali, che prende
anche le partite di gara.

## Decisione

**`models/sfide/` compone le pagine e legge soltanto**, come `models/pagina_gara/`
(ADR-099) e `models/statistiche/` (ADR-111).

- `riepilogo.py`: la pagina «Sfide». Ogni sezione è un campo di `Riepilogo`.
- `elenco.py`: una riga per sfida, col gruppo che i filtri leggono e la sola
  etichetta che il punteggio non dice. I giorni sono nel fuso di chi legge.
- `rivali.py`: gli avversari più affrontati, da `models/partite/`, quindi gare
  comprese. La geometria sta in `models/grafici/rivali.py`.

Che cosa si può fare di una sfida o di una proposta resta deciso in
`models/individual_match/`; quali partite contano, in `models/certificazione.py`.

## Alternative considerate

- **Metterlo in `models/individual_match/`**: la mappa legge anche le partite di
  gara, e quel pacchetto non le conosce.
- **Lasciare le scelte nei template**: due pagine, due copie delle stesse
  regole, e nessuna provabile senza cercare stringhe nell'HTML.

## Conseguenze

- Una sezione nuova della pagina è un campo di `Riepilogo`.
- Il testo della mappa è nelle schede sotto il disegno, scritte dal server:
  `static/js/rivali.js` sceglie soltanto quale mostrare.
