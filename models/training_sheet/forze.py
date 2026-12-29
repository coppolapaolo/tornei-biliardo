"""Dove si è forti e dove no: il radar di una scheda, una bilia per esercizio."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from flask_babel import gettext as _

from ..grafici.radar import Radar, Voce, radar
from .fatto import Fatto


@dataclass(frozen=True)
class Forza:
    numero: int
    nome: str
    adesso: Optional[Fatto]
    #: La quota con cui si confronta, da 0 a 1.
    prima: Optional[float]


def radar_della_scheda(forze: Sequence[Forza]) -> Optional[Radar]:
    """Solo le voci con un massimo: di dieci minuti non si dice se sono tanti."""
    return radar(
        [_voce(f, f.adesso) for f in forze if f.adesso and f.adesso.quota is not None]
    )


def _voce(forza: Forza, adesso: Fatto) -> Voce:
    return Voce(
        nome=forza.nome,
        adesso=(adesso.quota or 0) * 100,
        prima=None if forza.prima is None else forza.prima * 100,
        cifra=adesso.scritta,
        testo=_("%(nome)s: %(quanto)s", nome=forza.nome, quanto=adesso.scritta),
        numero=forza.numero,
    )


__all__ = ["Forza", "radar_della_scheda"]
