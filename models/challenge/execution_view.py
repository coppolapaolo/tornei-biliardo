"""La cornice di esecuzione di un esercizio: ciò che si vede mentre ci si allena.

Sola lettura. La pagina dell'allenamento (``challenge/training.html``) è una
cornice con tre posti fissi — il disegno dell'esercizio, **come sta andando**,
i comandi agganciati in basso — e ogni modo di registrare ci mette i suoi
comandi. Questo modulo riempie il posto di mezzo.

«Le prove di oggi» **non** è un'entità: è una finestra sull'ora delle prove,
nel fuso di chi legge (ADR-043). Per questo la modalità a punteggio entra nella
cornice senza toccare i dati, e chi chiude il browser a metà non lascia
indietro niente da ripulire.

Il confronto è sempre **con se stessi, e con il prima**: la media è quella
delle prove fino a ieri. Una media che contenesse le prove di oggi si
muoverebbe insieme a loro, e «sei sopra la tua media» diventerebbe quasi
impossibile da dire proprio la sera in cui è più vero.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import List, Optional, Sequence
from zoneinfo import ZoneInfo

from flask_babel import gettext as _
from flask_babel import ngettext

from models.base import utc_now
from models.grafici.biglie import Biglie, Bilia, biglie
from utils.local_time import to_local_naive, to_utc_naive

from .models import Challenge, ChallengeAttempt


@dataclass(frozen=True)
class TodayAttempt:
    """Una prova di oggi, con quello che serve a raccontarla."""

    id: int
    attempted_at: datetime
    score: Optional[int]
    passed: Optional[bool]
    variant: Optional[str]


@dataclass(frozen=True)
class NuovoRecord:
    valore: int
    #: Il record battuto, e quando era stato fatto.
    prima: int
    del_giorno: date


@dataclass(frozen=True)
class ExecutionProgress:
    """Il posto di mezzo della cornice: titolo, bilie, frase."""

    kicker: str
    #: La cifra di oggi: la media, o quante sono riuscite. ``None`` senza prove.
    figure: Optional[str]
    sentence: str
    #: Le prove di oggi e i posti delle prossime.
    grafico: Biglie
    #: Il nome della linea tratteggiata.
    solito: Optional[str]
    average: Optional[float]
    best: Optional[int]
    record: Optional[NuovoRecord]
    #: Dalla più recente.
    today: List[TodayAttempt] = field(default_factory=list)


#: Quanto è lunga la fila delle bilie quando la serata comincia.
_POSTI = 6


def decimal_label(valore: float) -> str:
    """Un decimale, con la virgola di chi legge, e niente «,0» in coda."""
    testo = f"{valore:.1f}"
    if testo.endswith(".0"):
        return testo[:-2]
    return testo.replace(".", _(","))


def _start_of_today_utc(tz: ZoneInfo, now: datetime) -> datetime:
    """La mezzanotte di chi legge, riportata in UTC naive come la tiene il DB."""
    oggi = to_local_naive(now, tz).date()
    return to_utc_naive(datetime.combine(oggi, time.min), tz)


def build_progress(
    challenge: Challenge,
    user_id: int,
    *,
    tz: ZoneInfo,
    now: Optional[datetime] = None,
) -> ExecutionProgress:
    """Come sta andando, per chi sta guardando questo esercizio adesso."""
    adesso = now or utc_now()
    da = _start_of_today_utc(tz, adesso)

    prove = (
        ChallengeAttempt.query.filter_by(
            user_id=user_id, challenge_id=challenge.id, completed=True
        )
        .order_by(ChallengeAttempt.attempted_at.asc(), ChallengeAttempt.id.asc())
        .all()
    )
    di_oggi = [p for p in prove if p.attempted_at and p.attempted_at >= da]
    di_prima = [p for p in prove if not (p.attempted_at and p.attempted_at >= da)]

    oggi = [
        TodayAttempt(
            id=p.id,
            attempted_at=p.attempted_at,
            score=p.score,
            passed=p.passed,
            variant=p.variant.label if p.variant else None,
        )
        for p in reversed(di_oggi)
    ]
    kicker = (
        ngettext("Oggi, %(num)s prova", "Oggi, %(num)s prove", len(oggi))
        if oggi
        else _("Oggi")
    )
    if challenge.pass_fail_only:
        return _pass_fail_progress(challenge, di_oggi, di_prima, kicker, oggi)
    return _score_progress(challenge, di_oggi, di_prima, kicker, oggi, tz)


def bilie_delle_prove(
    challenge: Challenge,
    valori: Sequence[int],
    solito: Optional[float],
    record: Optional[NuovoRecord],
    *,
    posti: int = 0,
) -> Biglie:
    """Una bilia per prova, alla quota del suo valore."""
    netto = challenge.pass_fail_only
    cima = 1 if netto else (challenge.max_score or max([*valori, solito or 0, 1]))
    # Il record si accende una volta sola, l'ultima in cui è stato toccato.
    d_oro = (
        max(n for n, v in enumerate(valori) if v == record.valore) if record else None
    )
    return biglie(
        [
            Bilia(
                scritta=("✓" if v else "✗") if netto else str(v),
                quota=v / cima,
                oro=n == d_oro,
            )
            for n, v in enumerate(valori)
        ],
        None if solito is None else solito / cima,
        posti=posti,
    )


def _score_progress(challenge, di_oggi, di_prima, kicker, oggi, tz):
    prima = [p for p in di_prima if p.score is not None]
    punteggi_prima = [p.score for p in prima]
    punteggi_oggi = [p.score for p in di_oggi if p.score is not None]
    tutti = punteggi_prima + punteggi_oggi

    media = sum(punteggi_prima) / len(punteggi_prima) if punteggi_prima else None
    migliore = max(tutti) if tutti else None
    record = _nuovo_record(prima, punteggi_oggi, tz)
    return ExecutionProgress(
        kicker=kicker,
        figure=(
            _("media %(n)s", n=decimal_label(sum(punteggi_oggi) / len(punteggi_oggi)))
            if punteggi_oggi
            else None
        ),
        sentence=_score_sentence(punteggi_oggi, media, migliore),
        grafico=bilie_delle_prove(
            challenge, punteggi_oggi, media, record, posti=_POSTI
        ),
        solito=(
            None if media is None else _("di solito %(n)s", n=decimal_label(media))
        ),
        average=media,
        best=migliore,
        record=record,
        today=oggi,
    )


def _nuovo_record(prima, oggi: List[int], tz: ZoneInfo) -> Optional[NuovoRecord]:
    """Il record battuto oggi. La prima volta non batte niente."""
    if not prima or not oggi:
        return None
    vecchio = max(prima, key=lambda p: (p.score, p.attempted_at or datetime.min))
    if max(oggi) <= vecchio.score or vecchio.attempted_at is None:
        return None
    return NuovoRecord(
        max(oggi), vecchio.score, to_local_naive(vecchio.attempted_at, tz).date()
    )


def _score_sentence(oggi: List[int], media: Optional[float], record) -> str:
    if record is None:
        return _("È la tua prima prova su questo esercizio.")
    coda = _("Record: %(best)s.", best=record)
    if not oggi or media is None:
        return coda

    sopra = 0
    for punteggio in reversed(oggi):
        if punteggio <= media:
            break
        sopra += 1
    if sopra:
        testa = ngettext(
            "Sei sopra la tua media da %(num)s prova.",
            "Sei sopra la tua media da %(num)s prove.",
            sopra,
        )
    elif oggi[-1] == media:
        testa = _("L'ultima prova è sulla tua media.")
    else:
        testa = _("L'ultima prova è sotto la tua media.")
    return f"{testa} {coda}"


def _pass_fail_progress(challenge, di_oggi, di_prima, kicker, oggi):
    esiti_oggi = [1 if p.passed else 0 for p in di_oggi]
    esiti_prima = [1 if p.passed else 0 for p in di_prima]
    quota = sum(esiti_prima) / len(esiti_prima) if esiti_prima else None

    if not esiti_oggi and not esiti_prima:
        frase = _("È la tua prima prova su questo esercizio.")
    elif not esiti_oggi:
        frase = ngettext(
            "Finora %(num)s riuscita su %(n)s.",
            "Finora %(num)s riuscite su %(n)s.",
            sum(esiti_prima),
            n=len(esiti_prima),
        )
    else:
        frase = ngettext(
            "Oggi %(num)s riuscita su %(n)s.",
            "Oggi %(num)s riuscite su %(n)s.",
            sum(esiti_oggi),
            n=len(esiti_oggi),
        )

    return ExecutionProgress(
        kicker=kicker,
        figure=(
            _("%(n)s su %(tot)s", n=sum(esiti_oggi), tot=len(esiti_oggi))
            if esiti_oggi
            else None
        ),
        sentence=frase,
        grafico=bilie_delle_prove(challenge, esiti_oggi, quota, None, posti=_POSTI),
        solito=(
            None if quota is None else _("di solito %(n)s%%", n=round(quota * 100))
        ),
        average=quota,
        best=None,
        record=None,
        today=oggi,
    )


__all__ = [
    "ExecutionProgress",
    "NuovoRecord",
    "TodayAttempt",
    "bilie_delle_prove",
    "build_progress",
    "decimal_label",
]
