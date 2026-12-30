"""La settimana come una ruota: uno spicchio per giorno, lunedì in alto, e un
anello per fascia oraria. Verso l'esterno si fa tardi.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Mapping, Tuple

from models.grafici.polare import GIRO, punto, spicchio

LATO = 356
CENTRO = LATO / 2
GIORNI = 7
_DENTRO = 42.0
_FUORI = 146.0
_STACCO = 2.0
_ETICHETTE = 164.0
_MARGINE = 0.018
#: Una casella con una partita sola si deve distinguere da una vuota.
_TONO_MINIMO = 14


@dataclass(frozen=True)
class Casella:
    #: 0 è lunedì.
    giorno: int
    fascia: int
    quante: int
    #: Quanto è carico il colore, su cento; zero per una casella vuota.
    tono: int
    tracciato: str


@dataclass(frozen=True)
class Settimana:
    caselle: List[Casella]
    #: Dove scrivere il nome di ogni giorno, da lunedì.
    giorni: List[Tuple[float, float]]
    lato: int = LATO


def settimana(quante: Mapping[Tuple[int, int], int], fasce: int) -> Settimana:
    """Da «quante partite in questo giorno e in questa fascia» alla ruota."""
    massimo = max([1, *quante.values()])
    passo = GIRO / GIORNI
    # Metà spicchio indietro: il lunedì sta in alto, non comincia in alto.
    inizio = -passo / 2
    alto = (_FUORI - _DENTRO) / fasce
    return Settimana(
        caselle=[
            Casella(
                giorno=giorno,
                fascia=fascia,
                quante=valore,
                tono=(
                    round(_TONO_MINIMO + (100 - _TONO_MINIMO) * valore / massimo)
                    if valore
                    else 0
                ),
                tracciato=spicchio(
                    CENTRO,
                    _DENTRO + fascia * alto,
                    _DENTRO + (fascia + 1) * alto - _STACCO,
                    inizio + giorno * passo + _MARGINE,
                    inizio + (giorno + 1) * passo - _MARGINE,
                ),
            )
            for giorno in range(GIORNI)
            for fascia in range(fasce)
            for valore in [quante.get((giorno, fascia), 0)]
        ],
        giorni=[punto(CENTRO, _ETICHETTE, giorno * passo) for giorno in range(GIORNI)],
    )
