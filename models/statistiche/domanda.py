"""Che cosa si sta chiedendo: di chi, in che periodo, con quali partite."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from flask_babel import gettext as _

from models.base import utc_now
from models.certificazione import VISTA_PREDEFINITA, Vista
from models.partite.voce import MatchEntry
from models.status_enum import _StrEnum
from utils.local_time import resolve_timezone, to_local_naive, to_utc_naive

#: Sotto questo numero di partite si mostrano i conti e non la percentuale:
#: «67%» su tre partite è un numero che la prossima cambia di venti punti.
MIN_PARTITE = 5

UN_ANNO = 365


class Periodo(_StrEnum):
    TRE_MESI = "3m"
    DODICI_MESI = "12m"
    SEMPRE = "sempre"

    @property
    def giorni(self) -> Optional[int]:
        return {Periodo.TRE_MESI: 91, Periodo.DODICI_MESI: UN_ANNO}.get(self)

    @property
    def nome(self) -> str:
        return {
            Periodo.TRE_MESI: _("3 mesi"),
            Periodo.DODICI_MESI: _("12 mesi"),
            Periodo.SEMPRE: _("Sempre"),
        }[self]

    @classmethod
    def da_valore(cls, valore: Optional[str]) -> "Periodo":
        """Il periodo scritto in un parametro; dodici mesi se non c'è."""
        for periodo in cls:
            if periodo.value == valore:
                return periodo
        return cls.DODICI_MESI


@dataclass(frozen=True)
class Domanda:
    user_id: int
    oggi: date
    #: Il fuso di chi legge: decide in che giorno cade una partita (ADR-043).
    fuso: ZoneInfo
    periodo: Periodo = Periodo.DODICI_MESI
    vista: Vista = VISTA_PREDEFINITA

    @classmethod
    def di(
        cls,
        user_id: int,
        periodo: Periodo = Periodo.DODICI_MESI,
        vista: Vista = VISTA_PREDEFINITA,
    ) -> "Domanda":
        """La domanda di chi sta aprendo la pagina adesso."""
        fuso = resolve_timezone()
        oggi = to_local_naive(utc_now(), fuso).date()
        return cls(user_id, oggi, fuso, periodo, vista)

    @property
    def dal(self) -> Optional[date]:
        """Il primo giorno del periodo, o ``None`` se non ha inizio."""
        giorni = self.periodo.giorni
        return None if giorni is None else self.oggi - timedelta(days=giorni - 1)

    @property
    def dal_istante(self) -> Optional[datetime]:
        """Lo stesso confine, come istante del database."""
        return self.istante(self.dal) if self.dal else None

    @property
    def dal_per_l_anno(self) -> date:
        """L'inizio del quadrante, che ha posto per un anno solo."""
        return self.dal or self.oggi - timedelta(days=UN_ANNO - 1)

    def istante(self, giorno: date) -> datetime:
        return to_utc_naive(datetime.combine(giorno, time.min), self.fuso)

    def giorno(self, quando: datetime) -> date:
        return to_local_naive(quando, self.fuso).date()

    def giorno_di(self, voce: MatchEntry) -> date:
        """Il giorno di una partita: quello della gara, o quello in cui è finita."""
        if voce.gara_id is not None and voce.played_on is not None:
            return voce.played_on
        return self.giorno(voce.ended_at)

    def comprende(self, giorno: date) -> bool:
        return self.dal is None or giorno >= self.dal
