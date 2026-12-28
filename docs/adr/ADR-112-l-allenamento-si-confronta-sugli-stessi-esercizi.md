# ADR-112 L'allenamento si confronta sugli stessi esercizi

**Data**: 2026-12-28
**Stato**: Accepted
**Decisori**: Paolo Coppola

Emenda l'[ADR-068](ADR-068-andamento-una-scala-sola.md), punti 5 e 6.
L'unità resta la quota di ciò che era ottenibile.

## Contesto

L'andamento faceva la media di tutte le prove di un periodo e la confrontava con
la media del periodo prima. Ogni prova pesava uno, e gli esercizi si
mescolavano. Chi questo mese sceglie esercizi più facili risultava migliorato;
chi comincia una cosa difficile risultava peggiorato. Lo stesso numero decideva
quando un obiettivo su un'abilità era raggiunto.

## Decisione

1. **Ogni esercizio pesa uno.** Il livello di un'abilità è la media dei livelli
   degli esercizi che la allenano, e il livello di un esercizio è la media delle
   sue prove. Quaranta prove sull'esercizio preferito non coprono le altre.
2. **Il cambiamento si misura sugli stessi esercizi.** Si prendono quelli fatti
   in tutti e due i periodi, si fa la differenza per ciascuno e poi la media.
   Senza esercizi in comune il confronto non c'è, e la pagina lo dice.
3. **Nel radar il contorno di prima è l'adesso meno il cambiamento.** Fra i due
   contorni si vede così solo il progresso. La media del periodo prima, su
   esercizi diversi, direbbe un'altra cosa. Una voce senza confronto lascia un
   buco nel tratteggio: non vale zero.
4. **L'obiettivo su un'abilità parte da dov'eri e si muove col cambiamento.** Si
   confronta l'ultimo mese col mese che precedeva l'obiettivo. Chi nel mese ha
   fatto solo esercizi nuovi resta alla partenza.
5. **Una pagina sola.** «Il tuo allenamento» diventa la sezione Allenamento di
   «Le tue statistiche» (ADR-111), obiettivi compresi. `/challenges/andamento`
   rimanda lì.

## Alternative scartate

* **Pesare le prove per la difficoltà misurata dell'esercizio.** Confronterebbe
  anche esercizi diversi, ma la difficoltà si conosce solo per gli esercizi
  provati da molti, e un numero corretto con un altro numero stimato non si
  spiega a chi lo legge.
* **Mostrare nel radar la media vera del periodo prima.** È un dato osservato,
  ma riporta l'errore dentro il disegno.
* **Chiedere un minimo di esercizi in comune.** La frase dice già su quanti
  esercizi è fatto il confronto, e chi legge ne tiene conto.

## Conseguenze

* Il contorno di prima è un valore ricavato, non una media osservata. La legenda
  dice «Prima, sugli stessi esercizi».
* Un obiettivo su un'abilità non avanza se si cambiano tutti gli esercizi. È il
  prezzo di non farlo avanzare per finta.
* Il numero dell'obiettivo e quello del radar possono differire: il primo è un
  cambiamento da un punto di partenza, il secondo il livello di oggi.
* Gli obiettivi già raggiunti restano raggiunti, con la loro data.
