"""Che cosa una persona ha fatto per gli altri, letto dai fatti (ADR-108).

Tre conti per il profilo, senza soglie e senza graduatoria. Le gare dirette e
il voto stanno già in «Gare organizzate» (`models/giudizio/service.py`).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select

from models.base import db
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.direzione import titolarita
from models.competition.models import Gara, Inscription
from models.location.models import BilliardHall
from models.location.sale import ci_si_gioca
from models.organizzatore.garanzia import condizione_non_contestata
from models.status_enum import GaraStatus


@dataclass(frozen=True)
class PerLaCommunity:
    """I fatti da mostrare. Chi non ne ha non vede la sezione."""

    esordienti: int
    allenati: int
    sale: int

    def __bool__(self) -> bool:
        return bool(self.esordienti or self.allenati or self.sale)


def per_la_community(user_id: int) -> PerLaCommunity:
    return PerLaCommunity(
        esordienti=_esordienti(user_id),
        allenati=_allenati(user_id),
        sale=_sale(user_id),
    )


def _esordienti(user_id: int) -> int:
    """Quanti giocatori hanno fatto la loro prima gara in una diretta da lui.

    Contano le gare finite, vere e non contestate (ADR-093), e chi non si è
    ritirato.
    """
    ordine = func.row_number().over(
        partition_by=Inscription.user_id, order_by=(Gara.date, Gara.time, Gara.id)
    )
    gare = (
        select(Inscription.user_id, Inscription.gara_id, ordine.label("numero"))
        .join(Gara, Gara.id == Inscription.gara_id)
        .where(
            Gara.status == GaraStatus.COMPLETED.value,
            Gara.is_prova.is_(False),
            Gara.deleted_at.is_(None),
            Inscription.is_withdrawn.is_(False),
            condizione_non_contestata(),
        )
        .subquery()
    )
    dirette = titolarita()
    return _conta(
        select(func.count(gare.c.user_id.distinct()))
        .join(dirette, dirette.c.gara_id == gare.c.gara_id)
        .where(
            gare.c.numero == 1,
            gare.c.user_id != user_id,
            dirette.c.user_id == user_id,
        )
    )


def _allenati(user_id: int) -> int:
    """Quante altre persone hanno provato i suoi esercizi."""
    return _conta(
        select(func.count(ChallengeAttempt.user_id.distinct()))
        .join(Challenge, Challenge.id == ChallengeAttempt.challenge_id)
        .where(Challenge.created_by_id == user_id, ChallengeAttempt.user_id != user_id)
    )


def _sale(user_id: int) -> int:
    """Quante delle sale che ha aggiunto sono state usate per giocare."""
    return _conta(
        select(func.count(BilliardHall.id)).where(
            BilliardHall.added_by_id == user_id,
            BilliardHall.is_active.is_(True),
            ci_si_gioca(),
        )
    )


def _conta(query) -> int:
    return db.session.scalar(query) or 0
