"""Il database dei test torna davvero a vuoto, qualunque cosa ci si sia fatto.

L'isolamento della suite intera poggia su `database_di_prova.py`: se lasciasse
indietro qualcosa, se ne accorgerebbe per caso un test lontano.
"""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from database_di_prova import fotografa, ripristina, riporta_a_vuoto
from models import db
from models.live_event import LiveEvent
from models.user.models import User

pytestmark = pytest.mark.unit


def _crea_utente(nome: str) -> int:
    utente = User(username=nome, email=f"{nome}@example.test")
    utente.set_password("segreta-123")
    db.session.add(utente)
    db.session.commit()
    return utente.id


def _esegui(sql: str) -> None:
    db.session.connection().exec_driver_sql(sql)
    db.session.commit()


def test_le_righe_spariscono_e_gli_id_ripartono():
    primo = _crea_utente("primo")

    riporta_a_vuoto(db)

    assert User.query.count() == 0
    assert _crea_utente("secondo") == primo


def test_riparte_anche_il_contatore_di_autoincrement():
    """`live_event` non riusa gli id: il contatore sta fuori dalla tabella."""
    tabella = LiveEvent.__tablename__
    _esegui(f"INSERT INTO sqlite_sequence (name, seq) VALUES ('{tabella}', 41)")

    riporta_a_vuoto(db)

    contatori = db.session.connection().exec_driver_sql("SELECT * FROM sqlite_sequence")
    assert contatori.all() == []


@pytest.mark.parametrize(
    "modifica",
    [
        "DROP TABLE live_event",
        "CREATE TABLE di_troppo (id INTEGER)",
        "ALTER TABLE live_event ADD COLUMN di_troppo INTEGER",
    ],
)
def test_uno_schema_cambiato_si_rifa(modifica):
    _esegui(modifica)

    riporta_a_vuoto(db)

    schema = inspect(db.session.connection())
    assert schema.has_table("live_event")
    colonne = {colonna["name"] for colonna in schema.get_columns("live_event")}
    assert colonne == set(LiveEvent.__table__.columns.keys())


def test_la_fotografia_non_sente_quello_che_succede_dopo():
    _crea_utente("fotografato")
    copia = fotografa(db)
    _crea_utente("arrivato_dopo")

    for _ in range(2):
        ripristina(db, copia)
        assert [u.username for u in User.query.all()] == ["fotografato"]
        _crea_utente("arrivato_dopo")
