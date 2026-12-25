"""La card «Organizza»: chi ha creato la gara singola (ADR-089, ADR-091)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from models.competition.models import Gara
from models.giudizio.service import VotoOrganizzatore, voto_di_chi_organizza
from models.organizzatore.prima_gara import (
    STATI_PRIMA_DELL_AVVIO,
    RequisitoDiAvvio,
    chi_organizza,
    e_prima_gara,
    requisito_di_avvio,
)
from models.partite.lettura import partite_di
from models.player.history_service import PlayerHistoryService
from models.user.models import User
from models.user.privacy_service import PrivacyService

from .lettore import Lettore


@dataclass(frozen=True)
class CardOrganizza:
    """Chi organizza, per chi non lo conosce."""

    user: User
    #: Quante sue partite può vedere chi legge; None se le tiene private.
    partite: Optional[int]
    prima_gara: bool
    #: Il voto dei giocatori, quando i giudizi bastano a mostrarlo.
    voto: Optional[VotoOrganizzatore]


def requisito_avvio(gara: Gara) -> Optional[RequisitoDiAvvio]:
    """Il conto degli iscritti verso l'avvio, finché la gara può partire.

    Una gara annullata prima del turno 1 non deve dire «con 3 iscritti si
    gioca».
    """
    if gara.status not in STATI_PRIMA_DELL_AVVIO:
        return None
    return requisito_di_avvio(gara)


def card_organizza(gara: Gara, lettore: Lettore) -> Optional[CardOrganizza]:
    """La card, o None quando non direbbe niente di nuovo.

    C'è per le gare singole vere, non per una prova. Il nome di chi dirige sta
    già nella riga «Direzione di gara»: la card compare solo con una notizia,
    cioè se chi organizza è alla prima gara o ha un voto che si mostra.
    """
    organizzatore = chi_organizza(gara)
    if organizzatore is None or gara.is_prova:
        return None
    prima_gara = e_prima_gara(gara)
    voto = voto_di_chi_organizza(organizzatore.id)
    if not (prima_gara or voto.mostrabile):
        return None
    return CardOrganizza(
        user=organizzatore,
        partite=_partite_visibili(organizzatore.id, lettore),
        prima_gara=prima_gara,
        voto=voto if voto.mostrabile else None,
    )


def _partite_visibili(user_id: int, lettore: Lettore) -> Optional[int]:
    """Quante partite di `user_id` può vedere chi legge, o None.

    Le regole sono quelle del profilo altrui: il numero c'è solo se le
    statistiche sono visibili, e conta lo storico senza le partite nascoste.
    """
    if not lettore.e_admin and not PrivacyService.can_view_field(
        lettore.id, user_id, "statistics"
    ):
        return None
    visibili = PlayerHistoryService.filter_visible_entries(
        user_id, lettore.id, partite_di(user_id), is_admin=lettore.e_admin
    )
    return len(visibili)
