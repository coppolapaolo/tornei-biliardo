# [111] Le statistiche personali: una pagina letta dai fatti, grafici disegnati dal server

**Data**: 2026-12-28
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

I numeri di un giocatore stavano in quattro pagine: il profilo, lo storico, le
statistiche delle sfide (`/match/statistics`) e l'andamento degli esercizi.
Quella delle sfide non contava le gare. Nessuna diceva come va una persona nel
tempo, contro chi vince, dove perde. L'app non aveva grafici condivisi: ogni
pagina disegnava i suoi, quasi sempre barre.

## Decisione

**Una pagina sola, «Le tue statistiche»** (`player.statistiche`), a sezioni. Le
prime tre sono Panoramica, Partite e Gare; Allenamento arriva dopo, e fino ad
allora la Panoramica porta alla pagina di oggi. `/match/statistics` porta alla
sezione Partite.

**La compone `models/statistiche/`, che legge soltanto**, come la pagina della
gara (ADR-099). Tutte le sezioni rispondono alla stessa `Domanda`: chi, in che
periodo, con quali partite (ADR-083). I conti sono funzioni pure sulle voci di
`models/partite/` (ADR-096) e sui passi di `models/rating/storia.py`, il lettore
della storia dell'Elo. Non c'è una tabella nuova.

**I grafici sono SVG disegnati dal server.** `models/grafici/` prende numeri e
dà coordinate, e non sa niente di biliardo; le macro di
`components/_grafici.html` le stampano; i colori stanno nel tema. Il JavaScript
(`grafici.js`) serve solo a leggere un segno toccandolo.

**La forma segue il gioco, non il foglio di calcolo**: l'anno è un quadrante, una
partita è una bilia, una disciplina è la sua bilia con attorno la quota di
vittorie, un testa a testa è un filo che sale e scende, gli errori sono petali.

Tre regole di calcolo, scritte in SPECIFICHE.md, «Statistiche personali»:

1. **Le attese sono in triangoli.** L'Elo dell'app è sul triangolo (ADR-052),
   quindi dice quanti triangoli si dovrebbero vincere, non quante partite.
2. **Sotto cinque partite niente percentuali.** «67%» su tre partite cambia di
   venti punti con la prossima.
3. **I fatti si scelgono per scarto.** «Cosa dicono i numeri» misura ogni fatto in
   punti percentuali e mostra i tre più marcati, belli o brutti che siano.

## Alternative

- **Una libreria di grafici nel browser.** Porta centinaia di kB e una
  dipendenza, e disegna soprattutto barre e torte. I nostri disegni sono poche
  decine di righe di geometria ciascuno, provate senza browser.
- **Arricchire `/match/statistics`.** Sarebbe rimasta la pagina delle sole sfide.
- **Salvare i numeri già calcolati.** Vanno aggiornati a ogni correzione, unione
  di account e contestazione. Rileggere le partite di una persona costa
  centinaia di righe.

## Conseguenze

- La curva dell'Elo segue l'ordine in cui le partite sono entrate nel calcolo.
  Quelle di una gara che attendeva la garanzia (ADR-093) entrano giorni dopo: la
  curva le mette nel giorno dell'ultima già contata, e non torna indietro.
- Il quadrante ha posto per un anno: con «Sempre» mostra gli ultimi 12 mesi.
- La serie di vittorie e l'elenco mese per mese non ci sono più: il filo, le
  ultime dieci e il quadrante dicono la stessa cosa.
- Un grafico nuovo è una funzione in `models/grafici/` e una macro. Chi lo usa
  carica `grafici.js` se i suoi segni si leggono toccandoli.

## Emendamento del 2026-12-28: il profilo

- **Il proprio profilo dice chi sei** e riassume gli ultimi 12 mesi in quattro
  numeri, ognuno una porta verso la sua sezione. I numeri non sono ripetuti lì:
  prima il profilo ne aveva una seconda versione, con regole sue.
- **Il profilo di un altro sono le stesse carte**, da `pagina_pubblica`, con le
  macro di `templates/player/statistiche/_carte.html`. Le scelte di privacy
  diventano un `Visibile` e si applicano **prima** dei conti: una partita
  nascosta esce dall'elenco, dal quadrante, dai totali e dai piazzamenti.
  Toglierla solo dall'elenco la lasciava ricavare per differenza.
- «Classifiche» comanda i piazzamenti nelle gare. L'Elo vuole «Statistiche» ed
  «Elo» accesi, e un lettore che è entrato (`elo_visibility`).
- Il «punteggio medio» degli esercizi è tolto: mediava prove con massimi
  diversi, e non voleva dire niente.

**Alternativa scartata**: una pagina sola per i due casi, con condizioni nel
template. Era la forma di prima: ogni sezione chiedeva di chi è il profilo e
cosa è acceso, e le due viste si allontanavano a ogni modifica.
