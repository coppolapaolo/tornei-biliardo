# ADR-128 Le statistiche di chi dirige le gare

**Data**: 2026-12-30
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

Estende l'[ADR-111](ADR-111-statistiche-personali-lette-dai-fatti.md).

## Contesto

«Le tue statistiche» racconta una persona come giocatore. Chi organizza le gare
aveva solo tre numeri nel profilo: gare dirette, gare non disputate, voto. Non
diceva se la gente torna, chi ha smesso di venire, quanto si fa tardi.

## Decisione

1. **Una quinta sezione, «Direzioni»**, e solo per chi ha portato a termine
   almeno una gara di cui è titolare. Le gare sono le stesse di «Gare dirette»
   nel profilo: `condizione_gare_organizzate` più lo stato concluso. Il filtro
   sulle partite certificate qui non c'entra e non si mostra.
2. **Stessa forma delle altre sezioni.** `gare_dirette.py` legge dal database in
   poche query, `direzioni.py` fa i conti con funzioni pure, `models/grafici/`
   dà le coordinate. Niente contatori e niente tabelle nuove.
3. **Le finali dei playoff restano fuori** da chi torna, da chi manca e da
   quando ci si iscrive: ci va chi è invitato, e chi non c'è non ha scelto.
4. **Le ore si leggono solo se sono credibili.** Molti risultati si scrivono
   tutti insieme a fine serata: una serata sotto l'ora o sopra le dodici, e una
   partita sotto i tre minuti, non dicono quanto si è giocato.
5. **Chi dirige vede i nomi di chi non torna.** Sono iscritti alle sue gare, che
   già conosce, e le iscrizioni sono pubbliche. Serve a scrivere a qualcuno.
6. **La linea del voto ha un punto ogni tre giudizi nuovi.** Con un punto per
   giudizio, dalla differenza fra due punti si leggerebbe il voto di una
   persona, che il giudizio (ADR-091) tiene riservato.

## Alternative scartate

* **Una pagina a parte per i direttori.** La stessa persona gioca e dirige: due
  pagine di numeri con filtri uguali sarebbero due posti da ricordare.
* **«Con quale formula finisci prima»**, provata nella bozza. Il committente non
  era convinto, e con poche gare per formula il confronto direbbe quasi solo il
  caso. Al suo posto c'è «Quando si iscrivono».
* **Contare chi si cancella prima dell'avvio.** L'iscrizione tolta si elimina
  dal database e non lascia traccia: si contano solo i ritiri a gara iniziata.

## Conseguenze

* Una gara chiusa scrivendo i risultati alla fine non compare fra le serate.
* Il quadrante mostra una serata per volta, scelta con due frecce grandi o
  toccando la sua corsia: otto archi sottili non si prendono col dito.
