"""La pagina «I tuoi amici»: chi lo è, chi aspetta, chi potrebbe esserlo.

Sta qui e non in `models/user` perché i suggerimenti leggono le partite, che
gli utenti non conoscono (ADR-098). Legge soltanto.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from models.partite.lettura import partite_per_avversario
from models.user.amicizia import Amicizia, StatoAmicizia
from models.user.amicizia_service import AmiciziaService
from models.user.models import User

#: Da quante partite insieme si propone l'amicizia.
PARTITE_INSIEME = 3
#: Quanti suggerimenti si mostrano: è un aiuto, non un elenco da smaltire.
MAX_SUGGERIMENTI = 5


@dataclass(frozen=True)
class Suggerimento:
    persona: User
    partite: int


@dataclass(frozen=True)
class PaginaAmici:
    da_valutare: List[User]
    amici: List[User]
    #: Comprende le richieste rifiutate: il no non si annuncia.
    chieste: List[User]
    suggerimenti: List[Suggerimento]


def pagina_amici(user_id: int) -> PaginaAmici:
    righe = AmiciziaService.di(user_id)
    accettate = [r for r in righe if r.is_accettata]
    mie = [r for r in righe if not r.is_accettata and r.richiedente_id == user_id]
    da_valutare = [
        r
        for r in righe
        if r.stato == StatoAmicizia.IN_ATTESA.value and r.destinatario_id == user_id
    ]
    return PaginaAmici(
        da_valutare=_persone(da_valutare, user_id),
        amici=sorted(_persone(accettate, user_id), key=lambda u: u.username.lower()),
        chieste=_persone(mie, user_id),
        suggerimenti=_suggerimenti(user_id, righe),
    )


def _persone(righe: List[Amicizia], user_id: int) -> List[User]:
    return [riga.altro(user_id) for riga in righe]


def _suggerimenti(user_id: int, righe: List[Amicizia]) -> List[Suggerimento]:
    """Chi ha giocato spesso con ``user_id`` e con cui non c'è ancora niente.

    Chi ha già una riga resta fuori, qualunque sia la risposta: dopo un no
    il suggerimento sarebbe un'insistenza.
    """
    gia_visti = {riga.altro_id(user_id) for riga in righe}
    spesso = {
        altro_id: partite
        for altro_id, partite in partite_per_avversario(user_id).items()
        if partite >= PARTITE_INSIEME and altro_id not in gia_visti
    }
    trovati = [
        Suggerimento(persona, spesso[persona.id])
        for persona in AmiciziaService.invitabili(spesso)
    ]
    trovati.sort(key=lambda s: (-s.partite, s.persona.username.lower()))
    return trovati[:MAX_SUGGERIMENTI]
