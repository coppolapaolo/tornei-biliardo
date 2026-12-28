"""Dove si ferma la battente, sulle ultime prove colpo per colpo.

La fine di una prova racconta quella prova (`summary_view.py`); qui la stessa
nuvola è fatta delle ultime cinque, perché otto colpi dicono come è andata
stasera e quaranta dicono come si tira. Sola lettura.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy.orm import selectinload

from .diagram import mirror_axis
from .dispersion import Dispersion, read_dispersion
from .models import Challenge, ChallengeAttempt, ChallengeShot
from .recording import RecordingMode
from .shot_stats import pocketing_pct, position_pct
from .target import Target, target_from_scene

#: Quante prove entrano nella nuvola.
ULTIME_PROVE = 5


@dataclass(frozen=True)
class UltimiColpi:
    colpi: List[ChallengeShot]
    bersaglio: Target
    lettura: Dispersion
    imbucate: Optional[int]
    posizione: Optional[int]
    #: L'asse su cui il panno si gira, se si è tirato sul disegno ribaltato.
    specchio: Optional[str]


def ultimi_colpi(challenge: Challenge, user_id: int) -> Optional[UltimiColpi]:
    """La nuvola di chi guarda, o ``None`` se non c'è un punto da mostrare."""
    if RecordingMode.parse(challenge.recording_mode) is not RecordingMode.SHOTS:
        return None
    bersaglio = target_from_scene(challenge.diagram_scene)
    if bersaglio is None:
        return None

    prove = (
        ChallengeAttempt.query.options(selectinload(ChallengeAttempt.shots))
        .filter_by(user_id=user_id, challenge_id=challenge.id, completed=True)
        .order_by(ChallengeAttempt.attempted_at.desc(), ChallengeAttempt.id.desc())
        .limit(ULTIME_PROVE)
        .all()
    )
    if not prove:
        return None
    # Sul disegno ribaltato la destra di chi tira è la sinistra del disegno:
    # mescolare le due viste darebbe una nuvola senza un lato. Si tengono le
    # prove fatte come l'ultima.
    ribaltata = _ribaltata(prove[0])
    colpi = [
        colpo
        for prova in prove
        if _ribaltata(prova) == ribaltata
        for colpo in prova.shots
    ]
    lettura = read_dispersion(colpi, bersaglio, mirrored=ribaltata)
    if lettura is None:
        return None
    return UltimiColpi(
        colpi=colpi,
        bersaglio=bersaglio,
        lettura=lettura,
        imbucate=pocketing_pct(colpi),
        posizione=position_pct(colpi, bersaglio),
        specchio=mirror_axis(challenge.diagram_scene) if ribaltata else None,
    )


def _ribaltata(prova: ChallengeAttempt) -> bool:
    return prova.variant is not None and prova.variant.mirrored


__all__ = ["ULTIME_PROVE", "UltimiColpi", "ultimi_colpi"]
