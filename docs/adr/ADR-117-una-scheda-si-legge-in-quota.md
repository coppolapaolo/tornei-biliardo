# [117] Una scheda si legge in quota, con una bilia per voce

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Il registro di una scheda e la fine di una seduta mostravano righe di numeri:
«7», «24», «10 minuti». Per sapere dove si è forti bisognava fare i conti a
mente, perché ogni voce ha il suo «su quanto». La striscia della seduta era una
barra che si riempiva e non diceva niente degli esercizi.

Riaprendo la fine di una seduta vecchia, inoltre, il confronto era con tutte le
altre, comprese quelle venute dopo: un record di allora risultava perso.

## Decisione

- **Una voce vale la quota di ciò che era ottenibile**, la scala dell'andamento
  (ADR-068). La calcola `models/training_sheet/fatto.py`, dalla casella compilata
  quella sera e non dalla scheda di oggi. Minuti e «fatto» non hanno un massimo:
  si mostrano come sono, e restano fuori dal radar.
- **Il radar compare da tre voci con un massimo.** Con meno non è una forma.
- **La posizione nella scheda dà la bilia**, ed è la stessa ovunque: elenco,
  radar, seduta, fine, composizione.
- **La fine di una seduta nomina al più due esercizi**: quello salito di più e
  quello da riprendere, sopra le soglie `SALTO` e `CALO` di `summary_view.py`.
- **Una seduta si confronta solo con quelle che aveva alle spalle.**
- **«Metti in una scheda» non salva**: apre la composizione con la voce in coda,
  e quanto farne lo dice chi compone (ADR-072).

## Alternative considerate

- **Una barra per voce**: più facile da leggere in fila, ma non dà una forma da
  riconoscere, e il committente non le vuole.
- **Radar per abilità**: c'è già nelle statistiche, su tutti gli esercizi. Qui
  la domanda è un'altra: come va *questa* scheda.
- **Salvare la voce subito, con un numero proposto**: un tocco in meno, ma nella
  scheda entrerebbe un numero che nessuno ha scelto.

## Conseguenze

- Una scheda di soli minuti non ha radar né cifra: restano le voci.
- Se una voce si toglie, le bilie di quelle dopo cambiano numero, come nella
  scheda. La bilia dice la posizione, non l'identità dell'esercizio.
