"""Il database in memoria dei test: riportarlo a vuoto, fotografarlo, rimetterlo.

I test girano su un SQLite in memoria tenuto aperto da una connessione sola
(`StaticPool`). Rifare le tabelle prima di ogni test è il modo più semplice di
isolarli e il più caro: sono oltre cento, e crearle costa dieci volte più che
svuotarle. Qui si svuotano, e si rifanno solo quando un test ha cambiato lo
schema.
"""

from __future__ import annotations

import sqlite3
from typing import cast

from flask_sqlalchemy import SQLAlchemy

Schema = list[tuple[str, str, str | None]]

#: Lo schema come esce da `create_all()`. Lo si legge dopo averlo creato, e
#: finché il database gli è uguale basta svuotarlo.
_schema_dei_modelli: Schema | None = None


def riporta_a_vuoto(db: SQLAlchemy) -> None:
    """Lascia le tabelle dei modelli, tutte presenti e tutte vuote."""
    global _schema_dei_modelli

    if _schema_dei_modelli is not None and _schema(db) == _schema_dei_modelli:
        _svuota(db)
        return

    db.session.rollback()
    db.drop_all()
    db.create_all()
    _schema_dei_modelli = _schema(db)


def fotografa(db: SQLAlchemy) -> sqlite3.Connection:
    """Una copia del database com'è adesso, da rimettere con `ripristina`."""
    db.session.commit()
    copia = sqlite3.connect(":memory:", check_same_thread=False)
    _connessione(db).backup(copia)
    return copia


def ripristina(db: SQLAlchemy, copia: sqlite3.Connection) -> None:
    """Sostituisce l'intero database con la copia."""
    db.session.remove()
    copia.backup(_connessione(db))


def _svuota(db: SQLAlchemy) -> None:
    connessione = db.session.connection()
    # Le chiavi esterne si controllano al commit, quando è tutto vuoto: così
    # l'ordine non conta nemmeno fra tabelle che si citano a vicenda.
    connessione.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
    for tabella in db.metadata.tables:
        connessione.exec_driver_sql(f'DELETE FROM "{tabella}"')
    # I contatori di AUTOINCREMENT sopravvivono alle righe.
    connessione.exec_driver_sql("DELETE FROM sqlite_sequence")
    db.session.commit()


def _schema(db: SQLAlchemy) -> Schema:
    righe = db.session.connection().exec_driver_sql(
        "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
    )
    return [(tipo, nome, sql) for tipo, nome, sql in righe]


def _connessione(db: SQLAlchemy) -> sqlite3.Connection:
    """La connessione SQLite: con `StaticPool` una sola, la stessa per tutti."""
    grezza = db.engine.raw_connection()
    try:
        return cast(sqlite3.Connection, grezza.driver_connection)
    finally:
        grezza.close()
