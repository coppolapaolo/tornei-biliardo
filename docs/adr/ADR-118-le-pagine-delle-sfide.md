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
- `testa_a_testa.py`: tutte le partite a due con una persona, in un indirizzo suo.
- `fine.py`: la sfida arrivata alla fine, vista da uno dei due giocatori. Finché
  si gioca `fine_di` risponde `None` e la pagina resta il segnapunti. Quando i
  triangoli non danno il punteggio, come dopo un forfait o a set, il racconto e
  il disegno non ci sono.
- `proporre.py`: «Fissa una sfida», cioè chi si può invitare e in che giorni ha
  detto di esserci, l'ora da cui si parte e il gioco dell'ultima volta. «A cosa
  giocate» è lo stesso riquadro dell'avvio rapido, e i due moduli diventano una
  configurazione con lo stesso `QuickMatchService.resolve_settings`.
- `trovare.py`: «Trova un avversario», cioè chi ha detto dove gioca nella zona di
  chi legge (ADR-088), i giorni in comune e com'è andata le ultime volte. La
  ricerca per nome vale dappertutto, anche per chi non ha detto niente. «Sfida»
  apre «Fissa una sfida» già piena: la richiesta diretta, che partiva sempre con
  palla 8 al 7, non c'è più.
- `appuntamento.py`: una data con qualcuno, sfida fissata o proposta che aspetta.
  `proposte.py` è la pagina «Proposte», divisa per chi deve rispondere.

«Altra data» non ha una tabella sua: chiude l'invito e crea la proposta nel verso
opposto, in una transazione sola (`ProposalService.propose_another_date`). La
storia della trattativa non resta collegata, ed è voluto: a chi gioca serve
l'ultima data proposta. «Non giocata» si calcola quando si legge
(`IndividualMatch.is_unplayed`): nessuno scheduled task la scrive, quindi chi
comincia la sfida dopo i sette giorni non deve prima riaprirla.

Che cosa si può fare di una sfida o di una proposta resta deciso in
`models/individual_match/`; quali partite contano, in `models/certificazione.py`.

## Alternative considerate

- **Metterlo in `models/individual_match/`**: la mappa legge anche le partite di
  gara, e quel pacchetto non le conosce.
- **Lasciare le scelte nei template**: due pagine, due copie delle stesse
  regole, e nessuna provabile senza cercare stringhe nell'HTML.

## Conseguenze

- Una sezione nuova della pagina è un campo di `Riepilogo`.
- Il testa a testa e il racconto dei triangoli usano lo stesso disegno,
  `models/grafici/altalena.py`: sopra la linea è avanti chi legge.
- Il testo della mappa è nelle schede sotto il disegno, scritte dal server:
  `static/js/rivali.js` sceglie soltanto quale mostrare.
