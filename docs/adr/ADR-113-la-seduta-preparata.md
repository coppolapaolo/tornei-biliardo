# [113] La seduta preparata: una scheda che può durare un giorno solo

**Data**: 2026-12-28
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

«Quanto tempo hai?» propone una seduta di 15, 30, 45 o 60 minuti con gli
esercizi scelti sui numeri di chi si allena. Per segnarla serve tutto quello che
una scheda ha già: voci, caselle, seduta che si riprende, riepilogo. Ma chi la
usa tre volte la settimana si troverebbe dodici schede in più al mese, e
l'elenco delle schede smetterebbe di servire.

## Decisione

**La seduta preparata è una `TrainingSheet` con `is_one_off`.** Sta nell'elenco
finché la seduta è aperta, poi esce da sola. Nel riepilogo «Tieni la scheda» la
rende una scheda come le altre, e così fa chi la modifica.

- **La proposta non scrive.** `prepara` compone le voci e la pagina le mostra;
  la scheda nasce quando si preme un pulsante, con gli esercizi rimasti
  spuntati.
- **Le voci hanno un ordine**: un esercizio che riesce per scaldarsi, i consigli
  di «Per te» col loro motivo, poi quelli del proprio livello e i più provati.
- **I minuti sono una stima dichiarata**: circa dieci a esercizio, tre a prova.
  Non si misura quanto dura davvero.

## Alternative considerate

- **Archiviare la scheda alla chiusura**: nessuna colonna nuova, ma una scheda
  archiviata è una scelta di chi l'ha fatta, e le due cose non si
  distinguerebbero più.
- **Una seduta senza scheda**: caselle, registro e riepilogo leggono la scheda
  ovunque; toglierla sarebbe stato riscrivere la seduta.

## Conseguenze

- Le sedute preparate contano come le altre nelle statistiche e nelle prove.
- Restano righe di schede usate una volta sola: sono poche decine di byte, e
  sono la storia di chi si è allenato.
