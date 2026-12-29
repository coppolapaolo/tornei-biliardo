"""Com'è andata una sessione d'esame: la forma, il punto forte, quello debole."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from flask_babel import gettext as _

from models.grafici.radar import Radar, Voce, radar

from .models import ExamChallenge
from .session_view import SessionFocus


@dataclass(frozen=True)
class EsercizioFatto:
    numero: int
    voce: ExamChallenge
    punti: int

    @property
    def quota(self) -> float:
        return self.punti / self.voce.effective_max_score

    @property
    def nome(self) -> str:
        return self.voce.challenge.get_display_name()

    @property
    def scritta(self) -> str:
        if self.voce.is_pass_fail:
            return _("riuscita") if self.punti else _("non riuscita")
        return _("%(n)s su %(max)s", n=self.punti, max=self.voce.effective_max_score)


@dataclass(frozen=True)
class Esito:
    esercizi: List[EsercizioFatto]

    @property
    def forte(self) -> Optional[EsercizioFatto]:
        migliore = max(self.esercizi, key=lambda e: e.quota, default=None)
        return migliore if migliore and migliore.quota else None

    @property
    def debole(self) -> Optional[EsercizioFatto]:
        peggiore = min(self.esercizi, key=lambda e: e.quota, default=None)
        return peggiore if peggiore and peggiore.quota < 1 else None

    @property
    def radar(self) -> Optional[Radar]:
        return radar(
            [
                Voce(
                    nome=e.nome,
                    adesso=e.quota * 100,
                    cifra=e.scritta,
                    testo=f"{e.nome}: {e.scritta}",
                    numero=e.numero,
                )
                for e in self.esercizi
            ]
        )


def esito_della_sessione(focus: SessionFocus) -> Esito:
    """Gli esercizi con almeno una prova scritta; di ognuno conta la migliore."""
    esercizi = []
    for numero, passo in enumerate(focus.steps, start=1):
        if passo.best is not None:
            voce = passo.exam_challenge
            punti = voce.score_of(passo.best.score, passo.best.passed)
            esercizi.append(EsercizioFatto(numero, voce, punti))
    return Esito(esercizi)


__all__ = ["EsercizioFatto", "Esito", "esito_della_sessione"]
