# ADR-129 «Come va» una sala, per chi la gestisce

**Data**: 2026-12-30
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

Accompagna l'[ADR-128](ADR-128-statistiche-di-chi-dirige.md) ed estende
l'[ADR-111](ADR-111-statistiche-personali-lette-dai-fatti.md).

## Contesto

Chi gestisce una sala ne leggeva due totali, partite e giocatori. Non diceva se
la gente torna, in quali sere la sala è piena, quali tavoli lavorano in gara,
quanto portano le gare ospitate.

## Decisione

1. **Una pagina accanto alla scheda**, non dentro «Le tue statistiche»: parla
   di un posto, non di una persona, e chi gestisce due sale ha due pagine. La
   apre `can_manage_venue`: il gestore di quella sala e l'amministratore.
2. **Solo numeri, mai i nomi di chi gioca.** Il direttore vede chi non torna
   alle sue gare (ADR-128) perché le iscrizioni sono pubbliche; che uno giochi
   il giovedì sera in un certo posto invece è una sua abitudine, e la decide lui.
3. **Una fonte sola**: le presenze di `models/kpi/presenze.py`, le stesse dei
   totali della scheda e dei KPI. `pagina_sala.py` legge, `sala.py` fa i conti
   con funzioni pure, `models/grafici/settimana.py` disegna la ruota.
4. **L'ora è quella italiana, non quella di chi legge** (eccezione
   all'ADR-043, come nei KPI): la pagina parla delle sere della sala, e il
   gestore in viaggio deve leggere le stesse sere.
5. **La notte appartiene alla sera prima**, fino alle sei: altrimenti una gara
   del venerdì riempirebbe il sabato.
6. **Il mese in corso si confronta con gli stessi giorni di quello prima.**
   Contro un mese intero sembrerebbe in calo fino all'ultimo giorno.

## Alternative scartate

* **Contare le ore di occupazione dei tavoli.** Servirebbe l'inizio vero di ogni
  partita, che manca quando i risultati si scrivono alla fine. Si conta dove
  finiscono le partite, che si sa sempre.
* **I tavoli anche per le sfide.** Una sfida dice la sala ma non il tavolo.

## Conseguenze

* La pagina legge tutte le presenze e tiene quelle della sala: con i numeri di
  oggi costa poco. Se crescono, il filtro passa nelle query di `presenze.py`.
* Chi scrive tutti i risultati a fine serata vede le partite nella fascia in cui
  li ha scritti.
