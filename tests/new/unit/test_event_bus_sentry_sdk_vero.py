"""L'errore di un handler arriva a GlitchTip con il suo contesto, SDK vero.

I test di `test_event_system.py` sostituiscono `sentry_sdk` con un
`MagicMock`: passano con qualunque nome di funzione, anche con uno che l'SDK
non ha più. `push_scope` era deprecato in sentry-sdk 2 ed è sparito con la 3:
il giorno dell'aggiornamento `_capture_handler_exception` lo chiamerebbe, lo
`except` lo trasformerebbe in un warning nel log e GlitchTip non vedrebbe più
nessun errore degli handler — senza che un test diventi rosso.

Qui l'SDK è quello installato, con un trasporto che tiene le buste invece di
spedirle, e ogni `DeprecationWarning` è un errore.
"""

import warnings

import pytest

from models.events.base import EventBus
from models.events.user_events import DirectorRequestCreatedEvent
from tests.new.unit.glitchtip_armato import sdk_armato


@pytest.fixture(autouse=True)
def preserve_handlers():
    originali = {k: list(v) for k, v in EventBus._handlers.items()}
    yield
    EventBus._handlers = originali


def _handler_che_fallisce(event):
    raise RuntimeError("boom")


def test_l_errore_dell_handler_arriva_una_volta_con_il_contesto():
    """Una volta sola: il bus scrive l'errore anche nel log, e senza
    `ignore_logger_for_events` ogni guasto conterebbe più volte sulla quota."""
    EventBus._handlers = {}
    EventBus.register_handler(DirectorRequestCreatedEvent, _handler_che_fallisce)
    evento = DirectorRequestCreatedEvent(
        request_id=1, user_id=123, username="testuser", admin_user_ids=[1]
    )

    with sdk_armato() as registratore, warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        EventBus.publish(evento)

    [spedito] = registratore.eventi
    extra = spedito["extra"]
    assert extra["event_type"] == "user.director_request_created"
    assert extra["event_id"] == evento.event_id
    assert extra["handler_name"].endswith("_handler_che_fallisce")
    assert extra["event_domain"] == "user"
