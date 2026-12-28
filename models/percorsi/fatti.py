"""Quando una persona ha raggiunto una tappa, letto dai fatti (ADR-107).

Ogni funzione prende una persona, o nessuna per averle tutte, e torna i giorni
in cui il fatto è avvenuto. La home chiede di una persona, la pagina dei KPI di
tutte: la domanda è scritta una volta sola.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from sqlalchemy import func, select

from models.base import db
from models.certificazione import Vista
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.direzione import titolarita
from models.competition.models import Gara, Inscription
from models.giudizio.models import GiudizioGara
from models.kpi.calendario import giorno_locale
from models.kpi.presenze import presenze_in_gara, presenze_in_sfida
from models.organizzatore.garanzia import (
    GIUDIZI_PER_ESSERE_GARANTE,
    condizione_non_contestata,
)
from models.status_enum import GaraStatus
from models.tpa.models import TpaReferto
from models.training_sheet.models import TrainingSession
from models.user.models import User
from models.user.role_enum import GrantableRole
from models.user.role_grant import RoleGrant

#: Chi, e in che giorno.
Fatti = Iterable[Tuple[int, date]]
Lettore = Callable[[Optional[int]], Fatti]


def prime_volte(leggi: Lettore, user_id: Optional[int] = None) -> Dict[int, date]:
    """Il primo giorno di ogni persona."""
    prime: Dict[int, date] = {}
    for chi, giorno in leggi(user_id):
        prime[chi] = min(giorno, prime.get(chi, giorno))
    return prime


def _di_tabella(chi: Any, quando: Any, *condizioni: Any) -> Lettore:
    """Il primo fatto di ogni persona, quando sta in una tabella sola."""

    def leggi(user_id: Optional[int]) -> Fatti:
        query = select(chi, func.min(quando)).where(chi.isnot(None), *condizioni)
        return _giorni(query.group_by(chi), chi, user_id)

    return leggi


def _giorni(query: Any, chi: Any, user_id: Optional[int]) -> Fatti:
    if user_id is not None:
        query = query.where(chi == user_id)
    return [(uid, giorno_locale(quando)) for uid, quando in db.session.execute(query)]


# ── Gioca ───────────────────────────────────────────────────────────────────

#: Il giorno in cui si scrive la città non è salvato. La chiede l'iscrizione,
#: quindi vale quello.
citta_detta = _di_tabella(User.id, User.created_at, func.trim(User.home_city) != "")

_GARE_VERE = select(Gara.id).where(Gara.is_prova.is_(False), Gara.deleted_at.is_(None))

#: Le iscrizioni più vecchie non dicono quando sono nate: vale il giorno della gara.
_giorno_della_gara = (
    select(Gara.date).where(Gara.id == Inscription.gara_id).scalar_subquery()
)

iscrizione = _di_tabella(
    Inscription.user_id,
    func.coalesce(Inscription.created_at, _giorno_della_gara),
    Inscription.gara_id.in_(_GARE_VERE),
)


def gara_giocata(user_id: Optional[int]) -> Fatti:
    return ((p.user_id, p.giorno) for p in presenze_in_gara(user_id=user_id))


# ── Sfida ───────────────────────────────────────────────────────────────────


def sfida_registrata(user_id: Optional[int]) -> Fatti:
    return _sfide(Vista.TUTTE, user_id)


def sfida_confermata(user_id: Optional[int]) -> Fatti:
    return _sfide(Vista.CONFERMATE, user_id)


def _sfide(vista: Vista, user_id: Optional[int]) -> Fatti:
    return ((p.user_id, p.giorno) for p in presenze_in_sfida(vista, user_id=user_id))


referto_tenuto = _di_tabella(
    TpaReferto.compiler_id, TpaReferto.closed_at, TpaReferto.closed_at.isnot(None)
)

# ── Allenati ────────────────────────────────────────────────────────────────

esercizio_provato = _di_tabella(ChallengeAttempt.user_id, ChallengeAttempt.attempted_at)


def esercizio_rifatto(user_id: Optional[int]) -> Fatti:
    """Il secondo giorno in cui si è fatto lo stesso esercizio."""
    query = select(
        ChallengeAttempt.user_id,
        ChallengeAttempt.challenge_id,
        ChallengeAttempt.attempted_at,
    )
    if user_id is not None:
        query = query.where(ChallengeAttempt.user_id == user_id)
    giorni: Dict[Tuple[int, int], Set[date]] = defaultdict(set)
    for chi, esercizio, quando in db.session.execute(query):
        giorni[chi, esercizio].add(giorno_locale(quando))
    return ((chi, sorted(g)[1]) for (chi, _es), g in giorni.items() if len(g) > 1)


scheda_seguita = _di_tabella(TrainingSession.user_id, TrainingSession.started_at)

# ── Organizza ───────────────────────────────────────────────────────────────


def gara_creata(user_id: Optional[int]) -> Fatti:
    return _gare_di(user_id, Gara.created_at)


def gara_conclusa(user_id: Optional[int]) -> Fatti:
    """Portata a termine, e non contestata (ADR-093).

    Le gare finite prima del 2026-12-20 non hanno l'ora della conclusione:
    vale il giorno della gara.
    """
    return _gare_di(
        user_id,
        func.coalesce(Gara.completed_at, Gara.date),
        Gara.status == GaraStatus.COMPLETED.value,
        condizione_non_contestata(),
    )


def primi_giudizi(user_id: Optional[int]) -> Fatti:
    """Il giorno del giudizio che fa diventare garanti (ADR-093)."""
    chi = titolarita()
    query = (
        select(chi.c.user_id, GiudizioGara.created_at)
        .join(Gara, Gara.id == chi.c.gara_id)
        .join(GiudizioGara, GiudizioGara.gara_id == Gara.id)
        .where(
            Gara.is_prova.is_(False),
            Gara.deleted_at.is_(None),
            GiudizioGara.non_giocata.is_(False),
            condizione_non_contestata(),
        )
    )
    ricevuti: Dict[int, List[date]] = defaultdict(list)
    for uid, giorno in _giorni(query, chi.c.user_id, user_id):
        ricevuti[uid].append(giorno)
    quinto = GIUDIZI_PER_ESSERE_GARANTE
    return (
        (uid, sorted(giorni)[quinto - 1])
        for uid, giorni in ricevuti.items()
        if len(giorni) >= quinto
    )


def _gare_di(user_id: Optional[int], quando: Any, *condizioni: Any) -> Fatti:
    chi = titolarita()
    query = (
        select(chi.c.user_id, func.min(func.datetime(quando)))
        .join(Gara, Gara.id == chi.c.gara_id)
        .where(Gara.is_prova.is_(False), Gara.deleted_at.is_(None), *condizioni)
        .group_by(chi.c.user_id)
    )
    if user_id is not None:
        query = query.where(chi.c.user_id == user_id)
    return [
        (uid, giorno_locale(datetime.fromisoformat(primo)))
        for uid, primo in db.session.execute(query)
        if primo
    ]


# ── Insegna ─────────────────────────────────────────────────────────────────

esercizio_creato = _di_tabella(Challenge.created_by_id, Challenge.created_at)


def esercizio_provato_da_altri(user_id: Optional[int]) -> Fatti:
    chi = Challenge.created_by_id
    query = (
        select(chi, func.min(ChallengeAttempt.attempted_at))
        .join(ChallengeAttempt, ChallengeAttempt.challenge_id == Challenge.id)
        .where(chi.isnot(None), ChallengeAttempt.user_id != chi)
        .group_by(chi)
    )
    return _giorni(query, chi, user_id)


istruttore = _di_tabella(
    RoleGrant.user_id,
    RoleGrant.granted_at,
    RoleGrant.role == GrantableRole.INSTRUCTOR.value,
    RoleGrant.revoked_at.is_(None),
)
