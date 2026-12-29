"""Chi vede che cosa del profilo di una persona (ADR-121).

Una scala sola, dal cerchio più stretto al più largo, fa due mestieri: dice
fin dove la persona apre un campo, e dice in quale cerchio sta chi guarda. Il
campo si vede quando il cerchio aperto comprende quello di chi guarda.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, Tuple


class Visibilita(Enum):
    """I cerchi, **in ordine**: dal più stretto al più largo.

    Il valore è quello scritto nel database; l'ordine è quello di questa
    definizione. Un cerchio nuovo si inserisce al suo posto senza toccare i
    dati già scritti.
    """

    #: La persona stessa e chi amministra il sito.
    SOLO_IO = "solo_io"
    #: Chi è suo amico (ADR-122).
    AMICI = "amici"
    #: Chi ha un account ed è entrato.
    REGISTRATI = "registrati"
    #: Chiunque, anche senza account.
    TUTTI = "tutti"

    def comprende(self, chi_guarda: Visibilita) -> bool:
        cerchi = list(Visibilita)
        return cerchi.index(chi_guarda) <= cerchi.index(self)


@dataclass(frozen=True)
class RegolaCampo:
    #: Il livello di chi non ha scelto niente, cioè di quasi tutti.
    predefinito: Visibilita = Visibilita.SOLO_IO
    #: Il cerchio più largo a cui il campo si può aprire.
    al_massimo: Visibilita = Visibilita.TUTTI

    @property
    def livelli(self) -> Tuple[Visibilita, ...]:
        """I livelli fra cui si può scegliere."""
        return tuple(v for v in Visibilita if self.al_massimo.comprende(v))


#: Email e telefono non si aprono a chi non ha un account: li raccoglierebbero
#: i programmi che mandano spam, e chi gioca non ci guadagna niente.
_CONTATTO = RegolaCampo(al_massimo=Visibilita.REGISTRATI)

#: I campi del profilo con un livello. Nascono chiusi (GDPR: si condivide per
#: scelta), tranne l'Elo: è il numero con cui due avversari si misurano prima
#: di cominciare, e sul tabellone serve a tutti e due. Chiuso di suo, sarebbe
#: spento per chiunque non abbia mai aperto la pagina della privacy.
CAMPI: Dict[str, RegolaCampo] = {
    "email": _CONTATTO,
    "phone": _CONTATTO,
    "statistics": RegolaCampo(),
    "recent_matches": RegolaCampo(),
    "classifications": RegolaCampo(),
    "elo": RegolaCampo(predefinito=Visibilita.REGISTRATI),
    "challenge_stats": RegolaCampo(),
}
