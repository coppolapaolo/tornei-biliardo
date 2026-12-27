"""I segnali che qualcuno sta rovinando la community (ADR-100)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, Iterable, List

from sqlalchemy import select

from models.base import db
from models.competition.models import Gara
from models.giudizio.models import GaraContesa, GiudizioGara
from models.individual_match.match_models import IndividualMatch
from models.kpi.calendario import giorno_locale, lunedi
from models.segnalazione.models import SegnalazioneContenuto
from models.segnalazione.regole import PERSONE_PER_NASCONDERE
from models.segnalazione.visibilita import CONTA


@dataclass(frozen=True)
class Disturbi:
    """Per settimana, nell'ordine di quelle richieste."""

    non_ho_giocato: List[int]
    gare_contestate: List[int]
    sfide_contestate: List[int]
    #: «Segnala» su sale, gare, esercizi e nomi (ADR-109).
    segnalazioni: List[int]
    contenuti_nascosti: List[int]


def disturbi(settimane: List[date], dal: datetime) -> Disturbi:
    vere = select(Gara.id).where(Gara.is_prova.is_(False))
    return Disturbi(
        non_ho_giocato=_per_settimana(
            settimane,
            dal,
            GiudizioGara.created_at,
            GiudizioGara.non_giocata.is_(True),
            GiudizioGara.gara_id.in_(vere),
        ),
        gare_contestate=_per_settimana(
            settimane, dal, GaraContesa.avvisata_at, GaraContesa.gara_id.in_(vere)
        ),
        sfide_contestate=_per_settimana(settimane, dal, IndividualMatch.contested_at),
        segnalazioni=_per_settimana(settimane, dal, SegnalazioneContenuto.created_at),
        contenuti_nascosti=_conta(settimane, _quando_nascosti(dal)),
    )


def _quando_nascosti(dal: datetime) -> List[datetime]:
    """Il momento in cui ogni contenuto è stato nascosto, una volta o due.

    È la terza segnalazione che conta, fra quelle chiuse insieme: dopo una
    rimessa in vista si ricomincia da capo.
    """
    righe = db.session.execute(
        select(
            SegnalazioneContenuto.tipo,
            SegnalazioneContenuto.contenuto_id,
            SegnalazioneContenuto.chiusa_at,
            SegnalazioneContenuto.created_at,
        )
        .where(CONTA)
        .order_by(SegnalazioneContenuto.id)
    )
    giri: Dict[Any, List[datetime]] = {}
    for tipo, contenuto_id, chiusa_at, quando in righe:
        giri.setdefault((tipo, contenuto_id, chiusa_at), []).append(quando)
    terze = (
        giro[PERSONE_PER_NASCONDERE - 1]
        for giro in giri.values()
        if len(giro) >= PERSONE_PER_NASCONDERE
    )
    return [quando for quando in terze if quando >= dal]


def _per_settimana(
    settimane: List[date], dal: datetime, quando: Any, *condizioni: Any
) -> List[int]:
    righe = db.session.execute(select(quando).where(quando >= dal, *condizioni))
    return _conta(settimane, righe.scalars())


def _conta(settimane: List[date], quando: Iterable[datetime]) -> List[int]:
    conti = Counter(lunedi(giorno_locale(q)) for q in quando)
    return [conti[s] for s in settimane]
