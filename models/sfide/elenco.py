"""«Tutte le sfide»: una riga per sfida, raggruppate per mese."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from itertools import groupby
from typing import List, Optional, Sequence, Tuple

from flask_babel import format_date
from flask_babel import gettext as _

from models.individual_match.match_models import IndividualMatch
from models.statistiche.domanda import Domanda
from models.status_enum import MatchStatus
from models.user.models import User


class Gruppo(str, Enum):
    """I filtri dell'elenco. Non sono gli stati: «giocati» ne comprende due."""

    DA_GIOCARE = "da_giocare"
    IN_CORSO = "in_corso"
    DA_CONFERMARE = "da_confermare"
    GIOCATI = "giocati"
    ANNULLATI = "annullati"

    @property
    def nome(self) -> str:
        return {
            Gruppo.DA_GIOCARE: _("Da giocare"),
            Gruppo.IN_CORSO: _("In corso"),
            Gruppo.DA_CONFERMARE: _("Da confermare"),
            Gruppo.GIOCATI: _("Giocate"),
            Gruppo.ANNULLATI: _("Annullate"),
        }[self]


@dataclass(frozen=True)
class Stato:
    """Quello che il punteggio da solo non dice."""

    testo: str
    #: Il colore dell'etichetta: ``c7-state--<tono>``.
    tono: str = "muted"


@dataclass(frozen=True)
class RigaSfida:
    sfida: IndividualMatch
    giorno: date
    avversario: Optional[User]
    miei: int
    suoi: int
    #: ``won``, ``lost``, ``tie``; ``None`` finché non è decisa.
    esito: Optional[str]
    gruppo: Gruppo
    stato: Optional[Stato]

    @property
    def data(self) -> str:
        return format_date(self.giorno, "d MMM")


@dataclass(frozen=True)
class MeseDiSfide:
    primo: date
    righe: List[RigaSfida]

    @property
    def nome(self) -> str:
        return format_date(self.primo, "MMMM y")


def elenco_per_mese(
    sfide: Sequence[IndividualMatch], user_id: int, domanda: Domanda
) -> List[MeseDiSfide]:
    """Le sfide di ``user_id``, dalla più recente, un gruppo per mese."""
    righe = sorted(
        (riga_di(sfida, user_id, domanda) for sfida in sfide),
        key=lambda riga: (riga.giorno, riga.sfida.id),
        reverse=True,
    )
    return [
        MeseDiSfide(primo=primo, righe=list(gruppo))
        for primo, gruppo in groupby(righe, key=lambda r: r.giorno.replace(day=1))
    ]


def riga_di(sfida: IndividualMatch, user_id: int, domanda: Domanda) -> RigaSfida:
    avversario_id = sfida.opponent_of(user_id)
    gruppo, stato = _gruppo_e_stato(sfida, user_id)
    return RigaSfida(
        sfida=sfida,
        giorno=domanda.giorno(sfida.ended_at or sfida.scheduled_at or sfida.created_at),
        avversario=sfida.get_opponent(user_id),
        miei=sfida.get_user_score(user_id),
        suoi=sfida.get_user_score(avversario_id) if avversario_id else 0,
        esito=_esito(sfida, user_id),
        gruppo=gruppo,
        stato=stato,
    )


def _esito(sfida: IndividualMatch, user_id: int) -> Optional[str]:
    if not MatchStatus.is_finished(sfida.status.value):
        return None
    if sfida.winner_id is None:
        return "tie"
    return "won" if sfida.winner_id == user_id else "lost"


def _gruppo_e_stato(
    sfida: IndividualMatch, user_id: int
) -> Tuple[Gruppo, Optional[Stato]]:
    if sfida.status == MatchStatus.CANCELLED:
        return Gruppo.ANNULLATI, Stato(_("Annullata"), "err")
    if sfida.awaits_decision_from(user_id):
        return Gruppo.DA_CONFERMARE, Stato(_("In attesa di conferma"), "warn")
    if sfida.is_awaiting_decisions:
        # Per me è giocata: la firma che manca è dell'altro (2026-10-18).
        return Gruppo.GIOCATI, Stato(_("In attesa di conferma"), "warn")
    if MatchStatus.is_finished(sfida.status.value):
        return Gruppo.GIOCATI, _stato_di_una_finita(sfida, user_id)
    if sfida.status == MatchStatus.IN_PROGRESS:
        return _in_corso(sfida, user_id)
    if sfida.is_unplayed:
        return Gruppo.ANNULLATI, Stato(_("Non giocata"))
    return Gruppo.DA_GIOCARE, Stato(_("Da giocare"), "warn")


def _stato_di_una_finita(sfida: IndividualMatch, user_id: int) -> Optional[Stato]:
    """La sfida contro un non registrato è chiusa con una firma sola: si dice."""
    if sfida.is_contested:
        return Stato(_("Contestata"), "warn")
    if sfida.awaits_review_from(user_id):
        return Stato(_("Da rivedere"), "warn")
    if sfida.is_recorded_by_one:
        return Stato(_("Registrata da te"))
    return None


def _in_corso(sfida: IndividualMatch, user_id: int) -> Tuple[Gruppo, Stato]:
    if not sfida.is_scored_by_third_party:
        return Gruppo.IN_CORSO, Stato(_("In corso"), "accent")
    if not sfida.is_declared_by_scorer:
        chi = sfida.scorer.username if sfida.scorer else ""
        return Gruppo.IN_CORSO, Stato(_("La segna %(name)s", name=chi), "info")
    # Dichiarata e decisa da tutti e due, senza doppia conferma.
    if sfida.decision_of(user_id) == "rejected":
        return Gruppo.GIOCATI, Stato(_("Rifiutata da te"))
    return Gruppo.GIOCATI, Stato(_("Confermata da te"), "ok")
