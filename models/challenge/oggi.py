"""«Oggi»: la porta dell'allenamento, una cosa da fare per volta.

In cima sta **una** proposta sola: la seduta lasciata a metà, o l'ultimo
esercizio, o l'invito a sceglierne uno. Sotto, «Per te» con il motivo di ogni
riga; accanto, i giorni in cui ci si è allenati. Il catalogo e le schede hanno
la loro linguetta e qui non si ripetono. Sola lettura.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence
from zoneinfo import ZoneInfo

from flask_babel import format_date
from flask_babel import gettext as _
from flask_babel import ngettext

from utils.local_time import to_local_naive

from ..base import utc_now
from .catalog_view import (
    CatalogFilter,
    ExerciseCard,
    build_catalog,
)
from .consigli import Advice, build_advice
from .models import Challenge
from .training_service import TrainingHistoryService

#: Quante righe ha «Per te»: di più, e si torna a scegliere da un elenco.
QUANTE = 3
GIORNI = 7


@dataclass(frozen=True)
class SedutaAMeta:
    """La seduta di scheda rimasta aperta, e che cosa resta da fare."""

    id: int
    nome: str
    cominciata: object
    #: Una voce, un sì o un no, nell'ordine della scheda.
    passi: List[bool]
    restano: List[str]
    #: L'esercizio da cui si riprende: è il disegno in cima alla pagina.
    prossimo: Optional[Challenge]


@dataclass(frozen=True)
class Giorno:
    data: date
    #: «lun», «mar»: tre lettere, come sul bordo del tavolo.
    nome: str
    allenato: bool
    oggi: bool


@dataclass(frozen=True)
class Oggi:
    giorno: date
    seduta: Optional[SedutaAMeta]
    #: L'ultimo esercizio provato: in cima solo se non c'è una seduta aperta.
    riprendi: Optional[ExerciseCard]
    per_te: List[Advice]
    settimana: List[Giorno]
    catalogo_vuoto: bool

    @property
    def giorni_allenati(self) -> int:
        return sum(giorno.allenato for giorno in self.settimana)


def build_oggi(user_id: int, tz: ZoneInfo) -> Oggi:
    giorno = to_local_naive(utc_now(), tz).date()
    # Dal più provato: è l'ordine del catalogo, e serve a riempire «Per te».
    cards = build_catalog(user_id, CatalogFilter()).cards
    seduta = _seduta_a_meta(user_id)
    provate = [c for c in cards if c.mine.last_attempted_at]
    ultimo = max(provate, key=lambda c: c.mine.last_attempted_at, default=None)
    return Oggi(
        giorno=giorno,
        seduta=seduta,
        riprendi=None if seduta else ultimo,
        per_te=_per_te(user_id, cards, ultimo, con_ultimo=seduta is not None),
        settimana=_settimana(user_id, giorno, tz),
        catalogo_vuoto=not cards,
    )


def _seduta_a_meta(user_id: int) -> Optional[SedutaAMeta]:
    """Una sola, la più recente: «riprendi» è un invito, non un elenco.

    Chi ne ha due aperte le trova entrambe nella stanza delle schede.
    """
    from ..training_sheet.models import TrainingSession
    from ..training_sheet.run_view import build_run

    seduta = (
        TrainingSession.query.filter_by(user_id=user_id, ended_at=None)
        .order_by(TrainingSession.started_at.desc())
        .first()
    )
    if seduta is None:
        return None
    corsa = build_run(seduta)
    voci = corsa.steps
    return SedutaAMeta(
        id=seduta.id,
        nome=seduta.sheet.name,
        cominciata=seduta.started_at,
        passi=[voce.done for voce in voci],
        restano=[voce.label for voce in voci if not voce.done],
        prossimo=corsa.item.challenge if corsa.item else None,
    )


def _per_te(
    user_id: int,
    cards: Sequence[ExerciseCard],
    ultimo: Optional[ExerciseCard],
    *,
    con_ultimo: bool,
) -> List[Advice]:
    """I consigli col loro perché, riempiti coi più provati se sono pochi."""
    proposte: List[Advice] = []
    if ultimo is not None and con_ultimo:
        proposte.append(
            Advice(
                card=ultimo,
                kicker=_("Riprendi da qui"),
                reason=_("L'ultimo che hai provato."),
            )
        )
    proposte.extend(
        build_advice(user_id, escluso=ultimo.challenge.id if ultimo else None)
    )
    gia_qui = {p.challenge.id for p in proposte}
    if ultimo is not None:
        gia_qui.add(ultimo.challenge.id)
    proposte.extend(
        Advice(
            card=card,
            kicker=_("I più provati"),
            reason=ngettext(
                "L'ha provato %(num)s giocatore.",
                "L'hanno provato %(num)s giocatori.",
                card.popularity.players,
            ),
        )
        for card in cards
        if card.popularity.players and card.challenge.id not in gia_qui
    )
    return proposte[:QUANTE]


def _settimana(user_id: int, oggi: date, tz: ZoneInfo) -> List[Giorno]:
    from ..training_sheet.models import TrainingSession

    momenti = [
        voce["attempted_at"]
        for voce in TrainingHistoryService.get_drill_attempts(user_id)
        if voce["attempted_at"] is not None
    ]
    momenti += [
        seduta.ended_at
        for seduta in TrainingSession.query.filter(
            TrainingSession.user_id == user_id,
            # Un giorno in più: la mezzanotte di chi legge non è quella UTC.
            TrainingSession.ended_at >= utc_now() - timedelta(days=GIORNI + 1),
        )
    ]
    return ultimi_giorni(momenti, oggi, tz)


def ultimi_giorni(
    momenti: Sequence[datetime], oggi: date, tz: ZoneInfo
) -> List[Giorno]:
    """Gli ultimi sette giorni, e in quali è successo qualcosa."""
    allenati = {to_local_naive(momento, tz).date() for momento in momenti}
    return [
        Giorno(
            data=giorno,
            nome=str(format_date(giorno, "EEE")),
            allenato=giorno in allenati,
            oggi=giorno == oggi,
        )
        for giorno in (oggi - timedelta(days=n) for n in reversed(range(GIORNI)))
    ]


__all__ = ["Giorno", "Oggi", "SedutaAMeta", "build_oggi"]
