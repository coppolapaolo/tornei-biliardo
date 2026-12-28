"""Un tratto di tempo, e quello di pari durata subito prima."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Sequence

from ..base import utc_now
from .osservazioni import Osservazione

#: Su quanto si legge «dove sei adesso»: consigli e obiettivi.
UN_MESE = 30


@dataclass(frozen=True)
class Finestra:
    """Da ``dal`` compreso ad ``al`` escluso. Senza ``dal``, da sempre."""

    dal: Optional[datetime]
    al: datetime

    @classmethod
    def ultimi_giorni(cls, giorni: int, al: Optional[datetime] = None) -> "Finestra":
        fine = al or utc_now()
        return cls(fine - timedelta(days=giorni), fine)

    @property
    def precedente(self) -> Optional["Finestra"]:
        """La finestra prima; chi guarda da sempre un «prima» non ce l'ha."""
        if self.dal is None:
            return None
        return Finestra(self.dal - (self.al - self.dal), self.dal)

    def comprende(self, quando: datetime) -> bool:
        return (self.dal is None or quando >= self.dal) and quando < self.al

    def fra(self, osservazioni: Sequence[Osservazione]) -> List[Osservazione]:
        return [o for o in osservazioni if self.comprende(o.when)]


__all__ = ["Finestra", "UN_MESE"]
