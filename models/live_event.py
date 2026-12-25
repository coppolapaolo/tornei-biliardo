"""Un evento live: ciò che una pagina aperta deve sapere entro pochi secondi.

Rack segnato, partita chiusa, turno nuovo, XP guadagnati: la pagina che sta
guardando la gara, o il tabellone della partita, li chiede al server ogni tre
secondi (`routes/sse.py`). Fra un poll e l'altro l'evento deve stare da qualche
parte, e quel posto deve essere **condiviso fra i worker**: in produzione sono
tre processi uWSGI con tre memorie separate, e un dizionario Python — com'era
fino a settembre 2026 — faceva arrivare un evento su tre. Vedi ADR-057.

La riga vive un minuto (`MAX_EVENT_AGE`) e poi viene cancellata
dalla pulizia che gira a ogni emit: la tabella contiene sempre e solo l'ultimo
minuto di attività.

`sqlite_autoincrement` non è un dettaglio: il cursore del client è l'`id`
dell'ultimo evento visto, e con il rowid semplice SQLite riusa il numero della
riga più alta appena cancellata — un cursore fermo lì non vedrebbe più nulla.
Con AUTOINCREMENT gli id crescono e basta.

Chi emette:

* i servizi, e il bridge degli eventi di dominio (`routes/sse_bridge.py`),
  dentro `@transactional`: la riga viaggia con la transazione del servizio, e
  `emit_event` non committa;
* le route, dopo che il servizio ha già committato: lì `emit_event` committa
  da solo, altrimenti il teardown della richiesta butterebbe via la riga.
"""

from __future__ import annotations

import json
import time
from enum import Enum
from typing import List

from sqlalchemy import func

from models.base import BaseModel, db
from models.transaction.manager import transaction_manager


class EventScope(Enum):
    """A chi è rivolto un evento: la pagina che lo aspetta lo chiede per scope."""

    TRIO = "trio"
    GARA = "gara"
    USER = "user"
    INDIVIDUAL_MATCH = "individual_match"
    MATCH = "match"  # partita di gara


_SCOPES = {scope.value for scope in EventScope}

#: Quanto vive un evento, in secondi. È anche il tempo massimo che una scheda
#: può restare nascosta senza perdere niente: il client lo riceve come
#: `retention` e oltre quel limite ricarica.
MAX_EVENT_AGE = 60

#: La pulizia è ammortizzata: una DELETE ogni SWEEP_INTERVAL secondi, per
#: processo, non una per rack. La tabella tiene comunque solo l'ultimo minuto.
SWEEP_INTERVAL = 30.0
_last_sweep: float = 0.0


class LiveEvent(BaseModel):
    __tablename__ = "live_event"
    __table_args__ = (
        # Le tre colonne del poll, nell'ordine in cui le filtra:
        # «gli eventi di questa gara con id oltre il cursore».
        db.Index("ix_live_event_scope", "scope", "scope_id", "id"),
        {"sqlite_autoincrement": True},
    )

    id = db.Column(db.Integer, primary_key=True)
    #: Uno dei valori di `EventScope` (gara, match, user, ...).
    scope = db.Column(db.String(32), nullable=False)
    scope_id = db.Column(db.Integer, nullable=False)
    event_type = db.Column(db.String(64), nullable=False)
    #: JSON, così com'è arrivato a `emit_event`.
    payload = db.Column(db.Text, nullable=False)
    #: `time.time()` all'emit: serve alla pulizia, non al cursore.
    ts = db.Column(db.Float, nullable=False)

    def __repr__(self) -> str:
        return f"<LiveEvent {self.id} {self.scope}:{self.scope_id} {self.event_type}>"


def _maybe_sweep(now: float) -> None:
    """Cancella gli eventi più vecchi di MAX_EVENT_AGE, al più ogni SWEEP_INTERVAL.

    Gira dentro `emit_event`, cioè da chi sta già scrivendo: il poll resta
    una lettura pura e non compete mai per il lock di scrittura di SQLite.
    """
    global _last_sweep
    if now - _last_sweep < SWEEP_INTERVAL:
        return
    _last_sweep = now
    LiveEvent.query.filter(LiveEvent.ts < now - MAX_EVENT_AGE).delete(
        synchronize_session=False
    )


# ═══════════════════════════════════════════════════════════════════════════
# Emit
# ═══════════════════════════════════════════════════════════════════════════


def emit_event(scope: EventScope, scope_id: int, event_type: str, data: dict) -> None:
    """Registra un evento per chi sta facendo il poll su (scope, scope_id).

    Dentro una transazione gestita (`@transactional`) la riga si committa con
    il resto; fuori — le route che emettono dopo il servizio — si committa
    qui, subito.
    """
    scope_key = scope.value if isinstance(scope, EventScope) else scope
    if scope_key not in _SCOPES:
        raise ValueError(
            f"Invalid scope: {scope_key}. Must be one of: {sorted(_SCOPES)}"
        )

    now = time.time()
    db.session.add(
        LiveEvent(
            scope=scope_key,
            scope_id=scope_id,
            event_type=event_type,
            payload=json.dumps(data),
            ts=now,
        )
    )
    _maybe_sweep(now)

    if transaction_manager.current_transaction is None:
        db.session.commit()


def emit_trio_event(trio_id: int, event_type: str, data: dict) -> None:
    """Partita a tre: rack_added, rack_removed, forfeit, result_confirmed."""
    emit_event(EventScope.TRIO, trio_id, event_type, data)


def emit_gara_event(gara_id: int, event_type: str, data: dict) -> None:
    """Gara: match_completed, match_updated, round_started, inscription_added,
    gara_completed."""
    emit_event(EventScope.GARA, gara_id, event_type, data)


def emit_user_event(user_id: int, event_type: str, data: dict) -> None:
    """Utente: notification, xp_gained, level_up, achievement,
    my_match_completed, match_table_changed."""
    emit_event(EventScope.USER, user_id, event_type, data)


def emit_individual_match_event(match_id: int, event_type: str, data: dict) -> None:
    """Sfida individuale: match_started, rack_updated, result_confirmed,
    match_completed, e i comandi del referto TPA."""
    emit_event(EventScope.INDIVIDUAL_MATCH, match_id, event_type, data)


def emit_match_event(match_id: int, event_type: str, data: dict) -> None:
    """Partita di gara: rack_added, rack_removed, forfeit, result_confirmed,
    table_assigned, table_removed, table_swapped."""
    emit_event(EventScope.MATCH, match_id, event_type, data)


# ═══════════════════════════════════════════════════════════════════════════
# Lettura
# ═══════════════════════════════════════════════════════════════════════════


def current_cursor() -> int:
    """L'id più alto scritto finora: il punto di partenza di un client nuovo."""
    return db.session.query(func.max(LiveEvent.id)).scalar() or 0


def events_since(scope: EventScope, scope_id: int, since_id: int) -> List[dict]:
    """Gli eventi di (scope, scope_id) con id oltre `since_id`, in ordine."""
    rows = (
        LiveEvent.query.filter(
            LiveEvent.scope == scope.value,
            LiveEvent.scope_id == scope_id,
            LiveEvent.id > since_id,
        )
        .order_by(LiveEvent.id)
        .all()
    )
    return [
        {
            "id": row.id,
            "type": row.event_type,
            "data": json.loads(row.payload),
            "timestamp": row.ts,
        }
        for row in rows
    ]


def events_after_ts(scope: EventScope, scope_id: int, since_ts: float) -> List[dict]:
    """Il vecchio criterio, per le pagine rimaste aperte col vecchio client.

    Fino a settembre 2026 `since` era un timestamp e il client teneva come
    cursore il `timestamp` della risposta. Una pagina aperta prima del deploy
    continua a mandarlo — e non riceve né il cursore nuovo né il `retention`,
    quindi non ricaricherebbe mai da sola. Per lei vale il criterio di prima,
    con i suoi difetti: sparisce col primo ricaricamento.
    """
    rows = (
        LiveEvent.query.filter(
            LiveEvent.scope == scope.value,
            LiveEvent.scope_id == scope_id,
            LiveEvent.ts > since_ts,
        )
        .order_by(LiveEvent.id)
        .all()
    )
    return [
        {
            "id": row.id,
            "type": row.event_type,
            "data": json.loads(row.payload),
            "timestamp": row.ts,
        }
        for row in rows
    ]
