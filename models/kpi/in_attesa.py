"""Che cosa aspetta una decisione dell'amministratore (ADR-125).

Sono le stesse code delle pagine dove si decide: qui si contano soltanto,
perché l'amministratore non debba aprirle una per una.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, List, Optional, Sequence

from sqlalchemy import func, select

from models.base import db
from models.kpi.attivita import persone_vere
from models.kpi.salute import quanti_problemi
from models.location import gestione
from models.segnalazione.service import elenco_per_amministratore
from models.status_enum import DirectorRequestStatus
from models.user.claim_request import ClaimRequest
from models.user.models import DirectorRequest, User
from models.user.role_grant_service import RoleGrantService


class Coda(Enum):
    SALUTE = "salute"
    SEGNALAZIONI = "segnalazioni"
    DIRETTORI = "direttori"
    ESAMINATORI = "esaminatori"
    GESTORI = "gestori"
    RISCATTI = "riscatti"
    EMAIL = "email"


@dataclass(frozen=True)
class InAttesa:
    coda: Coda
    quante: int
    #: Da quando aspetta la più vecchia, dove si sa.
    dal: Optional[datetime] = None


def in_attesa(amministratore: Any, riscatti: Sequence[ClaimRequest]) -> List[InAttesa]:
    """Le code non vuote, prima quelle che fanno aspettare qualcuno.

    I ``riscatti`` li passa chi chiama: chi può deciderli lo sa
    ``models/identita``, che sta sopra a questo pacchetto (ADR-098).
    """
    code = [
        InAttesa(Coda.SALUTE, quanti_problemi()),
        InAttesa(
            Coda.SEGNALAZIONI,
            sum(riga.da_decidere for riga in elenco_per_amministratore()),
        ),
        _direttori(),
        _coda(
            Coda.ESAMINATORI,
            RoleGrantService.get_pending_requests_for(amministratore),
            "requested_at",
        ),
        _coda(Coda.GESTORI, gestione.richieste_in_attesa(), "requested_at"),
        _coda(Coda.RISCATTI, riscatti, "created_at"),
        InAttesa(Coda.EMAIL, _email_da_confermare()),
    ]
    return [c for c in code if c.quante]


def _coda(coda: Coda, richieste: Sequence[Any], quando: str) -> InAttesa:
    momenti = (getattr(r, quando) for r in richieste)
    return InAttesa(
        coda, len(richieste), min((m for m in momenti if m is not None), default=None)
    )


def _direttori() -> InAttesa:
    quante, dal = db.session.execute(
        select(func.count(), func.min(DirectorRequest.requested_at)).where(
            DirectorRequest.status == DirectorRequestStatus.PENDING.value
        )
    ).one()
    return InAttesa(Coda.DIRETTORI, quante, dal)


def _email_da_confermare() -> int:
    righe = db.session.execute(select(User.id).where(User.is_verified.is_(False)))
    return len(persone_vere().keys() & set(righe.scalars()))
