"""I periodi delle pagine «Andamento» e «Funzioni» (ADR-125)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any, Dict, Mapping, Optional

from flask_babel import lazy_gettext as _l

from models.kpi.calendario import istante


class Periodo(Enum):
    """Quanti giorni si guardano, oggi compreso.

    Settimane intere dai tre mesi in su: periodi di mesi avrebbero un numero
    diverso di sabati, e si confronterebbero male.
    """

    MESE = 30
    TRE_MESI = 13 * 7
    SEI_MESI = 26 * 7
    ANNO = 52 * 7

    @property
    def giorni(self) -> int:
        return self.value

    @property
    def nome(self) -> str:
        return str(_NOMI[self])

    @property
    def passo(self) -> int:
        """Quanti giorni riassume ogni punto della linea."""
        return 1 if self is Periodo.MESE else 7

    def primo_giorno(self, oggi: date) -> date:
        return oggi - timedelta(days=self.giorni - 1)

    def primo_giorno_di_prima(self, oggi: date) -> date:
        """Il primo giorno del periodo precedente, lungo uguale."""
        return oggi - timedelta(days=2 * self.giorni - 1)

    def inizio(self, oggi: date) -> datetime:
        """L'istante, in UTC, da cui leggere per avere anche il periodo prima."""
        return istante(self.primo_giorno_di_prima(oggi))

    def confrontabile(self, oggi: date, persone: Mapping[int, date]) -> bool:
        """Se tutto il periodo prima l'app esisteva già.

        Altrimenti ogni numero sembrerebbe una crescita.
        """
        primo: Optional[date] = min(persone.values(), default=None)
        return primo is not None and primo <= self.primo_giorno_di_prima(oggi)


_NOMI: Dict[Periodo, Any] = {
    Periodo.MESE: _l("30 giorni"),
    Periodo.TRE_MESI: _l("3 mesi"),
    Periodo.SEI_MESI: _l("6 mesi"),
    Periodo.ANNO: _l("Un anno"),
}
