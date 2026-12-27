"""La classifica e lo spareggio, come li mostrano le due pagine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from models.classification.classifica_di_turno import classifica_corrente
from models.classification.models import RoundClassification
from models.competition.models import Gara
from models.competition.spareggio_service import SpareggioService, TiebreakerGroup
from models.matchmaking.configuration import MatchmakingStrategy
from models.status_enum import GaraStatus

from .lettore import Lettore
from .sezione import Sezione


@dataclass(frozen=True)
class Classifica(Sezione):
    """La classifica dell'ultimo turno chiuso (ADR-097)."""

    current_round_classification: List[RoundClassification]
    #: Il turno che la classifica descrive. Zero vuol dire «complessiva»: nella
    #: formula casuale somma tutti i turni.
    latest_round_with_classification: Optional[int]
    #: Qualcuno ha vinto o segnato: prima non c'è niente da ordinare.
    has_scores: bool

    @classmethod
    def della(cls, gara: Gara) -> "Classifica":
        righe = classifica_corrente(gara.id)
        turno = None
        if righe:
            complessiva = gara.matchmaking_strategy == MatchmakingStrategy.RANDOM.value
            turno = 0 if complessiva else righe[0].round_number
        return cls(
            current_round_classification=righe,
            latest_round_with_classification=turno,
            has_scores=any(r.rack_difference != 0 or r.matches_won > 0 for r in righe),
        )


@dataclass(frozen=True)
class Spareggio(Sezione):
    """Lo spareggio (SSR) dei primi posti."""

    ssr_groups: List[TiebreakerGroup] = field(default_factory=list)
    ssr_scores_map: Dict[int, int] = field(default_factory=dict)
    has_ssr_data: bool = False
    has_unresolved_tiebreakers: bool = False
    is_ssr_phase: bool = False
    show_ssr_section: bool = False
    can_edit_ssr: bool = False

    @classmethod
    def della(cls, gara: Gara, lettore: Lettore) -> "Spareggio":
        stato = SpareggioService.stato(gara)
        punteggi = stato.punteggi
        return cls(
            ssr_groups=stato.gruppi,
            ssr_scores_map=punteggi,
            has_ssr_data=bool(punteggi),
            has_unresolved_tiebreakers=stato.da_sciogliere,
            is_ssr_phase=stato.in_corso,
            show_ssr_section=stato.in_corso
            or bool(punteggi)
            or (
                lettore.gestisce
                and stato.da_sciogliere
                and gara.status == GaraStatus.COMPLETED.value
            ),
            can_edit_ssr=lettore.gestisce and stato.modificabile,
        )
