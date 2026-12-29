"""La scala degli esami: un gradino per livello, e quale viene adesso (ADR-119).

Il livello lo dice chi compone l'esame ed è facoltativo. Gli esami senza livello
non sono un gradino: stanno sotto, in un elenco loro.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Collection, Dict, List, Optional, Sequence, Tuple

from .models import Exam
from .overview import ExamStanding, StandingKind
from .preparazione import Preparazione


@dataclass(frozen=True)
class Gradino:
    exam: Exam
    standing: ExamStanding
    preparazione: Preparazione
    #: Se è l'esame a cui tocca adesso.
    adesso: bool = False

    @property
    def superato(self) -> bool:
        return self.standing.kind is StandingKind.PASSED


def scala(
    exams: Sequence[Exam],
    standings: Dict[int, ExamStanding],
    preparazioni: Dict[int, Preparazione],
    prossimo: Optional[Exam],
) -> Tuple[List[Gradino], List[Gradino]]:
    """I gradini dal primo livello, e a parte gli esami che un livello non hanno."""
    gradini = [
        Gradino(e, standings[e.id], preparazioni[e.id], adesso=e is prossimo)
        for e in exams
    ]
    a_livelli = [g for g in gradini if g.exam.level is not None]
    return (
        sorted(a_livelli, key=lambda g: (g.exam.level, g.exam.name)),
        [g for g in gradini if g.exam.level is None],
    )


def prossimo_esame(
    exams: Sequence[Exam],
    preparazioni: Dict[int, Preparazione],
    standings: Dict[int, ExamStanding],
    *,
    esclusi: Collection[int] = (),
) -> Optional[Exam]:
    """L'esame che viene adesso, fuori da quelli superati e dagli ``esclusi``.

    Il gradino dopo il più alto superato; se la scala è finita, o non c'è,
    l'esame a cui si è più vicini.
    """
    superati = {id_ for id_, s in standings.items() if s.kind is StandingKind.PASSED}
    raggiunto = max((e.level or 0 for e in exams if e.id in superati), default=0)
    candidati = [
        e
        for e in exams
        if e.id not in superati and e.id not in esclusi and preparazioni[e.id].punti
    ]
    dopo = [e.level for e in candidati if e.level and e.level > raggiunto]
    if dopo:
        candidati = [e for e in candidati if e.level == min(dopo)]
    return max(candidati, key=lambda e: preparazioni[e.id].media, default=None)


__all__ = ["Gradino", "prossimo_esame", "scala"]
