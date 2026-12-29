# ADR-120 · Un allievo ha una pagina, e l'elenco comincia da chi ha bisogno

**Stato**: accettata · **Data**: 2026-12-29
**Emenda** [ADR-070](ADR-070-gruppi-di-allievi-e-triage.md) §4, le sezioni di
«I miei allievi» · **Segue** [ADR-069](ADR-069-istruttore-e-allievo.md)

## Contesto

«I miei allievi» metteva tutte le persone sullo stesso piano: tre sezioni, e
sotto ogni nome gli stessi pulsanti. Con venti allievi lo schermo era pieno di
comandi, fra cui «Togli», e per sapere da chi cominciare bisognava leggerlo
tutto. Di una persona si poteva aprire una scheda, non la persona: niente
rispondeva a «come sta andando Sara?».

## Decisione

1. **In cima una persona sola** (`Allievi.primo`): chi aspetta un passaggio di
   livello, poi chi manca da più tempo, poi chi è fermo. Se nessuno ha bisogno,
   il riquadro non c'è.
2. **Una quarta sezione, «In crescita»**: l'ultima seduta ha superato il massimo
   di tutte quelle prima, e prima ce n'erano almeno due. Come le altre è un
   fatto con due numeri che si controllano, e non «sta migliorando», che
   l'ADR-070 esclude. L'ordine dei segnali diventa passaggio, assenza, stallo,
   crescita, resto.
3. **Ogni allievo ha una pagina** (`/istruttore/allievi/<id>`,
   `models/istruttore/allievo_view.py`), e i gesti stanno lì: confermare, dare
   una scheda, mettere in un gruppo, togliere. Nell'elenco la riga intera apre
   la pagina.
4. **La pagina legge solo le schede che l'allievo ha aperto.** Vale anche per i
   sette giorni: contare tutto il suo allenamento direbbe all'istruttore una
   cosa che l'allievo non ha deciso di dirgli. La pagina lo scrive, perché una
   settimana vuota non si legga come «non si allena». Chi non ti ha aperto
   niente non ha una pagina: 404.

## Alternative scartate

* **I sette giorni su tutto l'allenamento**, più ricchi e più utili: aprono una
  finestra che l'ADR-069 tiene chiusa.
* **Un punteggio di priorità** per ordinare le persone: sarebbe una formula che
  nessuno può controllare. L'ordine usa le sezioni che ci sono già.
* **Le note dell'istruttore**, che il bozzetto mostrava: è una funzione nuova,
  con una tabella e una domanda sua (l'allievo le vede?). Si decide a parte.

## Conseguenze

* Una seduta record sposta la persona da «Tutto bene» a «In crescita» finché non
  ne chiude un'altra.
* Le route che agiscono su un allievo tornano alla sua pagina.
* Presidi: `tests/new/unit/test_allievi_triage.py`,
  `tests/new/integration/test_pagina_allievi.py`.
