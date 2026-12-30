# [0127] La salute del sito, dal registro e dagli esiti dei lavori

**Data**: 2026-12-30
**Stato**: Accepted
**Decisori**: PaCo, Claude

## Contesto

Per sapere se il sito va bene l'amministratore doveva aprire GlitchTip, i log
degli scheduled task e la console. Un lavoro fermo o un'email mai partita non li
notava nessuno, e il requisito dei due secondi non si misurava su richieste vere.

## Decisione

1. **Attese ed errori vengono dal registro degli accessi**, come le visite
   (ADR-126): per giorno e per endpoint, richieste, quante oltre i due secondi,
   mediana e 95° percentile. File e aggiornamenti in sottofondo restano fuori.
2. **Degli errori 400 e 404 contano solo quelli raggiunti da una nostra
   pagina**: sono link rotti, moduli rifiutati o endpoint assenti dalla matrice
   (ADR-028). Da fuori sono quasi sempre programmi che scandagliano il web. Gli
   errori del server contano tutti.
3. **Ogni lavoro periodico scrive com'è andato in un file**
   (`scripts/esito.py`, `instance/lavori/<nome>.json`). La copia del database e
   il deploy non avviano l'app apposta, quindi non possono scrivere in una
   tabella. Un esito troppo vecchio vale «fermo».
4. **Si salvano solo le consegne mancate** (`mancata_consegna`), senza dire a
   chi: scrivere anche quelle riuscite occuperebbe il database a ogni notifica.
5. **«Oggi» conta i guasti** fra le cose che aspettano: lavori non riusciti o
   fermi, e pagine andate in errore ieri.

## Alternative scartate

- **Misurare i tempi nell'app**: una scrittura a ogni richiesta (ADR-106).
- **Leggere GlitchTip dalle sue API**: un altro segreto da custodire, e non sa
  né i tempi né dei lavori. Il dettaglio di un errore resta là.

## Conseguenze

- È il tempo del server: la rete di chi legge non c'è.
- Un lavoro giornaliero nuovo ha bisogno di una voce in
  `models/salute/lavori.py`, e un test lo chiede.
- Un'email accettata dal server di posta e poi respinta non risulta mancata.
