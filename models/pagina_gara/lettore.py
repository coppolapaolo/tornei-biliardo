"""Chi sta aprendo la pagina della gara, e che cosa è per quella gara."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from models.competition.direzione import puo_gestire_gara
from models.competition.models import Gara, Inscription
from models.user.models import User


@dataclass(frozen=True)
class Lettore:
    """Chi legge: un ospite, un giocatore, chi dirige la gara."""

    #: Chi è entrato, o None per l'ospite.
    utente: Optional[User]
    #: Può dirigere questa gara: vede la pagina del direttore.
    gestisce: bool = False
    #: La sua iscrizione a questa gara. L'amministratore non gioca.
    iscrizione: Optional[Inscription] = None

    @classmethod
    def di(cls, utente: Any, gara: Gara) -> "Lettore":
        """Il lettore di una richiesta, da `current_user`."""
        if not utente.is_authenticated:
            return cls(utente=None)
        iscrizione = None
        if not utente.is_admin:
            iscrizione = Inscription.query.filter_by(
                gara_id=gara.id, user_id=utente.id
            ).first()
        return cls(
            utente=utente,
            gestisce=puo_gestire_gara(utente, gara.id),
            iscrizione=iscrizione,
        )

    @property
    def id(self) -> Optional[int]:
        return self.utente.id if self.utente else None

    @property
    def e_admin(self) -> bool:
        return bool(self.utente and self.utente.is_admin)
