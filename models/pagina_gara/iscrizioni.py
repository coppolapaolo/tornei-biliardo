"""Chi è iscritto, chi si può iscrivere, e l'avvio del primo turno."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from models.base import db
from models.competition.gironi_service import Anteprima, GironiService
from models.competition.invite_service import GaraInviteService
from models.competition.models import Gara, Inscription
from models.matchmaking import bye_preference
from models.prova.service import MODALITA_ISCRIZIONE, ProvaService
from models.status_enum import GaraStatus
from models.user.models import User
from models.user.role_enum import UserRole

from .lettore import Lettore
from .sezione import Sezione


def iscrizioni_della_gara(gara: Gara) -> List[Inscription]:
    """Tutte, in ordine di username: le vede chiunque."""
    return (
        Inscription.query.filter_by(gara_id=gara.id)
        .join(User, Inscription.user_id == User.id)
        .order_by(User.username)
        .all()
    )


@dataclass(frozen=True)
class IscrizioniDaDirigere(Sezione):
    """Chi il direttore può ancora iscrivere, e con che cosa si avvia."""

    #: Gli iscrivibili, a iscrizioni aperte e finché c'è posto.
    available_users: List[User]
    #: Quanti giocatori fittizi aggiunge ogni pulsante della prova (ADR-058).
    prova_iscrizioni: Optional[Dict[str, int]]
    #: L'ultimo iscritto, dove si può dare a lui la X del primo turno.
    x_choice_last_inscribed: Optional[User]
    #: Quanti gironi si propongono sugli iscritti di adesso (ADR-076).
    anteprima_gironi: Optional[Anteprima]

    @classmethod
    def della(
        cls, gara: Gara, iscrizioni: Sequence[Inscription]
    ) -> "IscrizioniDaDirigere":
        da_avviare = gara.current_round == 0
        return cls(
            available_users=_iscrivibili(gara, iscrizioni),
            prova_iscrizioni=_fittizi_da_aggiungere(gara),
            x_choice_last_inscribed=(
                _ultimo_iscritto_per_la_x(gara) if da_avviare else None
            ),
            anteprima_gironi=GironiService.anteprima(gara) if da_avviare else None,
        )


def _iscrivibili(gara: Gara, iscrizioni: Sequence[Inscription]) -> List[User]:
    if gara.status != GaraStatus.INSCRIPTION.value:
        return []
    if (
        gara.max_participants is not None
        and gara.get_active_inscriptions_count() >= gara.max_participants
    ):
        return []
    iscritti = [i.user_id for i in iscrizioni if not i.is_withdrawn]
    return (
        User.query.filter(User.deleted_at.is_(None))
        .filter(User.role != UserRole.ADMIN.value)
        .filter(User.id.notin_(iscritti))
        .order_by(User.username)
        .all()
    )


def _fittizi_da_aggiungere(gara: Gara) -> Optional[Dict[str, int]]:
    if not gara.is_prova:
        return None
    return {
        modalita: ProvaService.quanti_da_iscrivere(gara, modalita)
        for modalita in MODALITA_ISCRIZIONE
    }


def _ultimo_iscritto_per_la_x(gara: Gara) -> Optional[User]:
    """La domanda si pone solo dove vale (`matchmaking/bye_preference.py`)."""
    if not bye_preference.choice_applies(gara):
        return None
    ultimo = bye_preference.last_inscribed_user_id(gara)
    return db.session.get(User, ultimo) if ultimo else None


@dataclass(frozen=True)
class IscrizioneDiChiGuarda(Sezione):
    """L'iscrizione di chi legge, e se può iscriversi da qui (#61)."""

    user_inscription: Optional[Inscription]
    can_inscribe_now: bool
    #: L'ospite deve sapere che, entrando, potrebbe iscriversi.
    show_login_to_inscribe: bool

    @classmethod
    def della(cls, gara: Gara, lettore: Lettore) -> "IscrizioneDiChiGuarda":
        aperte = GaraInviteService.inscription_open(gara)
        return cls(
            user_inscription=lettore.iscrizione,
            can_inscribe_now=(
                aperte
                and lettore.iscrizione is None
                and GaraInviteService.is_eligible(gara, lettore.utente)
            ),
            show_login_to_inscribe=aperte and lettore.utente is None,
        )
