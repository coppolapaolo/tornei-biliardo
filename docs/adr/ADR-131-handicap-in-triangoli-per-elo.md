# [131] L'handicap in triangoli per ELO: la forza parte dalla categoria

**Data**: 2027-01-01
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

L'handicap per categoria (ADR-095) dà un triangolo per livello, qualunque sia
la differenza vera. Si vuole un handicap che porti ogni partita vicino al 50%,
calcolato dall'ELO.

L'ELO di oggi da solo non basta. Con l'handicap si muove solo fra pari
categoria (ADR-049), quindi le categorie che si incontrano quasi solo lì hanno
rating che partono tutti da 1200 e non si parlano. Misurato sulle gare vere con
`scripts/calibrazione_elo.py`: fra pari categoria l'ELO prevede bene, fra
categorie diverse no. Un B e un C alla pari sono separati da circa 99 punti (fra
34 e 158), e l'ELO ne vede una trentina.

## Decisione

1. **Un terzo tipo di handicap**, `triangoli_elo`, accanto ai due che ci sono.
   Ne condivide il formato: esattamente `r` triangoli, niente set, trio o
   tabelloni, categoria e livello per tutti.
2. **L'ELO pubblico non si tocca.** Si calcola a parte una **forza per
   l'handicap**: le stesse partite, lo stesso motore, ma ognuno parte dalla sua
   categoria. Un livello vale `Gara.handicap_points_per_level` punti, di norma
   100.
3. **La forza impara anche dalle partite fra categorie diverse** giocate con i
   triangoli di vantaggio: lì i triangoli sono veri. Mai da quelle con
   l'handicap concordato al tavolo, dove di solito c'è una wild ball e il
   triangolo non è lo stesso. Fra pari categoria nessuno concede niente
   (ADR-049), quindi quelle partite insegnano sempre, come per l'ELO.
4. **Il vantaggio** è il numero intero di triangoli che porta la partita più
   vicino al 50%, con il pareggio che vale mezza vittoria. Può esserci anche fra
   due della stessa categoria.
5. **Si fissa sulla partita quando nasce** (ADR-075), e **il direttore lo può
   cambiare** finché non si è segnato niente. Il cambio resta nella storia della
   gara.
6. **La partita porta il tipo di handicap con cui è nata**,
   `Match.handicap_type`: quello della gara può cambiare fra un turno e l'altro,
   e da lì dipende se la partita insegna.
7. **La forza non si salva**: si ricalcola quando nasce un turno.

## Alternative Considerate

### Il vantaggio dalla sola differenza di ELO

- **Pro**: un conto solo.
- **Contro**: fra categorie diverse è quasi zero, e vince sempre il più forte.

### Sommare all'ELO un tanto per livello

- **Pro**: semplice da spiegare.
- **Contro**: chi ha già giocato contro altre categorie il divario ce l'ha già
  nell'ELO, e lo si conterebbe due volte. In una simulazione un B batteva un C
  solo il 36% delle volte.

### Ridurre la somma secondo contro chi si è giocato

Corregge il caso B-C e peggiora A-B: nella simulazione un A vinceva il 72%. Il B
sale battendo i C, non perdendo contro gli A.

### Rifare l'ELO di tutti partendo dalla categoria

- **Pro**: un numero solo.
- **Contro**: cambia i rating di chi gioca da tempo, per una funzione che pochi
  useranno. Paolo Coppola: «io non vorrei toccare l'elo, a meno che non sia
  necessario».

## Conseguenze

### Positive

- Nella simulazione ogni coppia di categorie sta vicino al 50%; con un valore
  per livello sbagliato di 20 punti si arriva al massimo al 57%.
- Più partite uno ha giocato contro altre categorie, meno conta la partenza.

### Negative

- Ogni giocatore ha due numeri, l'ELO e la forza. Il secondo non si mostra: il
  Regolamento spiega come nasce.
- I triangoli sono interi: con 5 per partita si resta fra 40% e 60%.

### Rischi

- Il divario di A è misurato su poche partite. Per questo i punti per livello si
  cambiano gara per gara.

## Note Implementative

Fra pari categoria può ora esserci un vantaggio, e quelle partite muovono l'ELO.
L'ELO legge quindi `Match.racks_won` e non il punteggio, che il vantaggio lo
comprende.

Le partite nate prima di `Match.handicap_type` hanno NULL: se hanno un vantaggio
i triangoli erano veri, altrimenti non insegnano.

Ricalcolare 600 partite costa circa 20 ms e sei query, una volta per turno.

## Riferimenti

- `docs/reference/SPECIFICHE.md`, sezione «Match»
- ADR-049, ADR-052, ADR-075, ADR-095, ADR-103
- `models/rating/forza.py`, `models/rating/forza_service.py`,
  `models/match/handicap_triangoli.py`, `models/match/vantaggio_service.py`
- `scripts/calibrazione_elo.py`, `scripts/partenze_handicap.py`
- `tests/new/integration/test_handicap_per_elo.py`
