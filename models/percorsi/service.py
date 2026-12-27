"""I percorsi di una persona: per la home, per la pagina, e quelli nascosti."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Set

from flask_babel import gettext as _

from models.base import db
from models.exceptions import NotFoundError
from models.kpi.calendario import oggi
from models.location.vicino import iscrizioni_aperte_in_zona
from models.location.zona import ZonaService
from models.percorsi.fatti import prime_volte
from models.percorsi.registro import PER_CODICE, PERCORSI, Tappa
from models.percorsi.scelta import Avanzamento, Passo, appena_fatta, prossimo_passo
from models.transaction.manager import transactional
from models.user.models import User


@dataclass(frozen=True)
class SchedaHome:
    """La scheda in home: che cosa è appena stato fatto e che cosa viene dopo."""

    fatta: Optional[Tappa]
    passo: Optional[Passo]


def avanzamenti(user_id: int) -> List[Avanzamento]:
    """Tutti i percorsi, con le tappe raggiunte da questa persona."""
    return [
        Avanzamento(
            percorso,
            {
                tappa.codice: giorno
                for tappa in percorso.tappe
                for giorno in prime_volte(tappa.raggiunta, user_id).values()
            },
        )
        for percorso in PERCORSI
    ]


def scheda_home(user: User) -> Optional[SchedaHome]:
    """None quando non resta niente da proporre: chi usa già tutto non la vede."""
    percorsi, nascosti = avanzamenti(user.id), percorsi_nascosti(user)

    def gara_in_zona() -> bool:
        zona = ZonaService.zona_di(user)
        return zona is not None and iscrizioni_aperte_in_zona(zona)

    scheda = SchedaHome(
        fatta=appena_fatta(percorsi, nascosti, oggi()),
        passo=prossimo_passo(percorsi, user.interests_list, nascosti, gara_in_zona),
    )
    return scheda if scheda.fatta or scheda.passo else None


def percorsi_nascosti(user: User) -> Set[str]:
    """I percorsi a cui la persona ha detto «Non mi interessa»."""
    return {c for c in (user.percorsi_nascosti or "").split(",") if c in PER_CODICE}


class PercorsiService:
    @staticmethod
    @transactional(domain="user")
    def nascondi(user_id: int, codice: str) -> None:
        """Toglie un percorso dalla home. Nella pagina resta."""
        _cambia_nascosti(user_id, codice, nascosto=True)

    @staticmethod
    @transactional(domain="user")
    def riprendi(user_id: int, codice: str) -> None:
        """Rimette in home un percorso nascosto."""
        _cambia_nascosti(user_id, codice, nascosto=False)


def _cambia_nascosti(user_id: int, codice: str, nascosto: bool) -> None:
    user = db.session.get(User, user_id)
    if user is None or codice not in PER_CODICE:
        raise NotFoundError(_("Questo percorso non esiste."))
    codici = percorsi_nascosti(user) - {codice}
    if nascosto:
        codici.add(codice)
    user.percorsi_nascosti = ",".join(sorted(codici)) or None
