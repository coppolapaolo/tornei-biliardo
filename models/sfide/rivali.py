"""I rivali di un giocatore: con chi gioca, chi è avanti, da quanto non si vedono."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, List, Sequence

from flask_babel import gettext as _
from flask_babel import ngettext

from models.grafici.rivali import Bilia, Rivali, rivali
from models.partite.conteggio import Esiti
from models.partite.voce import MatchEntry
from models.statistiche.partite import avversari
from models.user.models import User

#: Quante bilie stanno nel disegno senza coprirsi.
QUANTI = 6


@dataclass(frozen=True)
class Rivale:
    giocatore: User
    esiti: Esiti
    giorni: int
    bilia: Bilia

    @property
    def vantaggio(self) -> int:
        return self.esiti.vinte - self.esiti.perse

    @property
    def vantaggio_scritto(self) -> str:
        """Col segno, e col meno tipografico: «+3», «−1», «0»."""
        return f"{self.vantaggio:+d}".replace("-", "\u2212") if self.vantaggio else "0"

    @property
    def da_quanto(self) -> str:
        if self.giorni <= 0:
            return _("avete giocato oggi")
        return ngettext(
            "ultima partita ieri", "ultima partita %(num)d giorni fa", self.giorni
        )


@dataclass(frozen=True)
class MappaRivali:
    disegno: Rivali
    rivali: List[Rivale]


def mappa_dei_rivali(
    voci: Sequence[MatchEntry], giorno_di: Callable[[MatchEntry], date], oggi: date
) -> MappaRivali:
    """Gli avversari più affrontati, in gara e nelle sfide."""
    candidati = avversari(voci, giorno_di)
    # Chi ha cancellato l'account non si può più sfidare: il filtro di sessione
    # lo toglie dalla query.
    giocatori = {
        user.id: user
        for user in User.query.filter(User.id.in_([a.id for a in candidati]))
    }
    scelti = [a for a in candidati if a.id in giocatori][:QUANTI]
    giorni = [(oggi - a.ultima).days for a in scelti]
    disegno = rivali([(g, a.esiti.giocate) for g, a in zip(giorni, scelti)])
    return MappaRivali(
        disegno=disegno,
        rivali=[
            Rivale(giocatore=giocatori[a.id], esiti=a.esiti, giorni=g, bilia=bilia)
            for a, g, bilia in zip(scelti, giorni, disegno.bilie)
        ],
    )
