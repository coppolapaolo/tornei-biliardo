"""Quanto dura una richiesta e quanta parte ne prende il database.

Il server lo scrive nell'header standard `Server-Timing`, e il browser lo mostra
nella scheda Rete degli strumenti di sviluppo. **Solo all'amministratore**: agli
altri direbbe quanto lavora il server per ogni pagina, che non serve a chi legge
e aiuta chi cerca la pagina più pesante da martellare.

Serve in produzione: il disco di PythonAnywhere è in rete, e le stesse query che
in sviluppo costano un niente lì hanno un prezzo che si può solo misurare.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from time import perf_counter
from typing import Any

from flask import Flask, Response, g, has_app_context
from sqlalchemy import event
from sqlalchemy.engine import Engine

_CHIAVE = "_tempi_di_risposta"


@dataclass
class Tempi:
    """Il cronometro di una richiesta."""

    inizio: float = field(default_factory=perf_counter)
    query: int = 0
    secondi_nel_database: float = 0.0
    query_iniziata: float = 0.0

    def header(self) -> str:
        totale = (perf_counter() - self.inizio) * 1000
        database = self.secondi_nel_database * 1000
        return (
            f'db;dur={database:.1f};desc="{self.query} query", '
            f"totale;dur={totale:.1f}"
        )


def misura_i_tempi(app: Flask) -> None:
    """Accende il cronometro a ogni richiesta. Va chiamata prima di registrare
    gli altri `before_request`, che interrogano anche loro il database."""

    @app.before_request
    def _avvia() -> None:
        setattr(g, _CHIAVE, Tempi())

    @app.after_request
    def _scrivi(response: Response) -> Response:
        tempi = g.pop(_CHIAVE, None)
        if tempi is not None and _legge_l_amministratore():
            response.headers["Server-Timing"] = tempi.header()
        return response


def _legge_l_amministratore() -> bool:
    """Guarda l'utente solo se la richiesta l'ha già caricato: chiederlo a
    `current_user` farebbe una query anche dove non ne serviva nessuna."""
    return bool(getattr(g.get("_login_user"), "is_admin", False))


def _tempi_in_corso() -> Tempi | None:
    return g.get(_CHIAVE) if has_app_context() else None


@event.listens_for(Engine, "before_cursor_execute")
def _query_iniziata(*_args: Any) -> None:
    tempi = _tempi_in_corso()
    if tempi is not None:
        tempi.query_iniziata = perf_counter()


@event.listens_for(Engine, "after_cursor_execute")
def _query_finita(*_args: Any) -> None:
    tempi = _tempi_in_corso()
    if tempi is not None:
        tempi.query += 1
        tempi.secondi_nel_database += perf_counter() - tempi.query_iniziata
