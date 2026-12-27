# User Domain

## Purpose

Central entity of the platform, referenced by ALL other domains.

**Core Responsibilities:**
- User authentication and password management
- Role-based access control (Admin, Director, Player)
- Director promotion workflow with request system
- Venue manager assignment and permissions
- Soft delete with PII anonymization (GDPR)
- Encrypted personal data (email, phone)

---

## Quick Reference

```python
from models.user import User, DirectorRequest, VenueManagement
from models.user.models import DirectorAssignment
from models.user.services import UserService
from models.user.permission_service import UserPermissionService
from models.user.venue_manager_service import VenueManagerService
from models.user.permissions import PermissionChecker
from models.user.role_enum import UserRole

# Create user
user = UserService.create_user(
    username="mario", email="mario@example.com",
    password="secure123", role=UserRole.PLAYER.value
)

# Check role
if user.is_admin: ...
elif user.is_director: ...
elif user.is_player: ...

# Check permissions
if user.can_manage_campionato(campionato_id): ...
if puo_gestire_gara(user, gara_id): ...  # models/competition/direzione.py

# Director promotion workflow
request = UserPermissionService.create_director_request(user.id)
UserPermissionService.process_director_request(
    request_id=request.id, admin_user=admin, approve=True
)

# Soft delete with anonymization (inside a @transactional service)
user.anonymize()
# username → "deleted-{id}-{date}", email/phone → None
```

---

## Key Models

### User
**Key Fields:** `username`, `email` (encrypted), `password_hash`, `role`, `phone` (encrypted), `elo_rating`, `deleted_at`

**Role Properties:** `is_admin`, `is_director`, `is_player`, `is_venue_manager`, `is_active`

**Permission Methods:**
- `can_manage_campionato(campionato_id)` - Admin or assigned director

**Key Methods:**
- `set_password(password)`, `check_password(password)`
- `anonymize()` - Soft delete with PII removal

### DirectorAssignment
Generic director assignment to campionato or gara.

**Composite PK:** `(user_id, entity_type, entity_id)` where `entity_type` is "campionato" or "gara"

### DirectorRequest
Director promotion request with admin approval.

**Key Fields:** `user_id`, `status` (pending/approved/rejected), `processed_by_id`

**Methods:** `approve(admin)`, `reject(admin, notes)`

### VenueManagement
Venue manager assignment.

**Key Fields:** `user_id`, `venue_id`, `assigned_by_id`, `is_active`

---

## Services

### UserService (Facade)
- `create_user(...)`, `update_user(...)`, `change_password(...)`
- `promote_to_director(...)`, `soft_delete_user(...)`

### UserPermissionService
- `create_director_request(user_id)` - Emits `DirectorRequestCreatedEvent`
- `process_director_request(...)` - Approve/reject
- `get_pending_director_requests()`

### VenueManagerService
- `create_venue_manager_request(...)`, `process_venue_manager_request(...)`

### PermissionChecker
Permissions that need only the role and the assignments: `can_manage_campionato`,
`can_create_standalone_gara`. Chi può creare un campionato lo dice
`puo_creare_un_campionato` (`models/organizzatore/prima_gara.py`). Whoever manages a gara or
the score of a match is asked to those domains: `puo_gestire_gara`
(`models/competition/direzione.py`), `puo_gestire_punteggio`
(`models/match/permessi.py`).

Route decorators live in `models/user/role_decorators.py` (`RoleRequirement`) and are
re-exported by `utils` (`utils/permissions.py`):
```python
from utils import admin_required, gara_manager_required

@admin_required          # admin-only route
@gara_manager_required   # whoever can manage the gara in the URL
```

---

## Do Not

- **Do not hard-delete User records** - Use `user.anonymize()` to preserve foreign key relationships
- **Do not set role via properties** - `user.is_admin = True` fails; use `user.role = UserRole.ADMIN.value`
- **Do not query encrypted fields directly** - `EncryptedString` handles encryption/decryption
- **Do not forget soft delete filter** - `User.query.all()` auto-excludes deleted; use `.execution_options(include_deleted=True)` to include
- **Do not call `db.session.commit()`** - Services use `@transactional`
- **Do not skip permission checks** - Always verify `can_manage_*` before allowing operations

---

## Role Hierarchy

- **Admin**: Manage ALL campionati, gare, venues
- **Director**: Manage ASSIGNED campionati/gare only
- **Player**: Inscribe to competitions, propose matches, request promotions

---

## Che cosa non sta qui

`models/user` non importa gare, partite, classifiche né sfide (ADR-098, presidio
`test_confini_dei_moduli.py`):

- l'unione di due account, il riscatto di un non registrato e l'eliminazione di
  un account stanno in `models/identita/` (`UserMergeService`, `ClaimService`,
  `EliminazioneService`). Qui restano le richieste (`ClaimRequest`), i loro
  avvisi (`avvisi_riscatto.py`) e l'attivazione dall'email;
- le statistiche, i runout e le voci nascoste del profilo stanno in
  `models/player/` (`PlayerStatsService`, `PlayerVisibilityService`);
- chi vuole sapere che qualcuno è diventato direttore ascolta
  `DirectorPromotedEvent`.

---

## Cross-References

- **Competition Domain**: Inscription, director assignments
- **Notification Domain**: User notifications
- **Events Domain**: `DirectorRequestCreatedEvent` (see `models/events/user_events.py`)

---

## Errori già commessi

Errori capitati davvero in questo dominio, con la strada giusta e il presidio che li tiene fermi.

| Errore | Strada giusta |
|--------|---------------|
| Chiudere le righe di `user_session` per «buttare fuori» qualcuno | `user_session` è **analitica**: misura le permanenze, non autentica. Il cookie non la consulta, quindi chiuderne le righe cambia le statistiche e lascia l'intruso dov'è (ADR-055) |
