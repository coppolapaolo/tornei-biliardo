"""La pagina di un allievo: quello che le schede che ti ha aperto dicono di lui.

Solo quelle. Il legame è con la scheda e non con la persona (ADR-069), quindi
anche i sette giorni in fondo contano le sedute di quelle schede e non tutto
quello che ha fatto: la pagina lo scrive, perché una sponda vuota non diventi
«non si allena».
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional
from zoneinfo import ZoneInfo

from utils.local_time import to_local_naive

from ..base import utc_now
from ..challenge.oggi import Giorno, ultimi_giorni
from ..training_sheet.models import TrainingSheet
from ..training_sheet.register_view import Register, build_register
from ..training_sheet.summary_view import SessionSummary, build_summary
from ..user.models import User
from .allievi_view import RigaAllievo, build_allievi, scheda_in_uso, sedute_per_scheda


@dataclass(frozen=True)
class Allievo:
    riga: RigaAllievo
    #: La scheda di cui si parla: chiesta, oppure quella che ha dato il segnale.
    scheda: TrainingSheet
    registro: Register
    #: La fine dell'ultima seduta: che cosa è salito, che cosa va ripreso.
    ultima: Optional[SessionSummary]
    settimana: List[Giorno]

    @property
    def giorni_allenati(self) -> int:
        return sum(giorno.allenato for giorno in self.settimana)


def build_allievo(
    instructor: User, user_id: int, tz: ZoneInfo, sheet_id: Optional[int] = None
) -> Optional[Allievo]:
    """``None`` se quella persona non ti fa leggere nessuna scheda."""
    riga = next(
        (r for r in build_allievi(instructor).righe if r.persona.id == user_id), None
    )
    if riga is None:
        return None

    sedute = sedute_per_scheda([s.id for s in riga.schede])
    scheda = next(
        (s for s in riga.schede if s.id == sheet_id),
        riga.segnale.scheda or scheda_in_uso(riga.schede, sedute),
    )
    della_scheda = sedute.get(scheda.id, [])
    return Allievo(
        riga=riga,
        scheda=scheda,
        registro=build_register(scheda, user_id),
        ultima=build_summary(della_scheda[0]) if della_scheda else None,
        settimana=ultimi_giorni(
            [s.ended_at for elenco in sedute.values() for s in elenco],
            to_local_naive(utc_now(), tz).date(),
            tz,
        ),
    )


__all__ = ["Allievo", "build_allievo"]
