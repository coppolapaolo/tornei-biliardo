"""«Le tue schede»: di ognuna, che cosa c'è dentro e a che punto sei."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import List, Optional, Sequence

from models.challenge.models import Challenge
from models.grafici.soglia import LineaDiSoglia, linea_di_soglia

from .fatto import Esito, esito_della_seduta, minuti_della_seduta, quota_della_seduta
from .models import TrainingSession, TrainingSheet
from .run_view import passi_della_seduta
from .services import TrainingSheetService
from .session_service import TrainingSessionService

#: Quante sedute stanno nella linea: di più, sul telefono si confondono.
SEDUTE_IN_LINEA = 8
#: Quanti disegni stanno affiancati in cima alla card.
DISEGNI = 4


@dataclass(frozen=True)
class VoceInElenco:
    numero: int
    challenge: Challenge
    #: Vuota se nella seduta aperta non è ancora stata fatta.
    fatta: bool


@dataclass(frozen=True)
class SchedaInElenco:
    scheda: TrainingSheet
    voci: List[VoceInElenco]
    aperta: Optional[TrainingSession]
    ultima: Optional[TrainingSession]
    esito: Optional[Esito]
    #: Le ultime sedute, e la soglia se la scheda ne ha una.
    linea: Optional[LineaDiSoglia]
    #: Quanto dura di solito.
    minuti: Optional[int]

    @property
    def in_vista(self) -> List[VoceInElenco]:
        return self.voci[:DISEGNI]

    @property
    def altre(self) -> int:
        """Quante voci non hanno trovato posto fra i disegni."""
        return max(0, len(self.voci) - DISEGNI)

    @property
    def mancano(self) -> List[str]:
        return [v.challenge.get_display_name() for v in self.voci if not v.fatta]


def schede_in_elenco(user_id: int) -> List[SchedaInElenco]:
    """Prima quelle lasciate a metà: sono la cosa da finire."""
    schede = [_scheda(s, user_id) for s in TrainingSheetService.sheets_of(user_id)]
    return sorted(schede, key=lambda voce: voce.aperta is None)


def _scheda(scheda: TrainingSheet, user_id: int) -> SchedaInElenco:
    sedute = TrainingSessionService.closed_sessions(
        scheda.id, user_id, limit=SEDUTE_IN_LINEA
    )
    aperta = TrainingSessionService.open_session(scheda.id, user_id)
    durate = [m for m in map(minuti_della_seduta, sedute) if m]
    return SchedaInElenco(
        scheda=scheda,
        voci=_voci(scheda, aperta),
        aperta=aperta,
        ultima=sedute[0] if sedute else None,
        esito=esito_della_seduta(sedute[0]) if sedute else None,
        linea=linea_delle_sedute(scheda, sedute),
        minuti=round(statistics.median(durate)) if durate else None,
    )


def _voci(
    scheda: TrainingSheet, aperta: Optional[TrainingSession]
) -> List[VoceInElenco]:
    if aperta is not None:
        return [
            VoceInElenco(passo.index + 1, passo.item.challenge, passo.done)
            for passo in passi_della_seduta(aperta)
        ]
    return [
        VoceInElenco(numero, voce.challenge, True)
        for numero, voce in enumerate(scheda.active_items, start=1)
    ]


def linea_delle_sedute(
    scheda: TrainingSheet, sedute: Sequence[TrainingSession]
) -> Optional[LineaDiSoglia]:
    """Le sedute dalla più recente, com'escono dal servizio."""
    quote = [q for q in map(quota_della_seduta, reversed(sedute)) if q is not None]
    soglia = None
    if scheda.threshold is not None and scheda.total:
        soglia = scheda.threshold / scheda.total
    return linea_di_soglia(quote, soglia)


__all__ = [
    "SchedaInElenco",
    "VoceInElenco",
    "linea_delle_sedute",
    "schede_in_elenco",
]
