"""
Module: models/user/privacy_service.py
Purpose: Service layer for user privacy settings with @transactional decorator
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping

from flask_babel import gettext as _

from ..exceptions import ValidationError
from ..transaction.manager import transactional
from .amicizia_service import AmiciziaService
from .privacy_models import UserPrivacySetting
from .visibilita import CAMPI, Visibilita


@dataclass(frozen=True)
class Sguardo:
    """Che cosa vede una persona precisa del profilo di un'altra."""

    chi_guarda: Visibilita
    livelli: Mapping[str, Visibilita]

    def vede(self, campo: str) -> bool:
        return self.livelli[campo].comprende(self.chi_guarda)


class PrivacyService:
    """Le impostazioni di privacy del profilo (ADR-121).

    È l'unico posto che decide se un campo si vede, amministratore compreso.
    Le singole voci nascoste (partite, iscrizioni, campionati) stanno in
    `models/player/visibility_service.py`.
    """

    @staticmethod
    def livelli_di(user_id: int) -> Dict[str, Visibilita]:
        """Il livello di ogni campo; i predefiniti per chi non ha mai scelto.

        Legge soltanto: la riga nasce quando la persona salva la sua scelta.
        """
        riga = UserPrivacySetting.query.filter_by(user_id=user_id).first()
        if riga is None:
            return {campo: regola.predefinito for campo, regola in CAMPI.items()}
        return riga.livelli

    @staticmethod
    @transactional(domain="user")
    def aggiorna_livelli(
        user_id: int, scelte: Mapping[str, Visibilita]
    ) -> UserPrivacySetting:
        """Cambia i soli campi presenti in ``scelte``.

        Raises:
            ValidationError: il campo non si può aprire così tanto.
        """
        for campo, livello in scelte.items():
            if livello not in CAMPI[campo].livelli:
                raise ValidationError(
                    _("Questo dato non si può mostrare a chi non ha un account.")
                )
        riga = UserPrivacySetting.get_or_create(user_id)
        for campo, livello in scelte.items():
            riga.imposta(campo, livello)
        return riga

    @staticmethod
    def sguardo(lettore: Any, user_id: int) -> Sguardo:
        """Che cosa vede ``lettore`` del profilo di ``user_id``.

        ``lettore`` è un utente, l'anonimo di Flask-Login o ``None``.
        """
        return Sguardo(
            chi_guarda=PrivacyService._cerchio_di(lettore, user_id),
            livelli=PrivacyService.livelli_di(user_id),
        )

    @staticmethod
    def can_view_field(lettore: Any, user_id: int, campo: str) -> bool:
        """Se ``lettore`` vede ``campo`` nel profilo di ``user_id``."""
        return PrivacyService.sguardo(lettore, user_id).vede(campo)

    @staticmethod
    def _cerchio_di(lettore: Any, user_id: int) -> Visibilita:
        """Il cerchio più stretto in cui sta chi guarda."""
        if lettore is None or not lettore.is_authenticated:
            return Visibilita.TUTTI
        if lettore.id == user_id or lettore.is_admin:
            return Visibilita.SOLO_IO
        if AmiciziaService.sono_amici(lettore.id, user_id):
            return Visibilita.AMICI
        return Visibilita.REGISTRATI
