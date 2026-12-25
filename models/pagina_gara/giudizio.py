"""Il giudizio dopo la gara e la garanzia di chi organizza (ADR-091, ADR-093)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from models.competition.models import Gara
from models.giudizio.service import da_giudicare, giudizio_di
from models.organizzatore.garanzia import (
    GIORNI_DI_ATTESA,
    GIUDIZI_PER_ESSERE_GARANTE,
    StatoGaranzia,
    puo_contestare,
    stato_della_gara,
)
from models.status_enum import GaraStatus

from .lettore import Lettore


def giudizio_in_sospeso(gara: Gara, lettore: Lettore) -> bool:
    """Se chi legge deve ancora giudicare la gara che ha giocato (ADR-091)."""
    return bool(
        lettore.iscrizione
        and not lettore.gestisce
        and gara.status == GaraStatus.COMPLETED.value
        and da_giudicare(gara, lettore.utente)
    )


@dataclass(frozen=True)
class AvvisoGaranzia:
    """La garanzia da mostrare in cima alla gara (`_gara_garanzia.html`)."""

    #: «attesa» o «contestata».
    stato: str
    #: Fino a quando si attende: c'è a gara conclusa.
    fino_al: Optional[datetime] = None
    #: Chi legge può ancora dire «non ho giocato».
    contesta: bool = False
    giudizi: int = GIUDIZI_PER_ESSERE_GARANTE
    giorni: int = GIORNI_DI_ATTESA


def avviso_garanzia(gara: Gara, lettore: Lettore) -> Optional[AvvisoGaranzia]:
    """L'avviso per la gara di chi non è ancora garante, o None (ADR-093).

    Solo finché ha qualcosa da dire: in attesa o contestata. Definitiva, la
    pagina torna quella di tutte le gare.
    """
    if not gara.attende_garanzia:
        return None
    stato = stato_della_gara(gara)
    if stato is StatoGaranzia.CONTESTATA:
        return AvvisoGaranzia(stato="contestata")
    if stato is not StatoGaranzia.IN_ATTESA:
        return None
    return AvvisoGaranzia(
        stato="attesa",
        fino_al=gara.garanzia_fino_al,
        contesta=_puo_dire_non_ho_giocato(gara, lettore),
    )


def _puo_dire_non_ho_giocato(gara: Gara, lettore: Lettore) -> bool:
    """Chi ha il giudizio in sospeso no: quel richiamo porta alla stessa pagina."""
    return bool(
        lettore.utente
        and not giudizio_in_sospeso(gara, lettore)
        and puo_contestare(gara, lettore.utente)
        and giudizio_di(gara.id, lettore.utente.id) is None
    )
