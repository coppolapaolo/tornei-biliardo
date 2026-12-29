"""Fine seduta: com'è andata, confrontata con la volta prima (ADR-067).

Una pagina che si riapre, come `models/challenge/summary_view.py`: la cifra, la
forma di oggi sopra quella della volta prima, che cosa è salito e che cosa va
ripreso, e se il gradino è superato.

Il confronto è col **prima**: includere la seduta appena chiusa nel record
direbbe «il tuo meglio» a ogni seduta migliore di niente.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from flask_babel import gettext as _

from ..grafici.radar import Radar
from .fatto import (
    Esito,
    Fatto,
    esito_della_seduta,
    fatti_della_seduta,
    minuti_della_seduta,
)
from .forze import Forza, radar_della_scheda
from .measure import SheetMeasure, value_label
from .models import TrainingEntry, TrainingSession, TrainingSheet
from .session_service import TrainingSessionService, streak_above_threshold

#: Da quanto in su un esercizio «ha fatto il salto», e da quanto in giù «va
#: ripreso», in quota dell'ottenibile. In mezzo è la differenza di un tiro.
SALTO = 0.15
CALO = 0.1


@dataclass(frozen=True)
class Row:
    """Una casella nel riepilogo: quanto oggi, quanto la volta prima."""

    numero: int
    label: str
    side: str
    value: Optional[int]
    previous: Optional[int]
    measure: SheetMeasure
    done: Optional[bool]

    @property
    def tone(self) -> str:
        """Verde se è migliorata, rosso se è peggiorata, niente se è uguale."""
        if self.value is None or self.previous is None:
            return ""
        if self.value > self.previous:
            return "ok"
        if self.value < self.previous:
            return "err"
        return ""

    @property
    def value_label(self) -> str:
        if self.measure is SheetMeasure.DONE:
            return _("fatto") if self.done else _("no")
        return value_label(self.value)

    @property
    def previous_label(self) -> str:
        return value_label(self.previous)


@dataclass(frozen=True)
class Esercizio:
    """Una voce coi lati sommati: oggi, e le volte prima dalla più recente."""

    numero: int
    nome: str
    oggi: Fatto
    prima: List[Fatto]

    @property
    def scarto(self) -> Optional[float]:
        """Di quanto è cambiato dalla volta prima, in quota dell'ottenibile."""
        if self.oggi.quota is None or not self.prima or self.prima[0].quota is None:
            return None
        return round(self.oggi.quota - self.prima[0].quota, 3)

    @property
    def salto(self) -> bool:
        return self.scarto is not None and self.scarto >= SALTO

    @property
    def massimo(self) -> bool:
        """Se non era mai andata così bene."""
        quote = [f.quota for f in self.prima if f.quota is not None]
        return bool(quote) and (self.oggi.quota or 0) > max(quote)


@dataclass(frozen=True)
class SessionSummary:
    session: TrainingSession
    sheet: TrainingSheet
    rows: List[Row]
    esercizi: List[Esercizio]
    total: int
    max_total: int
    esito: Optional[Esito]
    threshold: Optional[int]
    streak: int
    previous_best: Optional[int]
    minutes: Optional[int]

    @property
    def counts(self) -> bool:
        """Se questa seduta ha un totale da confrontare con qualcosa."""
        return self.max_total > 0

    @property
    def above(self) -> bool:
        return self.threshold is not None and self.total >= self.threshold

    @property
    def is_best(self) -> bool:
        return self.counts and (
            self.previous_best is None or self.total > self.previous_best
        )

    @property
    def salito(self) -> Optional[Esercizio]:
        """L'esercizio cresciuto di più dalla volta prima."""
        saliti = [e for e in self.esercizi if (e.scarto or 0) > 0]
        return max(saliti, key=lambda e: e.scarto or 0, default=None)

    @property
    def da_riprendere(self) -> Optional[Esercizio]:
        calati = [e for e in self.esercizi if (e.scarto or 0) <= -CALO]
        return min(calati, key=lambda e: e.scarto or 0, default=None)

    @property
    def radar(self) -> Optional[Radar]:
        return radar_della_scheda(
            [
                Forza(e.numero, e.nome, e.oggi, e.prima[0].quota if e.prima else None)
                for e in self.esercizi
            ]
        )

    @property
    def step_reached(self) -> bool:
        """Se la soglia è stata tenuta per quante sedute la scheda chiede.

        Il passaggio di livello non lo sancisce nessuno, per ora: qui si dice
        che si può chiedere. Chi conferma arriva con gli istruttori.
        """
        return (
            self.above
            and self.sheet.level is not None
            and self.streak >= (self.sheet.threshold_streak or 1)
        )


def build_summary(session: TrainingSession) -> SessionSummary:
    """Il riepilogo di una seduta. Vale anche su una seduta ancora aperta."""
    sheet = session.sheet
    prima = _sedute_prima(session)

    return SessionSummary(
        session=session,
        sheet=sheet,
        rows=_righe(session, prima),
        esercizi=_esercizi(session, prima),
        total=session.total,
        max_total=session.max_total or sheet.total_for_day(session.day),
        esito=esito_della_seduta(session),
        threshold=sheet.threshold,
        streak=streak_above_threshold(
            sheet, prima if session.is_open else [session, *prima]
        ),
        previous_best=max((s.total for s in prima), default=None),
        minutes=minuti_della_seduta(session),
    )


def _sedute_prima(session: TrainingSession) -> List[TrainingSession]:
    """Le sedute chiuse fino a questa, dalla più recente.

    Chi riapre la fine di una seduta di un mese fa la confronta con quelle che
    aveva alle spalle allora, non con quelle venute dopo.
    """
    return [
        s
        for s in TrainingSessionService.closed_sessions(
            session.sheet_id, session.user_id
        )
        if s.id != session.id
        and (session.ended_at is None or s.ended_at <= session.ended_at)
    ]


def _righe(session: TrainingSession, prima: Sequence[TrainingSession]) -> List[Row]:
    numeri = _numeri(session)
    precedenti: Dict[Tuple[int, Optional[int]], Optional[int]] = {}
    for seduta in prima:
        for e in seduta.entries:
            precedenti.setdefault((e.item_id, e.variant_id), e.value)
    return [
        Row(
            numero=numeri[entry.item_id],
            label=(
                entry.item.challenge.get_display_name()
                if entry.item and entry.item.challenge
                else _("Voce")
            ),
            side=entry.variant.label if entry.variant else "",
            value=entry.value,
            previous=precedenti.get((entry.item_id, entry.variant_id)),
            measure=entry.measure_kind,
            done=entry.done,
        )
        for entry in _in_ordine(session)
    ]


def _in_ordine(session: TrainingSession) -> List[TrainingEntry]:
    return sorted(
        session.entries,
        key=lambda e: ((e.item.position if e.item else 0), e.variant_id or 0),
    )


def _numeri(session: TrainingSession) -> Dict[int, int]:
    """Il numero della bilia di ogni voce: quello che aveva durante la seduta.

    Le voci tolte dalla scheda dopo quella sera vengono in coda.
    """
    numeri: Dict[int, int] = {}
    for voce in session.sheet.items_for_day(session.day):
        numeri[voce.id] = len(numeri) + 1
    for entry in _in_ordine(session):
        numeri.setdefault(entry.item_id, len(numeri) + 1)
    return numeri


def _esercizi(
    session: TrainingSession, prima: Sequence[TrainingSession]
) -> List[Esercizio]:
    oggi = fatti_della_seduta(session)
    storia = [fatti_della_seduta(s) for s in prima]
    numeri = _numeri(session)
    nomi = {
        e.item_id: e.item.challenge.get_display_name()
        for e in session.entries
        if e.item and e.item.challenge
    }
    return [
        Esercizio(
            numero=numeri[item_id],
            nome=nomi.get(item_id, _("Voce")),
            oggi=fatto,
            prima=[f[item_id] for f in storia if item_id in f],
        )
        for item_id, fatto in sorted(oggi.items(), key=lambda x: numeri[x[0]])
    ]


__all__ = ["Esercizio", "Row", "SessionSummary", "build_summary"]
