# [119] Gli esami sono una scala di livelli facoltativi

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Il livello di un esame stava scritto nel nome («Fondamentali — livello 1»), dove
nessuno poteva leggerlo se non a occhio: gli esami erano un elenco alfabetico, e
«il prossimo» era quello a cui si era più vicini, anche se saltava un gradino.
Superarne uno lasciava una riga nel profilo e niente da guardare avanti.

## Decisione

- **`Exam.level` è un numero facoltativo, da 1 a 9.** Lo dice chi compone. Gli
  esami con un livello fanno la scala; gli altri stanno sotto, in un elenco loro.
  La migration non ne deduce nessuno dal nome.
- **Il livello ordina, non chiude**: un esame si chiede anche senza aver superato
  quello prima. Niente si sblocca (ADR-105).
- **Il prossimo è il gradino dopo il più alto superato** (`models/exam/scala.py`).
  Senza una scala, o finita la scala, resta quello a cui si è più vicini.
- **«Pronto» in un esercizio** vuol dire ottenere, nelle ultime cinque volte,
  almeno quanto chi l'esame l'ha superato; finché non sono passati in tre, il 70%
  del massimo. È un consiglio su cosa allenare e **non una soglia**: l'esito resta
  dell'esaminatore (ADR-042), e la pagina lo scrive.
- **Il sigillo** è un ornamento (`components/_sigillo.html`): lo stato lo dice
  sempre anche il testo. Non è un badge da raccogliere (ADR-108): è l'esame
  superato, che c'era già, fatto vedere.
- **«Condividi» manda una frase e l'indirizzo del sito**, mai la pagina: l'esito
  lo legge solo chi c'era.

## Alternative considerate

- **Ricavare il livello dal nome**: gratis, ma fragile, e un nome lo può cambiare
  chiunque lo componga senza sapere che regge un ordine.
- **Più scale, una per percorso**: oggi gli esami sono pochi. Il giorno che ce ne
  saranno due, un percorso si aggiunge accanto al livello senza rifarlo.
- **Una soglia per esercizio decisa da chi compone**: chiederebbe un numero che
  nessuno sa dare prima di aver visto qualcuno passare.

## Conseguenze

- Due esami con lo stesso livello stanno sullo stesso gradino, in ordine di nome:
  il prossimo fra loro è il più vicino.
- `prossimo_esame` ha bisogno anche di cosa si è superato, non solo dei punteggi.
