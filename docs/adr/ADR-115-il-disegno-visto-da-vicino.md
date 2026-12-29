# [115] Il disegno visto da vicino

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Un esercizio si riconosce dalla disposizione, ma nell'elenco il tavolo intero è
largo due dita e le bilie sono puntini. L'ADR-087 vieta di ritagliare
l'immagine, e ha ragione: un ritaglio alla cieca toglie bilie senza che si
veda. Degli esercizi disegnati però la **scena** dice dove sta ogni cosa.

## Decisione

**Un disegno si ritaglia solo sapendo dove sono le bilie.**
`models/challenge/inquadratura.py` legge la scena e sceglie la finestra più
piccola che contiene bilie, bersagli e un margine, con la sponda quando è
vicina. Se le voci sono sparse, la finestra è il tavolo intero.

- **Una foto resta intera.** Senza scena non c'è inquadratura e vale l'ADR-087.
- **Si ritaglia l'immagine già salvata**, con quattro percentuali nel CSS. Il
  tavolo lo sa disegnare solo il disegnatore, e un secondo motore sul server
  prima o poi disegnerebbe un'altra cosa.
- **Il disegno completo è sempre a un tocco**: «Ingrandisci il disegno» lo apre
  a schermo intero, con i dettagli dei tiri. Col telefono in piedi è girato per
  il lungo. Sulla pagina dell'esercizio il computer mostra il tavolo intero.
- **Niente comandi sopra il disegno grande**: coprirebbero una bilia.

## Alternative considerate

- **Una seconda immagine ritagliata, salvata accanto alla prima**: due file da
  tenere allineati, e un'elaborazione di tutti gli esercizi già disegnati.
- **Ridisegnare la scena in SVG sul server**: nitido a ogni misura, ma
  duplica le regole del disegnatore.
- **Lasciar scegliere l'inquadratura all'autore**: il disegnatore ha già una
  cornice, e quando c'è la si rispetta. Chiederla sempre è un passo in più per
  una cosa che si calcola.

## Conseguenze

- L'inquadratura dipende dalla geometria dell'immagine esportata: due pixel per
  unità e la cornice del tavolo. Se il disegnatore la cambia, cambia
  `inquadratura.py`; il presidio è `tests/new/unit/test_inquadratura.py`.
- Il dataset della guida ha disegni con la scena (`scripts/help_docs/disegni.py`),
  altrimenti le figure mostrerebbero un'app diversa da quella vera.
