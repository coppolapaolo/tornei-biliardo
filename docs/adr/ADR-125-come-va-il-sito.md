# [0125] «Come va il sito»: la cronaca dell'amministratore nasce dal registro

**Data**: 2026-12-30
**Stato**: Accepted
**Decisori**: PaCo, Claude

## Contesto

L'amministratore aveva una pagina di KPI con le ultime settimane, e una home con
l'elenco delle gare. Per sapere che cosa sta succedendo adesso, chi si è mosso e
che cosa aspetta una risposta doveva aprire cinque code e l'elenco utenti. PaCo:
«voglio che admin sia in grado di vedere tutto».

Il registro delle attività (ADR-100) sapeva **chi** e **in che giorno**, non a
che ora né su che cosa, e non vedeva referti TPA, obiettivi, esercizi creati,
schede proposte, giudizi, amicizie e segnalazioni.

## Decisione

1. **Il registro porta l'istante e l'oggetto** (`Fatto`). L'attività al giorno
   che usano i KPI ne è una lettura. Le sette funzioni mancanti sono sette voci.
2. **La cronaca racconta gli stessi fatti che i KPI contano**
   (`models/kpi/cronaca.py`): una funzione nuova compare da sola, e un test
   chiede il suo argomento. Una partita è una voce con i suoi giocatori; il resto
   è una voce per persona, funzione e giorno.
3. **La home dell'amministratore è «Oggi»**: numeri di adesso accanto a quelli
   di sette giorni prima *alla stessa ora d'orologio*, code da decidere,
   ventiquattro ore, cronaca. Le gare hanno la loro pagina, `/dashboard/gare`.
4. **Degli allenamenti si vede chi e quando, non risultati né contenuto.** Il
   permesso di lettura di una scheda resta di chi la possiede (ADR-071), anche
   verso l'amministratore. È una scelta di PaCo.
5. **Accendere gli avvisi sul telefono non è una funzione usata.** È una
   preferenza: farebbe risultare attivo chi non ha fatto altro.
6. **Dietro ogni numero ci sono i nomi** («Andamento», «Funzioni»), e l'elenco
   intero si scarica in CSV. I periodi sono di settimane intere, e si confrontano
   con quello prima solo se l'app c'era già per tutto quel tempo.
7. **Niente conteggi salvati.** Con centomila fatti in due anni, molti più di
   quelli veri, la pagina di un anno si calcola in 0,4 secondi.
8. **Ogni persona sta in un segmento solo** (`models/kpi/persone.py`): nuova
   fino a 30 giorni dall'iscrizione, poi attiva entro 14 giorni dall'ultima cosa
   fatta, in allontanamento fino a 45, persa oltre, mai partita se non ha fatto
   niente. L'imbuto conta a ogni passo solo chi ha fatto tutti quelli prima.

## Alternative scartate

- **Una tabella di eventi** scritta da ogni servizio: racconterebbe solo da oggi
  in poi, e ogni funzione nuova dovrebbe ricordarsi di scriverla (ADR-100).
- **Un prodotto esterno di statistiche**: non conosce le gare, chiede un
  consenso, e porta fuori dati delle persone. Google Analytics è appena uscito.
- **Confrontare con la media del giorno intero**: la mattina il sito sembrerebbe
  sempre fermo.

## Conseguenze

- I KPI della pagina «Community» contano anche le funzioni nuove: gli attivi
  possono salire un po' rispetto a ieri, e i nuovi iscritti che «cominciano» pure.
- Una riga cancellata sparisce anche dalla cronaca: racconta i dati che ci sono,
  non è un registro di controllo.
- La pagina legge ventotto giorni di fatti a ogni apertura.
