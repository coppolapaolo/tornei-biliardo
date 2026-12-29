"""Una pagina legge tutto in una transazione sola.

Fuori da una transazione, ogni SELECT di SQLite prende i blocchi del file,
ricontrolla che nessuno l'abbia cambiato e li lascia. Sul server di produzione
sono 1,9 millisecondi per query contro 0,002 (misura del 2026-12-29): la
dashboard, che ne fa un centinaio, ci perdeva due decimi di secondo.

Vale solo per chi apre una pagina, e finisce prima di qualsiasi scrittura: chi
chiede di scrivere tenendo già un blocco di lettura viene rifiutato subito da
SQLite (ADR-106). Perciò la chiude il gestore delle transazioni quando prende
il turno, e per le scritture fatte senza di lui la chiude `_prima_di_un_comando`.
Chiusa mentre la pagina si compone, non si riapre: il resto della richiesta
legge una query alla volta.
"""

from __future__ import annotations

from typing import Any

from flask import Flask, request
from sqlalchemy import event
from sqlalchemy.engine import Connection, Engine

from ..base import db

_CHIAVE = "lettura_unica"
_COMANDI_CHE_LEGGONO = ("SELECT", "WITH", "PRAGMA", "EXPLAIN")


def leggi_le_pagine_in_una_transazione(app: Flask) -> None:
    """Va chiamata prima di registrare gli altri `before_request`: leggono anche
    loro, e nei controlli degli aggiornamenti in diretta sono quasi tutto il
    lavoro."""
    app.before_request(leggi_in_una_transazione)

    @app.teardown_request
    def _chiudi(_errore: BaseException | None) -> None:
        # Di norma ci pensa la sessione, che muore con la richiesta. Non però
        # quando il contesto dell'app è di chi chiama, come nei test.
        if not db.session.registry.has():
            return
        # `is_active` è falso dopo un errore non ancora annullato: lì la
        # connessione non si può chiedere, e la chiude la sessione.
        sessione = db.session()
        if sessione.in_transaction() and sessione.is_active:
            chiudi_lettura(sessione.connection())


def leggi_in_una_transazione() -> None:
    """Se la richiesta apre una pagina, da qui legge in una transazione sola.

    Richiamarla è innocuo, e serve dopo i `before_request` che ogni tanto
    scrivono: scrivendo hanno chiuso quella aperta all'inizio.
    """
    if request.method in ("GET", "HEAD") and request.endpoint != "static":
        apri_lettura(db.session.connection())


def apri_lettura(connessione: Connection) -> None:
    """Apre la transazione, se è SQLite e non ce n'è già una."""
    if connessione.dialect.name != "sqlite" or _transazione_aperta(connessione):
        return
    connessione.exec_driver_sql("BEGIN")
    connessione.info[_CHIAVE] = True


def chiudi_lettura(connessione: Connection) -> None:
    """Lascia i blocchi di lettura. Non tocca una transazione che scrive, né ciò
    che la sessione ha in memoria."""
    if connessione.info.pop(_CHIAVE, False):
        dbapi = connessione.connection.dbapi_connection
        assert dbapi is not None
        dbapi.commit()


def lettura_aperta(connessione: Connection) -> bool:
    return bool(connessione.info.get(_CHIAVE, False))


def _transazione_aperta(connessione: Connection) -> bool:
    dbapi = connessione.connection.dbapi_connection
    return bool(getattr(dbapi, "in_transaction", False))


@event.listens_for(Engine, "before_cursor_execute")
def _prima_di_un_comando(
    connessione: Connection, _cursore: Any, comando: str, *_altro: Any
) -> None:
    if lettura_aperta(connessione) and not comando.lstrip().upper().startswith(
        _COMANDI_CHE_LEGGONO
    ):
        chiudi_lettura(connessione)


@event.listens_for(Engine, "commit")
@event.listens_for(Engine, "rollback")
def _transazione_finita(connessione: Connection) -> None:
    """L'ha chiusa la sessione: la prossima sulla stessa connessione non è una
    lettura, e non va scambiata per tale."""
    connessione.info.pop(_CHIAVE, None)
