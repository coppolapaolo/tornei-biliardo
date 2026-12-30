"""La pagina «Come va» di una sala, letta dal database."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Sequence, Set

from models.base import db
from models.certificazione import VISTA_PREDEFINITA
from models.competition.direzione import direzione_della_gara
from models.competition.models import Gara, Inscription
from models.kpi.presenze import Presenza, presenze_in_gara, presenze_in_sfida
from models.location.models import BilliardHall
from models.match.models import Match
from models.statistiche import sala as conti
from models.statistiche.domanda import Periodo
from models.status_enum import GaraStatus

#: Quante gare si elencano.
ULTIME_GARE = 5

MESI = {Periodo.TRE_MESI: 3, Periodo.DODICI_MESI: 12}


@dataclass(frozen=True)
class GaraOspitata:
    gara: Any
    iscritti: int
    #: Chi l'ha organizzata, se si sa.
    di: Optional[str]


@dataclass(frozen=True)
class GareOspitate:
    quante: int
    iscritti_in_media: Optional[int]
    #: Persone la cui prima partita qui è stata in una gara del periodo.
    prime_volte: int
    ultime: List[GaraOspitata]


@dataclass(frozen=True)
class PaginaSala:
    persone: conti.Persone
    frequenza: conti.Frequenza
    quando: Optional[conti.Quando]
    composizione: conti.Composizione
    tavoli: List[conti.Tavolo]
    gare: GareOspitate

    @property
    def vuota(self) -> bool:
        return not self.composizione.partite


def pagina_sala(sala: BilliardHall, periodo: Periodo, oggi: date) -> PaginaSala:
    tutte = [
        p
        for p in presenze_in_gara() + presenze_in_sfida(VISTA_PREDEFINITA)
        if p.sala_id == sala.id
    ]
    giorni = periodo.giorni
    dal = None if giorni is None else oggi - timedelta(days=giorni - 1)
    presenze = [p for p in tutte if dal is None or conti.serata(p) >= dal]
    partite = _partite_di_gara(presenze)
    usati = Counter(p.played_on_table for p in partite if p.played_on_table)
    return PaginaSala(
        persone=conti.persone(tutte, oggi, MESI.get(periodo)),
        frequenza=conti.frequenza(presenze, oggi),
        quando=conti.quando(presenze, oggi) if presenze else None,
        composizione=conti.composizione(presenze),
        tavoli=conti.tavoli(sala.get_table_names(), usati) if usati else [],
        gare=_gare_ospitate({p.gara_id for p in partite}, tutte, presenze),
    )


def _partite_di_gara(presenze: Sequence[Presenza]) -> List[Any]:
    ids = {numero for tipo, numero in (p.partita for p in presenze) if tipo == "gara"}
    return list(
        db.session.execute(
            db.select(Match.gara_id, Match.played_on_table).where(Match.id.in_(ids))
        )
    )


def _gare_ospitate(
    giocate: Set[int], tutte: Sequence[Presenza], presenze: Sequence[Presenza]
) -> GareOspitate:
    """Le gare concluse che si sono giocate qui, dalla più recente."""
    gare = list(
        db.session.scalars(
            db.select(Gara)
            .where(Gara.id.in_(giocate), Gara.status == GaraStatus.COMPLETED.value)
            .order_by(Gara.date.desc(), Gara.time.desc(), Gara.id.desc())
        )
    )
    iscritti = _iscritti([g.id for g in gare])
    nel_periodo = {p.partita for p in presenze}
    prime = conti.alla_prima_volta(tutte).values()
    return GareOspitate(
        quante=len(gare),
        iscritti_in_media=(round(sum(iscritti.values()) / len(gare)) if gare else None),
        prime_volte=sum(
            1 for p in prime if p.partita[0] == "gara" and p.partita in nel_periodo
        ),
        ultime=[
            GaraOspitata(gara, iscritti.get(gara.id, 0), _organizzatore(gara))
            for gara in gare[:ULTIME_GARE]
        ],
    )


def _iscritti(gare: List[int]) -> Dict[int, int]:
    righe = db.session.execute(
        db.select(Inscription.gara_id, db.func.count(Inscription.id))
        .where(
            Inscription.gara_id.in_(gare),
            Inscription.is_waitlist.is_(False),
            Inscription.is_withdrawn.is_(False),
        )
        .group_by(Inscription.gara_id)
    )
    return {gara_id: quanti for gara_id, quanti in righe}


def _organizzatore(gara: Any) -> Optional[str]:
    return next(
        (d.utente.username for d in direzione_della_gara(gara) if d.titolare), None
    )
