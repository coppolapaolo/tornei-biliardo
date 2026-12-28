"""«Le tue schede»: di ognuna, a che punto sei. Sola lettura."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from models.grafici.soglia import LineaDiSoglia, linea_di_soglia

from .models import TrainingSession, TrainingSheet
from .services import TrainingSheetService
from .session_service import TrainingSessionService

#: Quante sedute stanno nella linea: di più, sul telefono si confondono.
SEDUTE_IN_LINEA = 8


@dataclass(frozen=True)
class SchedaInElenco:
    scheda: TrainingSheet
    aperta: Optional[TrainingSession]
    ultima: Optional[TrainingSession]
    #: Le ultime sedute contro la soglia, se la scheda ne ha una.
    linea: Optional[LineaDiSoglia]


def schede_in_elenco(user_id: int) -> List[SchedaInElenco]:
    return [_scheda(s, user_id) for s in TrainingSheetService.sheets_of(user_id)]


def _scheda(scheda: TrainingSheet, user_id: int) -> SchedaInElenco:
    sedute = TrainingSessionService.closed_sessions(
        scheda.id, user_id, limit=SEDUTE_IN_LINEA
    )
    return SchedaInElenco(
        scheda=scheda,
        aperta=TrainingSessionService.open_session(scheda.id, user_id),
        ultima=sedute[0] if sedute else None,
        linea=_linea(scheda, sedute),
    )


def _linea(
    scheda: TrainingSheet, sedute: List[TrainingSession]
) -> Optional[LineaDiSoglia]:
    if scheda.threshold is None or not scheda.total:
        return None
    # In quota e non in punti: se la scheda è cambiata, il totale di allora era
    # un altro.
    return linea_di_soglia(
        [s.total / s.max_total for s in reversed(sedute) if s.max_total],
        scheda.threshold / scheda.total,
    )


__all__ = ["SchedaInElenco", "schede_in_elenco"]
