# Location Domain

## Purpose

Venue management and player availability tracking for match coordination.

**Core Responsibilities:**
- Billiard hall registry with facility details
- Player availability per venue
- Location-based player discovery
- Venue manager assignments

---

## Quick Reference

```python
from models.location.models import BilliardHall, UserLocationAvailability, DayOfWeek
from models.location.services import LocationService

# Create venue
venue = BilliardHall(
    name="Sala Biliardo Roma",
    address="Via Roma 123",
    city="Roma",
    number_of_tables=8,
    hourly_rate=15.00
)

# Set player availability
LocationService.set_user_availability(
    user_id=player.id,
    billiard_hall_id=venue.id,
    available_days=[DayOfWeek.MONDAY, DayOfWeek.WEDNESDAY, DayOfWeek.FRIDAY],
    preferred_time_start="18:00",   # "%H:%M"
    preferred_time_end="22:00",
    is_available=True
)

# Find players available at venue at a given time
players = LocationService.find_available_players(
    billiard_hall_id=venue.id,
    proposed_datetime=datetime(2026, 10, 14, 19, 0),
)
```

---

## Models

### BilliardHall
Venue with facility and contact information.

**Key Fields:**
- `name`, `address`, `city`, `postal_code`, `country`
- `phone`, `email`, `website`
- `number_of_tables`, `table_names` (JSON), `table_types` (JSON)
- `business_hours` (free text), `hourly_rate`, `currency`
- `is_active`, `verified`, `added_by_id`
- `latitude`, `longitude` (for mapping)

### UserLocationAvailability
Player availability at a specific venue.

**Key Fields:**
- `user_id`, `billiard_hall_id`
- `is_available`
- `available_days` (JSON list of DayOfWeek values)
- `preferred_time_start`, `preferred_time_end`
- `notify_on_proposals`, `notify_on_cancellations`, `advance_notice_hours`, `max_distance_km`

### DayOfWeek (Enum)
`MONDAY=1` through `SUNDAY=7`

---

## Services

### LocationService
- `create_billiard_hall(...)` - Create venue
- `set_user_availability(...)` - Set/update player availability
- `find_available_players(billiard_hall_id, proposed_datetime)` - Find opponents
- `get_user_locations(user_id)` - All venues for user

### `sale.py`
- `trova_o_aggiungi(nome, citta, tavoli, autore_id)` - The venue written in a gara form, added if missing

### `gestione.py`
- `chiedi_gestione(user_id, venue_id, motivo)` - Takes a venue with no manager at once, or asks its manager
- `rispondi(request_id, chi, accetta)`, `togli_gestore(venue_id, chi)`, `gestore_di(venue_id)`

### `unione.py` (ADR-130)
- `usi_della_sala(sala)` - What depends on a venue, by kind
- `unisci(doppione_id, resta_id, chi)` - Moves everything to the venue that stays, then removes the duplicate
- `cancella(sala_id, chi)` - Removes a venue nothing depends on

### `scheda.py`
- `modifica_tracciata(sala, autore)` - Context manager: what the block changes on the venue page goes to its history

`get_available_players_at_venue` lives on
`AvailabilityService` (`models/individual_match/availability_service.py`).

---

## Do Not

- **Do not store JSON manually** - Use model methods for `table_names`, `table_types`; read `servizi`, `numeri_tavoli`, `foto`, `orari`, never `get_amenities()` in a page
- **Do not write a venue column directly** - Go through `LocationService.update_billiard_hall(..., autore=...)`, or the change leaves no trace
- **Do not query without venue context** - Always scope availability to venue
- **Do not call `db.session.commit()`** - Services use `@transactional`
- **Do not filter venues by hand** - `sale.py` (ADR-102) decides which venues can be chosen (`sale_attive`, `elenco_per_i_moduli`), which show among the nearby ones (`fra_le_vicine`) and which venue a text means (`trova_sala`: a venue is a name plus a city)

---

## Cross-References

- **Individual Match**: [../individual_match/CLAUDE.md](../individual_match/CLAUDE.md) - Location-based proposals
- **User**: [../user/](../user/) - VenueManagement for venue managers
- **Campionato**: [../campionato/](../campionato/) - `default_venue_id`
