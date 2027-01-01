# Rating Domain

## Purpose

Rating Elo dei giocatori, calcolato a **rack** e aggiornato a partita conclusa.

**Core Responsibilities:**
- Tre pool di rating, uno per vista di certificazione (ADR-083)
- Registro dei delta applicati a ogni partita
- Regola unica su quali partite contano (`RatingEligibility`, ADR-049)
- Ricalcolo completo dei pool

Le **categorie** dei giocatori non vivono qui: sono per competizione, su
`Inscription.categoria_id`, in `models/categoria/` (ADR-049).

---

## Quick Reference

```python
from models.rating.models import RatingSystem, PlayerRating, MatchRatingHistory
from models.rating.calculation_service import RatingCalculationService
from models.rating.eligibility import RatingEligibility

# Conta per l'ELO? None = si'; altrimenti un RatingExclusion col motivo
motivo = RatingEligibility.exclusion_reason(match)

# In un ciclo: costruisci l'indice delle categorie una volta sola
index = RatingEligibility.build_index(matches)
motivo = RatingEligibility.exclusion_reason(match, index=index)

# Aggiornamento (di solito lo fa l'handler dell'evento, non il chiamante)
RatingCalculationService.process_match_result(match)
RatingCalculationService.process_individual_match_result(individual_match)
```

---

## Pool di rating (`RatingSystem`)

| Sistema | Partite | Uso |
|---|---|---|
| `ELO` | solo match di torneo — vista *Tornei* | competitivo; sincronizzato su `User.elo_rating` |
| `ELO_GLOBAL` | tornei + sfide confermate da entrambi — vista *Confermate* | solo display |
| `ELO_ALL` | anche le sfide firmate da uno solo — vista *Tutte* (ADR-083) | solo display |
| `INTERNAL` | — | rating interno di club |

Un match di torneo aggiorna i tre pool; una sfida individuale mai `ELO`.
Quali sfide entrano lo decide `models/certificazione.py`
(`sfida_conta_per_elo`: niente forfait, niente pareggi). Tutti i `process_*`
sono **idempotenti per pool**: se esiste gia' una riga di `MatchRatingHistory`
per quella partita e quel sistema, non fanno niente.

`ELO_GLOBAL` lo muove l'evento della seconda firma. `ELO_ALL` lo segue
l'ascoltatore di sessione `elo_tutte.py`: una sfida entra alla prima firma, ed
esce — con un ricalcolo da zero del solo pool, perche' l'ELO dipende
dall'ordine — quando perde le firme o finisce in forfait.

Chi cambia i fatti sotto l'ELO (unione di account, riassegnazione, categorie
corrette) chiama `recalculate_all_pools()`, mai un pool solo.

---

## Models

- **`PlayerRating`**: `user_id`, `rating_system`, `rating_value`, `confidence`,
  `robustness` (rack giocati, non partite), `last_updated`, `external_id`,
  `verified`.
- **`MatchRatingHistory`**: un delta per (partita, giocatore, sistema) —
  `match_id` o `individual_match_id`, `old_rating`, `new_rating`, `delta`,
  `robustness_increment`.

---

## Il motore (`rack_engine.py`, ADR-052)

`ΔR = k · (vinti − attesi)` sui **rack**, non sull'esito: un 7–0 e un 7–6
muovono i rating in modo diverso. Scala di FargoRate (100 punti), partenza
`rack_engine.PARTENZA`. Il motore non conosce il database: lo usa
`RatingCalculationService`.

Con lo stesso motore `forza.py` calcola la **forza per l'handicap**: le stesse
partite, ma ognuno parte dalla propria categoria. È un conto a parte, puro, che
non scrive niente e non tocca i pool. Le partenze e le partite da cui impara le
sceglie `forza_service.py`; il vantaggio che ne esce è dell'handicap in
triangoli per ELO (ADR-131).

I triangoli vinti si leggono da `Match.racks_won`, mai da `player*_score`: con
quell'handicap anche due pari categoria possono partire con un vantaggio, e il
punteggio lo comprende.

---

## Quali partite contano (`eligibility.py`, ADR-049)

`RatingEligibility.exclusion_reason` restituisce il **motivo**
(`RatingExclusion`: `WALKOVER`, `HANDICAP_CATEGORY_MISSING`,
`HANDICAP_DIFFERENT_CATEGORY`, `PROVA`, `GARANZIA_IN_ATTESA`,
`GARA_CONTESTATA`, `NON_GIOCATA`) o `None`. Con l'handicap l'ELO si
muove solo fra giocatori della **stessa categoria**; l'handicap da solo non
esclude. `counts_for_rating` e' la forma booleana.

Gli ultimi tre vengono dalla gara di chi non è ancora garante (ADR-093,
`models/organizzatore/garanzia.py`) e **dipendono dall'orologio**: la stessa
partita è esclusa oggi e conta fra sette giorni. Quindi:

- nei ricalcoli l'ordine non è `ended_at` ma `momento_elo` (la scadenza, per
  le partite di quelle gare): ordinare per `ended_at` dà un ELO diverso dal
  vivo, e il test `test_il_ricalcolo_da_lo_stesso_elo_del_vivo` lo vede;
- l'ELO di una gara che diventa definitiva lo applica `rendi_definitive`
  (dal `before_request` o, fuori richiesta, dall'handler): non serve uno
  scheduled task, e non va aggiunto.

Handler (`RatingEventHandlers`), ricalcoli e `scripts/diagnose_elo.py` passano
tutti da qui: `process_match_result` **non** rilegge la regola, quindi chi lo
chiama deve aver gia' escluso le partite che non contano.

---

## Do Not

- **Do not decide ELO eligibility with your own `if`** (es. `effective_has_handicap`) - Use `RatingEligibility`
- **Do not look for categories here or on `User`** - They live on `Inscription.categoria_id` (`models/categoria/`)
- **Do not call `db.session.commit()`** - `RatingCalculationService` does not commit: the caller owns the transaction (`@transactional`)
- **Do not recompute a single pool after changing the facts** - `recalculate_all_pools()`: the others would stay behind
- **Do not decide which individual matches count with your own filter** - `models/certificazione.py` (ADR-083)

---

## Cross-References

- **Categorie**: `models/categoria/`
- **Events**: `RatingEventHandlers` in `event_handlers.py` (`MatchCompletedEvent`, `IndividualMatchCompletedEvent`)
- **ADR**: `docs/adr/ADR-049-same-category-restores-elo-in-handicap-events.md`, `docs/adr/ADR-052-rating-model-decided-by-measurement.md`

---

## Errori già commessi

Errori capitati davvero in questo dominio, con la strada giusta e il presidio che li tiene fermi.

| Errore | Strada giusta |
|--------|---------------|
| `match.effective_has_handicap` letto per decidere se una partita conta per l'ELO | `RatingEligibility.exclusion_reason(match)` (`models/rating/eligibility.py`): dall'ADR-049 l'handicap **da solo** non basta più a escludere — decide la differenza di **categoria**. Nei cicli passa l'indice di `build_index`, altrimenti il ricalcolo fa due query per match |
