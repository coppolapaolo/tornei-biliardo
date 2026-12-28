"""Quanto si è cambiati, **sugli stessi esercizi** (ADR-112).

Il livello di un gruppo di prove è la media dei livelli dei suoi esercizi: ogni
esercizio pesa uno, quante che siano le prove. Il cambiamento si misura solo
sugli esercizi fatti in tutti e due i periodi, uno per uno, e poi se ne fa la
media: chi questo mese ha scelto esercizi più facili non risulta migliorato.

Niente database e niente abilità: entrano osservazioni, escono numeri.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .osservazioni import Osservazione


@dataclass(frozen=True)
class Cambio:
    """Un esercizio fatto in tutti e due i periodi, in quota dell'ottenibile."""

    challenge: Any
    prima: float
    adesso: float

    @property
    def delta(self) -> int:
        return round(self.adesso - self.prima)


@dataclass(frozen=True)
class Confronto:
    cambi: List[Cambio]

    @property
    def delta(self) -> Optional[int]:
        """Di quanti punti si è cambiati in media, o ``None`` senza esercizi comuni."""
        if not self.cambi:
            return None
        return round(sum(c.adesso - c.prima for c in self.cambi) / len(self.cambi))

    @property
    def saliti(self) -> List[Cambio]:
        """Dal progresso più grande."""
        saliti = [c for c in self.cambi if c.delta > 0]
        return sorted(saliti, key=lambda c: c.prima - c.adesso)

    @property
    def scesi(self) -> List[Cambio]:
        return [c for c in self.cambi if c.delta < 0]

    @property
    def uguali(self) -> List[Cambio]:
        return [c for c in self.cambi if c.delta == 0]


def _per_esercizio(osservazioni: Sequence[Osservazione]) -> Dict[int, float]:
    quote: Dict[int, List[float]] = {}
    for osservazione in osservazioni:
        quote.setdefault(osservazione.challenge.id, []).append(osservazione.pct)
    return {chi: sum(sue) / len(sue) for chi, sue in quote.items()}


def livello(osservazioni: Sequence[Osservazione]) -> Optional[int]:
    """La media dei livelli degli esercizi, o ``None`` se non ce n'è."""
    medie = _per_esercizio(osservazioni)
    return round(sum(medie.values()) / len(medie)) if medie else None


def confronta(
    adesso: Sequence[Osservazione], prima: Sequence[Osservazione]
) -> Confronto:
    esercizi = {o.challenge.id: o.challenge for o in adesso}
    medie_adesso, medie_prima = _per_esercizio(adesso), _per_esercizio(prima)
    return Confronto(
        cambi=[
            Cambio(challenge, medie_prima[chi], medie_adesso[chi])
            for chi, challenge in esercizi.items()
            if chi in medie_prima
        ]
    )


__all__ = ["Cambio", "Confronto", "confronta", "livello"]
