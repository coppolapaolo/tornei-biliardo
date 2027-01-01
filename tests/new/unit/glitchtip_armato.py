"""L'SDK di GlitchTip con le opzioni vere di `create_app`, senza spedire nulla."""

from contextlib import contextmanager
from unittest.mock import patch

import sentry_sdk
from sentry_sdk.transport import Transport

from app import create_app
from config import config as config_map


class Registratore(Transport):
    """Trasporto che tiene le buste invece di spedirle."""

    def __init__(self, options=None):
        super().__init__(options)
        self.buste = []

    def capture_envelope(self, envelope):
        self.buste.append(envelope)

    @property
    def eventi(self) -> list[dict]:
        """Gli errori spediti, come li riceverebbe GlitchTip."""
        return [
            item.payload.json
            for busta in self.buste
            for item in busta.items
            if item.type == "event"
        ]


def opzioni_sentry() -> dict:
    """I kwargs con cui `create_app` chiama `sentry_sdk.init`, con DSN finto.

    Il DSN si inietta sovrascrivendo `environment_settings()`, non l'attributo
    di classe: `create_app` rilegge l'ambiente dopo `from_object`, quindi un
    attributo scritto a mano verrebbe rimpiazzato.
    """
    testing = config_map["testing"]
    con_dsn = dict(
        testing.environment_settings(),
        GLITCHTIP_DSN="https://fake@glitchtip.example/1",
    )

    with patch.object(
        testing, "environment_settings", classmethod(lambda cls: dict(con_dsn))
    ):
        with patch("sentry_sdk.init") as mock_init:
            create_app("testing")

    assert mock_init.call_count == 1
    return mock_init.call_args.kwargs


@contextmanager
def sdk_armato():
    """L'SDK acceso come in produzione; all'uscita le buste sono tutte lì.

    Il client è globale per processo: si rimette quello di prima, altrimenti
    gli altri test del worker girerebbero con questo.
    """
    registratore = Registratore()
    opzioni = opzioni_sentry()
    scope_globale = sentry_sdk.get_global_scope()
    client_prima = scope_globale.client
    sentry_sdk.init(**dict(opzioni, transport=registratore))
    try:
        yield registratore
        sentry_sdk.get_client().close()
    finally:
        scope_globale.set_client(client_prima)
