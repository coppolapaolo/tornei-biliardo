"""Allestimenti cari, giocati una volta sola e rimessi a ogni test.

Una stagione costa decine di secondi di richieste HTTP, e i test che la leggono
sono parecchi: rigiocarla per ciascuno era metà del tempo di questa cartella.
`@giocato_una_volta` la gioca per il primo che la chiede, fotografa il database
e agli altri rimette la fotografia. Ogni test parte quindi dallo stesso stato e
può cambiarlo quanto vuole: chi viene dopo non lo vede.

Con xdist la fotografia vive nel processo che ha giocato. Perché non la rigiochi
ogni worker, i test di uno stesso allestimento portano un `xdist_group` comune,
che vale con `--dist loadgroup`; senza, passano lo stesso e ci mettono di più.
"""

from __future__ import annotations

import sqlite3
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Callable

import pytest

from campionato_driver import CampionatoDriver
from database_di_prova import fotografa, ripristina
from gara_driver import Utente
from models import db

_nomi_condivisi: set[str] = set()


@dataclass(frozen=True)
class _Giocato:
    """Ciò che resta di un allestimento: i dati, cosa restituiva, chi era dentro."""

    database: sqlite3.Connection
    risultato: Any
    collegato: Utente | None


def giocato_una_volta(allestisci: Callable[[CampionatoDriver], Any]) -> Any:
    """Fa di `allestisci` una fixture giocata una volta sola per processo.

    Deve restituire id e `Utente`, mai oggetti del database: quelli
    apparterrebbero alla sessione del primo test.
    """
    giocato: _Giocato | None = None

    @pytest.fixture(name=allestisci.__name__)
    def fixture(campionato: CampionatoDriver) -> Any:
        nonlocal giocato
        if giocato is None:
            risultato = allestisci(campionato)
            giocato = _Giocato(fotografa(db), risultato, campionato.attuale)
        else:
            ripristina(db, giocato.database)
            if giocato.collegato is not None:
                campionato.entra(giocato.collegato)
        return deepcopy(giocato.risultato)

    fixture.__doc__ = allestisci.__doc__
    _nomi_condivisi.add(allestisci.__name__)
    return fixture


def raggruppa_per_allestimento(items: list[pytest.Item]) -> None:
    """Tiene sullo stesso worker i test che usano lo stesso allestimento."""
    for item in items:
        for nome in _nomi_condivisi.intersection(getattr(item, "fixturenames", ())):
            item.add_marker(pytest.mark.xdist_group(nome))
