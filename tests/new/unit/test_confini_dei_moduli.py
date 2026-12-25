"""Chi può importare chi, fra i pacchetti dell'applicazione.

Un import dentro una funzione non dà errore all'avvio, e per questo una
dipendenza nella direzione sbagliata passa inosservata: qui si leggono i
sorgenti, compresi gli import locali e quelli sotto ``TYPE_CHECKING``.

- Il dominio non conosce le route (ADR-057, emendamento del 2026-12-25).
- Utenti ed esercizi non conoscono il torneo né le sfide (ADR-098).
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Iterator

import pytest

import models

RADICE = Path(__file__).resolve().parents[3]

TORNEO = {
    "campionato",
    "categoria",
    "classification",
    "competition",
    "giudizio",
    "match",
    "matchmaking",
    "organizzatore",
    "playoff",
    "preset",
    "prova",
    "squadra",
    "storia",
    "tiebreaker",
}
SFIDE = {"demand", "individual_match", "tpa"}

#: Sopra tutti i domini: li attraversa (ADR-098).
IDENTITA = {"identita"}

#: Le dipendenze ancora da togliere, per file. L'elenco può solo accorciarsi:
#: il test fallisce anche quando una voce non serve più.
DA_TOGLIERE = {
    "models/challenge/authoring.py",
    "models/challenge/popularity.py",
    "models/challenge/services.py",
    "models/challenge/training_service.py",
    "models/user/models.py",
    "models/user/permission_service.py",
    "models/user/permissions.py",
    "models/user/privacy_service.py",
    "models/user/profile_service.py",
    "models/user/runout_stats.py",
    "models/user/services.py",
    "models/user/stats_service.py",
}


def _moduli_importati(file: Path) -> Iterator[str]:
    """I nomi completi dei moduli importati, risolti anche se relativi."""
    pacchetto = file.relative_to(RADICE).parent.parts
    for nodo in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            yield from (alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            base = pacchetto[: len(pacchetto) - nodo.level + 1] if nodo.level else ()
            modulo = ".".join((*base, *filter(None, [nodo.module])))
            yield modulo
            for alias in nodo.names:
                # `from models import Gara` passa dalla facciata del pacchetto:
                # conta il modulo in cui la classe è definita.
                riesportato = getattr(models, alias.name, None)
                if modulo == "models" and hasattr(riesportato, "__module__"):
                    yield riesportato.__module__
                else:
                    yield f"{modulo}.{alias.name}"


def _file_che_importano(cartella: str, vietati: set[str]) -> set[str]:
    """I file di ``cartella`` che importano uno dei pacchetti ``vietati``."""
    return {
        file.relative_to(RADICE).as_posix()
        for file in (RADICE / cartella).rglob("*.py")
        if any(
            modulo == vietato or modulo.startswith(f"{vietato}.")
            for modulo in _moduli_importati(file)
            for vietato in vietati
        )
    }


@pytest.mark.unit
@pytest.mark.parametrize("cartella", ["models", "utils"])
def test_models_e_utils_non_importano_le_route(cartella):
    assert _file_che_importano(cartella, {"routes"}) == set()


@pytest.mark.unit
@pytest.mark.parametrize("pacchetto", ["user", "challenge"])
def test_utenti_ed_esercizi_non_conoscono_torneo_e_sfide(pacchetto):
    vietati = {f"models.{nome}" for nome in TORNEO | SFIDE | IDENTITA}
    attesi = {f for f in DA_TOGLIERE if f.startswith(f"models/{pacchetto}/")}
    assert _file_che_importano(f"models/{pacchetto}", vietati) == attesi


@pytest.mark.unit
def test_nessun_dominio_importa_l_identita():
    """L'unione e il riscatto si chiamano da route, script e avvio dell'app."""
    colpevoli = {
        file
        for file in _file_che_importano("models", {"models.identita"})
        if not file.startswith("models/identita/")
    }
    assert colpevoli == set()
