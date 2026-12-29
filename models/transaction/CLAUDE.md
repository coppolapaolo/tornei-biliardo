# Transaction Domain

## Purpose

Advanced transaction management infrastructure ensuring data consistency across domain operations.

**Core Responsibilities:**
- `@transactional` decorator for automatic commit/rollback
- Nested transaction support with savepoints
- `@read_only`, which opens no transaction and saves nothing
- Domain service base class
- Transaction metrics and monitoring

---

## Quick Reference

```python
from models.transaction.manager import transactional, read_only

# Basic usage - auto commit on success, rollback on exception.
# `transactional` is a decorator factory: always call it, `@transactional()`
@transactional()
def create_something():
    entity = MyEntity(name="test")
    db.session.add(entity)
    return entity  # Commit happens automatically

# With domain tracking
@transactional(domain="competition")
def update_gara(gara_id: int):
    gara = db.session.get(Gara, gara_id)
    gara.status = GaraStatus.PLAYING.value
    return gara

# A pure read: no transaction, no commit
@read_only()
def get_statistics():
    return db.session.query(Match).filter(Match.status.in_(MatchStatus.finished_values())).count()

# Serializable isolation (for critical operations)
from models.transaction.manager import serializable

@serializable(domain="match")
def complete_match_atomically(match_id: int):
    # Runs with SERIALIZABLE isolation level
    pass
```

---

## Decorators

### @transactional
Main decorator for write operations.

```python
@transactional(
    isolation_level=None,  # Optional: TransactionIsolationLevel
    domain=None            # Track domain access
)
```

**Behavior:**
- Opens transaction (or savepoint if nested)
- Commits on successful return
- Rolls back on exception
- Supports nested calls via savepoints

### @read_only
Marks a function that only reads. It opens no transaction and does **not**
commit: a commit expires every loaded object, and the page reads them all again.
Whatever such a function wrote would be lost, so leaving changes behind raises
`RuntimeError`. A `@transactional` called from inside it is the outermost one,
and saves as usual.

```python
@read_only(domain="classification")
def get_rankings():
    return Classification.query.all()
```

### La lettura unica delle pagine
A GET request reads inside one transaction, opened after the other
`before_request` hooks (`lettura_unica.py`, ADR-106). There is nothing to do in
a route: the read is closed before `@transactional` takes its turn and before
any other write. Never write `BEGIN` by hand in a page.

### @serializable
Shorthand for SERIALIZABLE isolation level.

```python
@serializable(domain="match")
def critical_update():
    pass
```

---

## Domain Services (plain classes)

> **Nota (2026-06):** la base `DomainService` (con `_track_domain_access`/
> `_execute_with_tracking`) è stata **rimossa**: alimentava solo le metriche di
> tracking del manager, che non hanno consumatori in produzione (cfr. F1.3/F1.4
> del technical-debt review). I servizi sono ora classi semplici; il tracking di
> dominio si dichiara col solo argomento `domain=` del decoratore.

```python
from models.transaction.manager import transactional

class GaraService:
    @transactional(domain="competition")
    def create_gara(self, **kwargs):
        gara = Gara(**kwargs)
        db.session.add(gara)
        return gara
```

---

## Nested Transactions

Nested `@transactional` calls use savepoints, and **only the outermost
decorator saves** (ADR-061, 2026-09-13):

```python
@transactional(domain="match")
def outer_operation():
    # Opens transaction
    create_match()  # Uses savepoint
    try:
        update_scores()  # Uses savepoint
    except ValueError:
        pass  # only update_scores' work is undone; create_match's stays
    # All committed together, here and nowhere else

@transactional(domain="match")
def create_match():
    # Creates savepoint, not new transaction
    pass
```

Le regole, verificate sul database da `tests/new/unit/test_transazioni_annidate.py`:

- **l'esterna fallisce** dopo l'interna: si annulla tutto, interna compresa;
- **l'interna fallisce** e l'esterna cattura e prosegue: si annulla solo il
  savepoint dell'interna, il lavoro dell'esterna fatto prima resta.

Fino al 2026-09-13 era il contrario in entrambi i casi. Il ramo annidato
chiudeva il savepoint con `db.session.commit()` e lo annullava con
`db.session.rollback()`, che da SQLAlchemy 1.4 agiscono sulla transazione **più
esterna**.

C'è poi un difetto del driver `sqlite3`: apre la transazione solo davanti a una
scrittura, quindi se la sessione ha soltanto letto un `SAVEPOINT` è il primo
comando, e il suo `RELEASE` vale un commit. Dentro un `@transactional` non
capita — il decoratore più esterno apre subito il proprio savepoint, perché con
SQLAlchemy 2.0 `db.session.is_active` è vero anche senza transazione — ma
capita a un savepoint scritto a mano fuori da un decoratore. Per questo prima
del savepoint si apre la transazione (`_prendi_il_turno_di_scrittura`).

**Un savepoint scritto a mano** — lo schema di ADR-025, per tradurre un
`IntegrityError` — si apre con `with savepoint():` da
`models.transaction.manager`, **mai** con `db.session.begin_nested()` nudo: per
la stessa ragione, dopo sole letture il suo `RELEASE` sarebbe un commit.
Presidio statico e di comportamento in `tests/new/unit/test_savepoint_a_mano.py`.

```python
from models.transaction.manager import savepoint, transactional

@transactional(domain="user")
def grant(...):
    db.session.add(grant)
    try:
        with savepoint():
            db.session.flush()
    except IntegrityError as exc:
        raise ConflictError("L'utente ha già questo ruolo") from exc
```

---

## Scritture contemporanee

SQLite ha un solo scrittore per volta, per tutta l'app. Il `@transactional` più
esterno prende il turno **all'inizio** (`BEGIN IMMEDIATE`, ADR-106): chi arriva
secondo aspetta fino a `SQLITE_BUSY_TIMEOUT_MS`, poi riceve un
`DatabaseBusyError` (503, «Riprova fra un momento»). Ne discendono tre regole:

- **dentro `@transactional` niente rete e niente lavori lunghi**: finché dura,
  nessun altro può salvare. Prima si chiede fuori, poi si scrive l'esito
  (`FeedbackService.spedisci`);
- **una pagina che di solito non scrive legge prima**, e apre la transazione
  solo se c'è qualcosa da scrivere (`ProposalService.expire_old_proposals`).
  Le letture pure stanno senza decoratore o con `@read_only`, che non prende il
  turno;
- **avuto il turno, gli oggetti già caricati si rileggono**, tranne quelli con
  modifiche in sospeso. Un valore copiato in una variabile *prima* di chiamare
  il servizio resta vecchio: al servizio si passano gli id, non i conti fatti.

Presidio, con connessioni vere su file:
`tests/new/unit/test_scritture_contemporanee.py`.

---

## Isolation Levels

```python
from models.transaction.manager import TransactionIsolationLevel

# Available levels (PostgreSQL only, ignored on SQLite)
TransactionIsolationLevel.READ_UNCOMMITTED
TransactionIsolationLevel.READ_COMMITTED
TransactionIsolationLevel.REPEATABLE_READ
TransactionIsolationLevel.SERIALIZABLE
```

---

## Import Pattern

Always import from `models.transaction.manager` — through `models.base` the import cycle can hand you the wrong decorator (ADR-012):

```python
# ✅ CORRECT
from models.transaction.manager import transactional

# ❌ WRONG - may cause circular import issues
from models.base import transactional
```

See `docs/adr/ADR-012-transactional-circular-import-fix.md` for details.

---

## Do Not

- **Do not call `db.session.commit()` manually** - `@transactional` handles it
- **Do not call `db.session.rollback()` manually** - Exception triggers automatic rollback
- **Do not import from `models.base`** - Import from `models.transaction.manager`
- **Do not use isolation levels on SQLite** - They're ignored (SQLite limitation)
- **Do not forget decorator on write methods** - Data won't persist without `@transactional`
- **Do not count on an inner `@transactional` to save** - only the outermost one commits (ADR-061)

---

## Facade/Wrapper Pattern

A facade that only delegates does not need its own `@transactional`: the inner
service already has one. Adding it is no longer harmful (ADR-061): the inner
call becomes a savepoint and the facade commits. Decorate the facade when it
**composes** several writes that must succeed or fail together.

```python
class FacadeService:
    @transactional()  # composes two writes: both or neither
    def wrapper_method(self, match_id: int):
        InnerService.actual_method(match_id)   # savepoint
        OtherService.follow_up(match_id)       # savepoint

class InnerService:
    @transactional()
    def actual_method(self, match_id: int):
        # ... actual logic
        pass
```

**Storia**: fino al 2026-09-13 questa sezione vietava il doppio decoratore
perché «su SQLite i savepoint annidati annullano in silenzio». Il sintomo era
vero, la causa era il gestore: vedi «Nested Transactions» sopra e ADR-061.

---

## Debugging

If data changes in memory but doesn't persist:

```python
# Check if decorator is actually applied
from models.competition.state_service import StateService
func = StateService.some_method
print(f'Has __wrapped__: {hasattr(func, "__wrapped__")}')  # False = no decorator!

# Verify correct import
from models.transaction.manager import transactional as manager_t
from models.base import transactional as base_t
print(f'Same object: {manager_t is base_t}')  # False = circular import issue!
```

---

## Cross-References

- **All Domains**: Use `@transactional` for write operations
- **ADR-012**: `docs/adr/ADR-012-transactional-circular-import-fix.md`

---

## Errori già commessi

Errori capitati davvero in questo dominio, con la strada giusta e il presidio che li tiene fermi.

| Errore | Strada giusta |
|--------|---------------|
| Contare su un `@transactional` interno per salvare, o temere di annidarne due | Dal 2026-09-13 l'annidamento è sicuro e **il salvataggio lo fa solo il più esterno**: l'interno apre e chiude un savepoint. Se l'esterno fallisce si annulla anche l'interno; se fallisce l'interno e l'esterno cattura e prosegue, si perde solo il lavoro dell'interno. Prima era il contrario in entrambi i casi — una gara scritta a metà, o il risultato di una partita perso perché un handler dell'EventBus era fallito (ADR-061, presidio `test_transazioni_annidate.py`) |
| `with db.session.begin_nested():` scritto a mano (schema ADR-025) | `with savepoint():` da `models.transaction.manager`. Fuori da un `@transactional`, dopo sole letture, il driver `sqlite3` non ha ancora aperto la transazione: il `SAVEPOINT` la apre lui e il suo `RELEASE` vale un commit, quindi un annullamento successivo non trova più niente. `savepoint()` emette prima il `BEGIN` (ADR-061, presidio statico in `test_savepoint_a_mano.py`) |
