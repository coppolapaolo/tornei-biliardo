"""Ogni evento di dominio ha chi lo pubblica e chi lo ascolta.

Fino al 2026-12-25 cinque eventi avevano un handler ma nessuno li pubblicava:
chi leggeva l'handler credeva che la notifica partisse da lì, mentre partiva da
un'altra parte, o da nessuna.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from models.events.base import DomainEvent, EventBus

RADICE = Path(__file__).resolve().parents[3]

#: Pubblicati ma senza ascoltatori: si decide quando si ripensa la gamification.
SENZA_ASCOLTATORI = {"StreakBrokenEvent", "StreakFreezeUsedEvent"}


def _eventi(classe: type = DomainEvent) -> set[type]:
    """Le classi evento dell'app; quelle definite dai test non contano."""
    trovati: set[type] = set()
    for figlia in classe.__subclasses__():
        if figlia.__module__.startswith("models."):
            trovati.add(figlia)
        trovati |= _eventi(figlia)
    return trovati


def _nomi_chiamati() -> set[str]:
    """I nomi di tutto ciò che `models/` e `routes/` chiamano o costruiscono."""
    nomi: set[str] = set()
    for cartella in ("models", "routes"):
        for file in (RADICE / cartella).rglob("*.py"):
            for nodo in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name):
                    nomi.add(nodo.func.id)
    return nomi


@pytest.mark.unit
def test_ogni_evento_viene_pubblicato(app):
    mai_costruiti = {e.__name__ for e in _eventi()} - _nomi_chiamati()
    assert mai_costruiti == set()


@pytest.mark.unit
def test_ogni_evento_ha_un_ascoltatore(app):
    muti = {e.__name__ for e in _eventi() if not EventBus.get_handlers(e)}
    assert muti == SENZA_ASCOLTATORI
