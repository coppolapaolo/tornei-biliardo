"""Le gare dirette da una persona, lette dal database in poche query."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time
from typing import Dict, List, Optional, Tuple

from models.base import db
from models.competition.models import Gara, Inscription
from models.giudizio.models import GiudizioGara
from models.giudizio.service import condizione_gare_organizzate
from models.match.models import Match
from models.statistiche.direzioni import GaraDiretta
from models.statistiche.domanda import Domanda
from models.status_enum import GaraStatus, MatchStatus
from utils.local_time import to_local_naive

_MEZZANOTTE = time.min


def ha_diretto(user_id: int) -> bool:
    """Se la persona ha portato a termine almeno una gara sua."""
    return bool(
        db.session.scalar(
            db.select(
                db.exists().where(
                    condizione_gare_organizzate(user_id),
                    Gara.status == GaraStatus.COMPLETED.value,
                    Gara.deleted_at.is_(None),
                )
            )
        )
    )


def gare_dirette(domanda: Domanda) -> List[GaraDiretta]:
    """Le gare concluse di cui la persona è titolare, dalla più vecchia."""
    gare = list(
        db.session.scalars(
            db.select(Gara)
            .where(
                condizione_gare_organizzate(domanda.user_id),
                Gara.status == GaraStatus.COMPLETED.value,
            )
            .order_by(Gara.date, Gara.time, Gara.id)
        )
    )
    giorni = {gara.id: gara.date for gara in gare}
    iscrizioni = _iscrizioni(giorni)
    orari = _orari(giorni, domanda)
    voti = _voti(giorni)
    dirette = []
    for gara in gare:
        dentro = [i for i in iscrizioni[gara.id] if not i.is_waitlist]
        orario, partite = orari.get(gara.id, (None, ()))
        dirette.append(
            GaraDiretta(
                gara_id=gara.id,
                nome=gara.display_name,
                giorno=gara.date,
                finale=gara.is_playoff,
                iscritti=frozenset(i.user_id for i in dentro),
                anticipi=tuple(
                    (gara.date - domanda.giorno(i.created_at)).days
                    for i in dentro
                    if i.created_at is not None
                ),
                ritirati=sum(1 for i in dentro if i.is_forfeit),
                in_attesa=len(iscrizioni[gara.id]) - len(dentro),
                orario=orario,
                partite=partite,
                voti=tuple(voti[gara.id]),
            )
        )
    return dirette


def _iscrizioni(giorni: Dict[int, date]) -> Dict[int, list]:
    per_gara = defaultdict(list)
    for riga in db.session.execute(
        db.select(
            Inscription.gara_id,
            Inscription.user_id,
            Inscription.created_at,
            Inscription.is_waitlist,
            Inscription.is_forfeit,
        ).where(Inscription.gara_id.in_(giorni), Inscription.is_withdrawn.is_(False))
    ):
        per_gara[riga.gara_id].append(riga)
    return per_gara


def _orari(
    giorni: Dict[int, date], domanda: Domanda
) -> Dict[int, Tuple[Optional[Tuple[int, int]], Tuple[int, ...]]]:
    """Per ogni gara, inizio e fine della serata e quanto è durata ogni partita."""
    partite = defaultdict(list)
    for gara_id, inizio, fine in db.session.execute(
        db.select(Match.gara_id, Match.started_at, Match.ended_at).where(
            Match.gara_id.in_(giorni),
            Match.is_bye.is_(False),
            Match.started_at.isnot(None),
            Match.ended_at.isnot(None),
            Match.status.in_(MatchStatus.finished_values()),
        )
    ):
        partite[gara_id].append((inizio, fine))

    def minuti(gara_id: int, quando: datetime) -> int:
        mezzanotte = datetime.combine(giorni[gara_id], _MEZZANOTTE)
        locale = to_local_naive(quando, domanda.fuso)
        return round((locale - mezzanotte).total_seconds() / 60)

    return {
        gara_id: (
            (
                minuti(gara_id, min(inizio for inizio, _fine in righe)),
                minuti(gara_id, max(fine for _inizio, fine in righe)),
            ),
            tuple(round((f - i).total_seconds() / 60) for i, f in righe),
        )
        for gara_id, righe in partite.items()
    }


def _voti(giorni: Dict[int, date]) -> Dict[int, List[int]]:
    per_gara = defaultdict(list)
    for gara_id, voto in db.session.execute(
        db.select(GiudizioGara.gara_id, GiudizioGara.voto).where(
            GiudizioGara.gara_id.in_(giorni), GiudizioGara.non_giocata.is_(False)
        )
    ):
        per_gara[gara_id].append(voto)
    return per_gara
