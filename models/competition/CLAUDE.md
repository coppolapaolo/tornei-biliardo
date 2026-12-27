# Competition Domain

## Purpose

Manages individual competition rounds (Gara) within tournaments or as standalone events.

**Core Responsibilities:**
- Gara lifecycle management (setup → inscription → playing → completed)
- Player inscription and waitlist management
- Round creation and progression
- Advanced round management with locking mechanisms

**Related Domains:** [matchmaking/](../matchmaking/) for pairing, [match/](../match/) for scoring, [campionato/](../campionato/) for multi-gara tournaments.

---

## Quick Reference

```python
from models.competition.models import Gara, Inscription
from models.competition.services import GaraService
from models.competition.inscription_service import InscriptionService
from models.competition.round_service import RoundService
from models.competition.state_service import StateService
from models.competition.round_manager import AdvancedRoundManager
from models.status_enum import GaraStatus, Discipline
from models.base import utc_now

# Create gara
gara = GaraService.create_gara(
    number=1, name="Prova 1", date=date(2025, 10, 15),
    discipline=Discipline.EIGHT_BALL.value, distance=5,
    campionato_id=campionato.id,  # or None + director_id for standalone
    time=time(18, 0), rounds_count=3, min_participants=6
)

# Open inscriptions
gara = InscriptionService.open_inscriptions(
    gara_id=gara.id,
    inscription_start=utc_now(),
    inscription_end=utc_now() + timedelta(days=7)
)

# Inscribe player (auto-waitlist if full)
inscription = InscriptionService.inscribe_user(user_id=user.id, gara_id=gara.id)

# Start first round
gara = RoundService.start_first_round(gara_id=gara.id)

# Create next round
counts = RoundService.create_round_with_strategy(gara_id=gara.id, round_number=2)
# Returns: (total, normal, bye, trio)

# Check round lock status
from models.competition.round_manager import RoundLockStatus
lock = AdvancedRoundManager.get_round_lock_status(gara.id, round_number=2)
if lock == RoundLockStatus.LOCKED:
    # Cannot modify - subsequent round exists
```

---

## Key Models

### Gara
**Key Fields:** `campionato_id` (nullable for standalone), `director_id`, `status`, `date`, `time`, `discipline`, `distance`, `is_race_to`, `rounds_count`, `current_round`, `min_participants`, `max_participants`, `matchmaking_strategy`, `withdraw_policy`

**Status Values:** `setup`, `inscription`, `playing`, `completed`

**Key Methods:**
- `get_real_status()` - Actual status (considers round completion, inscription expiry)
- «c'è un altro turno?» → `strategy.has_round(gara, n)`, **non** un confronto
  con `rounds_count`: nel doppio KO la bella sta un turno oltre quelli
  programmati e solo se la finale la richiede (issue #239).
- `can_inscribe()` - In inscription period?
- `is_full()` / `has_waitlist()` - Capacity checks
- `validate_strategy_configuration()` - Validate matchmaking config

### Inscription
**Key Fields:** `user_id`, `gara_id`, `is_withdrawn`, `is_forfeit`, `is_waitlist`, `waitlist_position`, `initial_order`

`accepted_terms` (ADR-075): data, ora, sala e quota che il giocatore ha
accettato, scritte alla nascita dell'iscrizione da un ascoltatore
(`riconferma.registra_ascoltatore`) e a ogni riconferma. «Da riconfermare»
**si calcola** (`campi_da_riconfermare`): data, orario spostato di più di
un'ora, sala, quota in aumento. Nessun ritiro automatico.

---

## Services

### GaraService (Facade)
- `create_gara(...)`, `update_gara(...)`, `delete_gara(...)`
- `soft_delete_gara(gara_id, cascade_option)` - "delete_all" or "keep_matches"
- `add_director(...)`, `remove_director(...)`

### InscriptionService
- `inscribe_user(...)` - Auto-waitlist if full
- `uninscribe_user(...)` - Promotes first waitlist
- `admin_uninscribe_user(...)` - With notification
- `open_inscriptions(...)`, `modify_inscription_dates(...)`

### RoundService
- `start_first_round(...)` - Shuffles inscriptions, creates first round
- `create_round_with_strategy(...)` - Idempotent, locks previous round
- `cancel_first_round_startup(...)` - Return to inscription state

### StateService
- `to_inscription(gara)` - setup → inscription
- `reopen_setup(gara)` - inscription → setup
- `start_playing(gara)` - inscription → playing
- `complete(gara)` - playing → completed

### AdvancedRoundManager
- `get_round_lock_status(gara_id, round_number)` - LOCKED/UNLOCKED
- `can_modify_match(match_id)` - Riaprire: azzerare, tavolo, ritiro (solo turno corrente)
- **Correggere** un risultato chiuso è un'altra domanda: `correzione_turni.perimetro_correzione` (ogni turno, ADR-101; a gara conclusa passando dall'anteprima, `models/match/correzione_gara_conclusa.py`, ADR-104)
- `reset_match_with_validation(match_id)` - Respects locking
- `cancel_round(gara_id, round_number)` - Delete round matches

---

## Do Not

- **Do not use `status` directly for UI** - Use `get_real_status()` which considers round completion
- **Do not forget director requirement** - Standalone gara needs `director_id`, campionato gara inherits directors
- **Do not assume idempotency fails** - `create_round_with_strategy()` returns counts if round exists
- **Do not call `db.session.commit()`** - All services use `@transactional`
- **Do not hard-delete inscriptions** - Use soft delete/withdraw mechanisms
- **Do not reopen matches of locked rounds** - Check `can_modify_match()`; correcting a result is allowed (`perimetro_correzione`)
- **Do not confuse Random strategy** - Creates ALL rounds at startup, others create one at a time
- **Do not create gare with non-sequential dates** - Gara N must have date/time >= gara N-1 (ADR-016)

---

## State Machine

```
setup ──→ inscription ──→ playing ──→ completed
         ↑           ↓
         └───────────┘
```

---

## Match Lifecycle Operations

Definizioni canoniche delle operazioni che agiscono sui `Match` di una gara.
Razionale completo in [ADR-026](../../docs/adr/ADR-026-reset-match-preserves-pair-semantics.md)
(sezione "Operations Glossary").

**Regola generale:** `reset` corregge, `cancel_round` annulla. Sono operazioni
semanticamente distinte — confonderle è stata la causa di ADR-002 parzialmente
sbagliato (vedi "Previous Assumption Debunked" in ADR-026).

### `RackService.reset_match_complete(match_id)` — score correction

- **Intent del director**: "Ho sbagliato a inserire lo score, lo correggo
  rigiocando gli stessi rack con gli stessi giocatori."
- **Match preservato** (stesso id/round/pair), rack eliminati, scores azzerati,
  status → PLAYING/PENDING (in base al `table_assignment`)
- **`PlayerEncounter` PRESERVATO** — il pair resta "incontrato" per l'anti-rematch
- Per trio match delega a `TrioScoringService.reset` (azzera trio rack e stato)
- Bloccato per match bye; bloccato da `RoundLockStatus.LOCKED` quando passato
  attraverso `AdvancedRoundManager.reset_match_with_validation`
- **Bloccato se la gara ha un `Tiebreaker` attivo** (stato != `CANCELLED`):
  lo spareggio certifica implicitamente i risultati della gara. Il director
  deve prima annullare lo spareggio (o attendere che ne venga creato uno
  nuovo) per riabilitare il reset. Vedi spec
  `_bmad-output/implementation-artifacts/spec-reset-blocked-by-tiebreaker.md`.

### `AdvancedRoundManager.bulk_reset_round_matches(gara_id, round_number)` — mass reset

- **Intent del director**: "Voglio resettare tutti i match di un turno,
  tipicamente per poi annullarlo (`cancel_round` richiede match senza risultati)."
- Delega a `reset_match_with_validation` per ciascun match completato del round
- Ogni singolo reset segue la semantica di `reset_match_complete` (pair preservato)
- Errori per-match raccolti (savepoint rollback), continua sui rimanenti
- Aggiorna la progressione del round dopo il reset massivo

### `AdvancedRoundManager.cancel_round(gara_id, round_number)` — round cancellation

- **Intent del director**: "Voglio annullare l'intero turno. I pair potranno
  essere ri-generati diversamente al prossimo avvio."
- **Precondizione**: nessun match del round può avere risultati parziali
  (usare `bulk_reset_round_matches` prima se necessario). **I match bye
  (`is_bye=True`) sono esclusi dal check**: non portano un risultato inserito da un
  utente. Semanticamente il bye è "sempre in stato iniziale". Walkover (`is_bye=False` + forfeit → `score > 0`)
  invece bloccano — rappresentano azioni umane e vanno resettati.
  Spec: `spec-cancel-round-ignores-bye.md`.
- **Bloccato se la gara ha un `Tiebreaker` attivo** (stato != `CANCELLED`) —
  stessa semantica del reset (vedi sopra).
- Solo round corrente o successivi sono cancellabili
- **`Match` eliminati**, `Rack` eliminati, `RoundClassification` eliminate.
  `TrioMatch` associati cascano via `cascade="all, delete-orphan"` sulla
  backref `Match.trio_match`.
- **`PlayerEncounter` del round ELIMINATI** via `delete_round_encounters` —
  pair liberati per ri-generazione diversa
- `gara.current_round` decrementato (torna a INSCRIPTION se era il primo round)

### Tabella riassuntiva

| Operazione | `Match` | `Rack` | `PlayerEncounter` | Pair semantics |
|---|---|---|---|---|
| `reset_match_complete` | preservato | eliminato | **preservato** | stessi due rigiocano |
| `bulk_reset_round_matches` | preservati (tutti) | eliminati (tutti) | **preservati** (tutti) | stessi pair del round rigiocano |
| `cancel_round` | **eliminati** | eliminati | **eliminati** | pair liberati, ri-generabili |

---

## Round-level overrides (RoundConfiguration, ADR-027)

`RoundConfiguration` permette al director di sovrascrivere
disciplina, distanza e modalità per ogni singolo turno della gara. Persistito
via API:

| Endpoint | Scopo |
|---|---|
| `GET /admin/gara/<id>/round-config` | Lista override + defaults gara |
| `POST /admin/gara/<id>/round-config/<n>` | Upsert (JSON body) |
| `DELETE /admin/gara/<id>/round-config/<n>` | Rimuovi override (idempotente) |

Dal 2026-09-29 (ADR-075) si cambiano i turni non ancora avviati, anche a
gara avviata; mai con la strategia casuale, dove esistono già tutti
(`campi_modificabili.motivo_turno_non_modificabile`, 409 altrimenti). Un
round senza override usa i default della gara.

I match creati dal round-creation sono popolati con i valori effettivi
(override ∨ default gara) tramite l'helper `resolve_round_overrides(gara, n)`
in `round_creation.py`. Lo scoring legge poi `match.distance_config` /
`match.effective_*` (vedi `models/match/CLAUDE.md`).

---

## Cross-References

- **Matchmaking**: [../matchmaking/](../matchmaking/) - Pairing strategies (Amalfi, Round-Robin, Elimination)
- **Match Execution**: [../match/](../match/) - Match and scoring
- **Classification**: [../classification/](../classification/) - Rankings
- **ADR-027**: [../../docs/adr/ADR-027-round-level-configuration-enforcement.md](../../docs/adr/ADR-027-round-level-configuration-enforcement.md) - Round-level configuration enforcement

---

## Errori già commessi

Errori capitati davvero in questo dominio, con la strada giusta e il presidio che li tiene fermi.

| Errore | Strada giusta |
|--------|---------------|
| Co-direttore con `role != director` | `GaraService`/`TournamentService.add_director` lo rifiutano (`ValidationError`): i co-direttori sono sempre `role=director` |
| Dare alla X i triangoli della distanza | La X vale una vittoria e **zero** differenza (SPECIFICHE.md, «Strategia di abbinamento»): nasce con `player1_score = 0` in `round_creation.py`, e `ScoreAggregator._process_bye_match` somma quello zero ai vinti senza contarne di persi. Fino al 2026-08-23 valeva `round_distance`, e con la classifica a vittorie — che ordina per `(vittorie, differenza triangoli)` — chi riposava scavalcava chi aveva vinto giocando. Presidiato da `test_stagione_e2e_x_e_abbinamenti.py` e `test_specifiche_conformita.py` |
| Assumere che la X con **challenge** segua la stessa regola | Non la segue: lì la differenza è **pari al punteggio della prova** (SPECIFICHE.md, «Strategia di abbinamento»), non zero. Il punteggio arriva grezzo in classifica, ed è sicuro perché `ProvaDellaXService.dichiara` rifiuta tutto ciò che esce da `[0, effective_distance]` — la scala la impone chi registra il dato, non chi lo legge. Fino al 2026-08-23 il punteggio veniva **scartato** e sostituito dalla distanza, il che rendeva la variante con prova indistinguibile dalla X secca. Presidiato da `test_x_replacement_score_scale.py` |
| Validare il punteggio della prova contro `gara.distance` | `match.effective_distance` (ADR-027): in un turno «al 3» dentro una gara «al 5» il massimo è 3, e leggere la gara accetterebbe un punteggio che in quel turno nessuno può ottenere giocando |
