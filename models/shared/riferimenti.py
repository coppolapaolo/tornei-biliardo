"""Chi punta a una riga, letto dallo schema.

Unire due account, passare una partecipazione da una persona a un'altra e unire
due sale chiedono la stessa cosa: spostare ogni riferimento da una riga a
un'altra. L'elenco delle colonne lo danno le chiavi esterne, così una tabella
nuova è compresa dal giorno in cui nasce.
"""

from __future__ import annotations

from typing import Iterator, Tuple

from sqlalchemy import Column, Table, and_, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import UniqueConstraint

from models.base import db
from models.transaction.manager import savepoint


def colonne_verso(tabella: Table) -> Iterator[Tuple[Table, Column]]:
    """(tabella, colonna) per ogni chiave esterna che punta a ``tabella``."""
    for altra in db.metadata.sorted_tables:
        for colonna in altra.columns:
            if any(fk.column.table is tabella for fk in colonna.foreign_keys):
                yield altra, colonna


def e_vincolata(tabella: Table, colonna: Column) -> bool:
    """True se ``colonna`` fa parte della chiave primaria o di un'unicità."""
    if colonna.primary_key or colonna.unique:
        return True
    unicita = [v for v in tabella.constraints if isinstance(v, UniqueConstraint)]
    unicita += [i for i in tabella.indexes if i.unique]
    return any(colonna.name in (c.name for c in u.columns) for u in unicita)


def sposta_riferimenti(tabella: Table, colonna: Column, da_id: int, a_id: int) -> None:
    """Fa puntare ad ``a_id`` le righe di ``tabella`` che puntano a ``da_id``.

    Se la destinazione ha già una riga equivalente resta la sua, e quella di
    partenza si cancella.
    """
    if not e_vincolata(tabella, colonna):
        db.session.execute(
            update(tabella).where(colonna == da_id).values({colonna.name: a_id})
        )
        return
    chiave = list(tabella.primary_key.columns)
    righe = db.session.execute(select(tabella).where(colonna == da_id)).mappings()
    for riga in righe.all():
        questa = and_(*[pk == riga[pk.name] for pk in chiave])
        try:
            with savepoint():
                db.session.execute(
                    update(tabella).where(questa).values({colonna.name: a_id})
                )
        except IntegrityError:
            db.session.execute(delete(tabella).where(questa))
