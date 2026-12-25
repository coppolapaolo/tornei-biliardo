# Match Domain Documentation

## Purpose

The Match domain handles the execution and scoring of individual matches within competitions. It supports both single-rack matches and complex multi-set matches with multiple disciplines.

**Core Responsibilities:**
- Match lifecycle management (pending → playing → completed)
- Rack-level scoring for single matches
- Multi-set match support with Set/SetRack models
- Trio match support (3-player matches)
- Match result validation and state transitions
- Handicap system integration

**Related Domains:**
- See [../competition/CLAUDE.md](../competition/CLAUDE.md) for competition rounds
- See [../matchmaking/CLAUDE.md](../matchmaking/CLAUDE.md) for player pairing
- See [../classification/CLAUDE.md](../classification/CLAUDE.md) for rankings
- See [../rating/](../rating/) for handicap calculations

---

## Quick Reference

### Most-Used Classes

```python
from models.match.models import Match, Rack, TrioMatch, TrioRack
from models.match.set_models import Set, SetRack
from models.match.services import MatchService, RackService
from models.match.trio_config import TrioConfig
from models.status_enum import MatchStatus

# Create match
match = MatchService.create_match(
    gara_id=gara.id,
    round_number=1,
    player1_id=10,
    player2_id=20
)

# Add rack (helper: computes the next rack_number, then RackService.add_rack_result)
from models.match.services import add_rack
rack = add_rack(match.id, winner_id=10, added_by_id=director.id)

# Complete match
MatchService.to_completed(match.id)
```

---

## Key Classes

### Match Model (`models.py`)

**Purpose**: Core match entity representing a game between players.

**Critical Fields:**
```python
# Identity
id: int (PK)
gara_id: int (FK, cascade delete)
round_number: int

# Players
player1_id: int (FK to user.id)
player2_id: int (FK to user.id)
is_bye: bool - default False
is_trio: bool - default False

# Scores (Meaning depends on match type)
player1_score: int - default 0  # Racks won (legacy) OR Sets won (multi-set)
player2_score: int - default 0  # Racks won (legacy) OR Sets won (multi-set)
winner_id: int (FK to user.id)

# Multi-Set Configuration
match_distance: int - default 1  # Sets to win
is_multi_set: bool - default False
current_set_number: int - default 1

# Status
status: str(20) - default "pending" (use MatchStatus enum)
is_locked: bool - default False
round_locked: bool - default False

# Discipline Override
discipline: str(50) - nullable (override gara discipline)

# Handicap System
has_handicap: bool - default False
player1_handicap: int - default 0
player2_handicap: int - default 0
handicap_explanation: str(255)
```

**Key Methods:**
```python
is_completed() -> bool
    # True if status == "completed"

get_effective_discipline() -> str
    # Returns discipline override or gara default

# Multi-Set Methods (proxy to SetLifecycleService)
start_next_set() -> Set
    # Start next set in multi-set match

get_current_set() -> Optional[Set]
    # Get current set being played

complete_set(set_number: int, winner_id: int) -> None
    # Complete a set and check if match finished
```

**Usage Examples:**
```python
# Single-rack match
match = Match(
    gara_id=gara.id,
    round_number=1,
    player1_id=10,
    player2_id=20
)

# Multi-set match
match = Match(
    gara_id=gara.id,
    round_number=1,
    player1_id=10,
    player2_id=20,
    is_multi_set=True,
    match_distance=3  # Race to 3 sets
)

# Check completion
if match.is_completed():
    print(f"Winner: {match.winner_id}")
```

---

### Set Model (`set_models.py`)

**Purpose**: Represents a single set within a multi-set match.

**Critical Fields:**
```python
id: int (PK)
match_id: int (FK to match.id, cascade delete)
set_number: int

# Scoring Configuration
distance: int - default 5 (racks to win)
is_race_to: bool

# Current Scores
player1_racks: int - default 0
player2_racks: int - default 0

# Status
status: str(20) - default "pending"
winner_id: int (FK to user.id, nullable)
started_at: datetime
completed_at: datetime

# Multi-Discipline Support
discipline: str(50) - nullable
is_multi_discipline: bool - default False
discipline_rotation: JSON - list of disciplines
discipline_assignment: JSON - rack->discipline mapping
```

**Key Methods:**
```python
can_be_modified() -> bool
    # True if status == "playing"

add_rack_result(winner_id: int, rack_number: int = None, discipline_override: str = None) -> SetRack
    # Add rack result to set

is_completed() -> bool
    # Check if set is finished

get_score_summary() -> Dict[str, Any]
    # Returns current scores and winner

# Multi-Discipline Methods
configure_multi_discipline(disciplines: List[str], mode: str = "rotation") -> None
    # Configure multi-discipline mode

set_discipline_assignment(rack_disciplines: Dict[int, str]) -> None
    # Set specific rack->discipline mapping

get_discipline_for_rack(rack_number: int) -> str
    # Get discipline for specific rack
```

---

### MatchService (`services.py`)

**Purpose**: Business logic and state machine for matches.

**Key Methods:**

```python
@transactional(domain="match")
def create_match(
    gara_id: int,
    round_number: int,
    player1_id: int,
    player2_id: Optional[int] = None,
    is_bye: bool = False
) -> Match:
    """Create a match with pending status."""

# State Machine
@transactional(domain="match")
def to_playing(match_id: int) -> Match:
    """Transition pending → playing"""

def to_completed(match_id: int, closed_by_director: bool = False) -> Match:
    """Transition playing → completed (delegates to MatchStateService)

    Also records PlayerEncounter for anti-rematch logic.
    """

# Trio Match Support
@transactional(domain="match")
def create_trio_match(match_id: int, player3_id: int) -> TrioMatch:
    """Create trio match entity."""
```

**State Machine:**
```
pending ──→ playing ──→ completed
  ↑           ↓
  └───────────┘ (admin reset)
```

---

### RackService (`services.py`)

**Purpose**: Rack-level scoring management.

**Key Methods:**
```python
@transactional(domain="match")
def add_rack_result(
    match_id: int,
    rack_number: int,
    winner_id: int,
    reported_by_id: int,
    *,
    confirmed_by_player: bool = False,
    validated_by_admin: bool = False,
    admin_note: Optional[str] = None,
    bypass_validation: bool = False,
) -> Rack:
    """Add rack, persist break_player_id, update match scores,
    pending → playing. Does not close the match."""

@transactional(domain="match")
def remove_last_rack(match_id: int) -> Optional[Rack]:
    """Delete the last non-deleted rack of the match."""

@transactional(domain="match")
def reset_match_complete(match_id: int) -> None:
    """Remove all racks from match and reset to pending."""
```

---

### TrioMatch Model (`models.py`)

**Purpose**: Represents a 3-player match using round-robin format.

**Lifecycle**: 1:1 with parent `Match` via `Match.trio_match` backref
(`uselist=False`, `cascade="all, delete-orphan"`). Deleting the parent
`Match` automatically removes the associated `TrioMatch` row — prevents
orphan rows after `AdvancedRoundManager.cancel_round` or similar
`db.session.delete(match)` call-sites.

**Critical Fields:**
```python
id: int (PK)
match_id: int (FK to match.id, unique)
player1_id: int (FK to user.id)
player2_id: int (FK to user.id)
player3_id: int (FK to user.id)

# Current matchup (who is playing, who waits)
current_player1_id: int (FK to user.id)
current_player2_id: int (FK to user.id)
waiting_player_id: int (FK to user.id)

# Completion state
is_completed: bool - default False
bonus_applied: bool - default False
winner_id: int (FK to user.id, nullable)
```

**Computed Properties (from TrioRack records):**
```python
@property
def player1_racks(self) -> int
@property
def player2_racks(self) -> int
@property
def player3_racks(self) -> int
@property
def total_racks_played(self) -> int
@property
def current_round(self) -> int
@property
def current_rack_in_round(self) -> int
@property
def last_rack(self) -> Optional[TrioRack]
```

**Key Methods:**
```python
# NOTE: add_rack_win(), remove_last_rack(), reset() moved to TrioScoringService

def get_current_state() -> dict
    # UI state dict (proxy to TrioStateSerializer.serialize)

def confirm_result_by_player(user_id: int) -> dict
    # Player confirms trio result (all 3 needed)

def confirm_result_by_admin() -> dict
    # Admin confirms trio result (bypasses player confirmations)

def handle_forfeit(forfeiting_player_id: int, added_by_id: int = None) -> bool
    # Handle player forfeit

def initialize_matchup() -> None
    # Set up initial matchup (P1 vs P2, P3 waits)

@property
def trio_config(self) -> TrioConfig
    # Get round-robin configuration based on gara distance
```

---

### TrioRack Model (`models.py`)

**Purpose**: Individual rack record for trio matches. Enables undo functionality.

**Critical Fields:**
```python
id: int (PK)
trio_match_id: int (FK to trio_match.id, cascade delete)
rack_number: int
winner_id: int (FK to user.id)

# Matchup snapshot
player1_id: int (FK to user.id)
player2_id: int (FK to user.id)
waiting_player_id: int (FK to user.id)

# Audit
added_by_id: int (FK to user.id)
created_at: datetime

# Soft delete for undo
is_deleted: bool - default False
removed_by_id: int (FK to user.id, nullable)
removed_at: datetime (nullable)
```

**Design Pattern:**
- Follows `Rack` model OO pattern
- Counters are **computed properties** from active records
- Soft delete enables undo without losing history
- Only last rack can be removed (round-robin sequence is fixed)

---

## Common Patterns

### Single-Rack Match Workflow

```python
from models.match.services import MatchService, RackService

# 1. Create match (done by RoundService)
match = MatchService.create_match(
    gara_id=gara.id,
    round_number=1,
    player1_id=10,
    player2_id=20
)

# 2. Add racks as they are played
from models.match.services import add_rack
add_rack(match.id, winner_id=10, added_by_id=director.id)  # Player 1 wins rack
add_rack(match.id, winner_id=20, added_by_id=director.id)  # Player 2 wins rack
# ...

# 3. Race to 5 (distance=5, is_race_to=True): the first to win 5 racks wins.
# Closing the match is a separate step (MatchService.to_completed)
```

### Multi-Set Match Workflow

```python
from models.match.services import MatchService

# 1. The match is created by round creation with is_multi_set=True and
#    match_distance=3 (race to 3 sets)

# 2. Start the first set (distance and mode come from the match, ADR-075)
set1 = MatchService.start_next_set(match.id)

# 3. Add racks to the current set
MatchService.add_rack_to_current_set(match.id, winner_id=10)  # Rack 1
MatchService.add_rack_to_current_set(match.id, winner_id=20)  # Rack 2
# ...

# 4. When the set reaches its distance it closes itself and updates the
#    match score (Set._complete_set → match.complete_set)

# 5. Start the next set if the match is not finished
set2 = MatchService.start_next_set(match.id)
```

---

## Important Notes

### Score Interpretation

**CRITICAL**: `player1_score` and `player2_score` meaning depends on match type:
- **Single-rack match** (`is_multi_set=False`): Scores = racks won
- **Multi-set match** (`is_multi_set=True`): Scores = sets won

### State Transitions

**Match Status:**
- `PENDING`: Match created, no racks yet
- `PLAYING`: At least one rack added
- `CLOSED_UNILATERALLY` (value `"completed"`): closed by the director, a forfeit or a bye
- `CONFIRMED_BY_BOTH` (value `"validated"`): closed by the two players' confirmations

Both closed states mean "played": test them with `MatchStatus.is_finished(...)`.
`Match.is_completed()` is true only for the first.

**Auto-Transitions:**
- `RackService.add_rack_result()`: pending → playing (first rack)

### Anti-Rematch Integration

When `MatchService.to_completed()` is called, it automatically records a `PlayerEncounter` for anti-rematch logic in future rounds.

### Standalone Matches (Match Individuali)

Matches can exist without a gara (`gara_id = NULL`) in two scenarios:
1. **Soft delete with keep_matches**: When a gara/campionato is soft deleted with "Mantieni match" option
2. Casual matches between players are **not** `Match` rows: they live in
   `individual_match` (`models/individual_match/`)

**Handling in Code:**
```python
# Distance value object handles null gara
distance = Distance.from_match(match)  # Works even if match.gara is None
# Uses defaults: racks=5, is_race_to=True

# Check for standalone match
if match.gara_id is None:
    # This is a standalone "Match Individuale"
    # Use match.created_at for date
    # Use match.discipline for discipline
```

---

### Distance VO is mandatory for scoring (ADR-027)

`Match` espone tre campi nullable per override per turno:

| Campo | Default | Significato |
|-------|---------|-------------|
| `match.match_distance` | popolato da round-creation | Single-set: rack per vincere. Multi-set: set per vincere il match |
| `match.is_race_to` | NULL = eredita da gara | Modalità: race-to vs esatto numero |
| `match.is_race_to_sets` | NULL = eredita da gara | Solo multi-set |

Il valore "effettivo" (override + fallback gara) è esposto da:
- `match.effective_distance` → `int`
- `match.effective_is_race_to` → `bool`
- `match.effective_is_race_to_sets` → `bool`
- `match.distance_config` → `Distance` VO (combina tutto)

**Regola dura**: ogni codice che valuta lo scoring (validation, completion
detection, classification) DEVE leggere `match.distance_config` o
`effective_*`. Non leggere `match.gara.distance` / `match.gara.is_race_to`
direttamente: gli override per turno verrebbero persi silenziosamente.

L'unica eccezione autorizzata è dentro le property `effective_*` stesse, che
implementano il fallback al default della gara quando l'override è NULL.
Vedi `docs/adr/ADR-027-round-level-configuration-enforcement.md`.

**Templates must check `match.gara` before accessing:**
```jinja2
{% if match.gara %}
    {{ match.gara.discipline }}
{% else %}
    {{ match.discipline|replace('_', ' ')|title }}
{% endif %}
```

---

## Do Not

- **Do not interpret scores without checking `is_multi_set`** - Scores are racks (single) or sets (multi-set)
- **Do not call `db.session.commit()`** - Use `@transactional` in services
- **Do not access `match.gara` without null check** - Standalone matches have `gara_id=NULL`

---

## Cross-References

- **Competition**: [../competition/CLAUDE.md](../competition/CLAUDE.md)
- **Matchmaking**: [../matchmaking/CLAUDE.md](../matchmaking/CLAUDE.md)
- **Classification**: [../classification/CLAUDE.md](../classification/CLAUDE.md)
- **Root**: [../CLAUDE.md](../CLAUDE.md)

---

## Errori già commessi

Errori capitati davvero in questo dominio, con la strada giusta e il presidio che li tiene fermi.

| Errore | Strada giusta |
|--------|---------------|
| Riscrivere «il turno è chiuso?» con un `all(...)` sulle partite | `turni_chiusi(partite)` (`turni.py`): fino al 25/12/2026 la domanda era scritta in dieci punti, chi contava la X e chi no. Cosa manca ancora per avviare il turno dopo lo dice `competition/pendenze_turno.py` |
| `match.validated_by_admin` | Non esiste su `Match` (vive su `Rack` e `Set`). La validazione del direttore *è* lo stato; per chiudere una partita mai iniziata si passa `to_completed(..., closed_by_director=True)` |
| Dedurre chi ha aperto un triangolo a ogni lettura invece di scriverlo sul rack | `break_player_id` si **persiste** alla creazione (ADR-056). Se domani il direttore cambia la regola di apertura della gara, i triangoli già giocati devono continuare a dire chi li ha aperti: dedurli a valle cambierebbe anche quali risultano *break and run*, cioè un numero nel profilo dei giocatori. Stesso schema dell'ADR-027 |
| Aggiungere un secondo flag `is_break_and_run` accanto a `is_run_out` | Il break and run **si deduce**: è un runout in cui `break_player_id == winner_id` (`Rack.is_break_and_run`). Due flag da tenere allineati a mano sono due flag che prima o poi si contraddicono |
| Dedurre chi apre dal solo vincitore dell'acchito | Sono **due** fatti: «Regole generali pool» 1.2 dice che chi vince l'acchito **sceglie chi** apre, e può mandare al tavolo l'avversario. Per questo `lag_winner_id` e `first_break_player_id` sono due colonne |
| `first_break_player_id` NULL trattato come «apre il primo giocatore» | Dipende dalla regola: con `first_player` sì, con `lag` NULL vuol dire **non si sa ancora** — ed è il segnale che fa comparire le due domande sul tabellone (`breaker_of_first_rack`). Un ripiego lì cancellerebbe la domanda |
