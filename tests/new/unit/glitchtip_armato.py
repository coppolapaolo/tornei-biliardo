"""L'SDK di GlitchTip con le opzioni vere di `create_app`, senza spedire nulla."""

from unittest.mock import patch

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
