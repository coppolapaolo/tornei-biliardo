"""Quanto si è fatto di ciò che si poteva fare, in una voce e in una seduta.

Una scheda mescola tiri riusciti, punteggi, partite e minuti: a confrontarli è
la quota dell'ottenibile, la scala dell'andamento (ADR-068). «Su quanto» lo dice
la casella compilata quella sera, non la scheda di oggi. Minuti e «fatto» un
massimo non ce l'hanno: valgono come numero e restano fuori dalla quota.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from flask_babel import gettext as _

from .measure import ScoreAggregation, SheetMeasure, amount_label, value_label
from .models import TrainingEntry, TrainingSession


@dataclass(frozen=True)
class Fatto:
    """Il risultato di una voce in una seduta, coi lati sommati."""

    valore: Optional[float]
    massimo: Optional[float]
    misura: SheetMeasure
    spuntata: bool = False

    @property
    def quota(self) -> Optional[float]:
        """Da 0 a 1; ``None`` se un massimo non c'è."""
        if self.valore is None or not self.massimo:
            return None
        return max(0.0, min(self.valore / self.massimo, 1.0))

    @property
    def cifra(self) -> str:
        if self.misura is SheetMeasure.DONE:
            return _("fatto") if self.spuntata else _("no")
        return value_label(self.valore)

    @property
    def scritta(self) -> str:
        """«8 su 10», «12 minuti», «fatto»."""
        if self.misura is SheetMeasure.MINUTES and self.valore is not None:
            return amount_label(self.misura, int(self.valore))
        if self.massimo and self.valore is not None:
            return _("%(n)s su %(max)s", n=self.cifra, max=value_label(self.massimo))
        return self.cifra


@dataclass(frozen=True)
class Esito:
    """La cifra di una seduta: «31» «su 40», o una quota se non fa totale."""

    cifra: str
    accanto: str


def massimo_della_casella(entry: TrainingEntry) -> Optional[int]:
    misura = entry.measure_kind
    if misura is SheetMeasure.SCORE:
        challenge = entry.item.challenge if entry.item else None
        massimo = challenge.max_score if challenge else None
        if massimo and entry.aggregation_kind is ScoreAggregation.SUM:
            return massimo * (entry.target_amount or 1)
        return massimo
    return entry.target_amount if misura.caps_value else None


def fatti_della_seduta(seduta: TrainingSession) -> Dict[int, Fatto]:
    """Per ogni voce compilata, che cosa si è fatto. La chiave è la voce."""
    caselle: Dict[int, List[TrainingEntry]] = {}
    for entry in seduta.entries:
        if entry.is_filled:
            caselle.setdefault(entry.item_id, []).append(entry)
    return {item_id: _somma(gruppo) for item_id, gruppo in caselle.items()}


def _somma(caselle: Sequence[TrainingEntry]) -> Fatto:
    valori = [c.value for c in caselle if c.value is not None]
    massimi = [m for m in map(massimo_della_casella, caselle) if m]
    return Fatto(
        valore=sum(valori) if valori else None,
        massimo=sum(massimi) if len(massimi) == len(caselle) else None,
        misura=caselle[0].measure_kind,
        spuntata=all(c.done for c in caselle),
    )


def quota_della_seduta(seduta: TrainingSession) -> Optional[float]:
    """In quota e non in punti: se la scheda è cambiata, il totale era un altro."""
    if seduta.max_total:
        return seduta.total / seduta.max_total
    quote = [
        fatto.quota
        for fatto in fatti_della_seduta(seduta).values()
        if fatto.quota is not None
    ]
    return sum(quote) / len(quote) if quote else None


def esito_della_seduta(seduta: TrainingSession) -> Optional[Esito]:
    if seduta.max_total:
        return Esito(value_label(seduta.total), _("su %(n)s", n=seduta.max_total))
    quota = quota_della_seduta(seduta)
    if quota is None:
        return None
    return Esito(f"{round(quota * 100)}%", _("di quanto si poteva fare"))


def minuti_della_seduta(seduta: TrainingSession) -> Optional[int]:
    """Quanto è durata. Niente se è aperta o se è durata meno di un minuto."""
    if seduta.ended_at is None or seduta.started_at is None:
        return None
    minuti = round((seduta.ended_at - seduta.started_at).total_seconds() / 60)
    return minuti if minuti >= 1 else None


__all__ = [
    "Esito",
    "Fatto",
    "esito_della_seduta",
    "fatti_della_seduta",
    "massimo_della_casella",
    "minuti_della_seduta",
    "quota_della_seduta",
]
