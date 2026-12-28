"""Le registrazioni di un allenamento, ridotte a quota di ciò che era ottenibile.

**Due mondi, una scala** (ADR-068). Le prove del catalogo e le caselle delle
schede sono tarate diversamente sullo *stesso esercizio*, e ADR-067 vieta di
mescolarle lì: media e record di un esercizio restano quelli del catalogo. Qui
la domanda è un'altra — «quanto bene tiro di draw?» — e non cambia a seconda di
dove il numero è stato segnato: le due fonti entrano insieme, una osservazione
per registrazione.

Entra solo ciò che ha un massimo: una prova su un esercizio senza tetto
dichiarato, i minuti e le spunte restano fuori, e si contano.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional, Tuple


@dataclass(frozen=True)
class Osservazione:
    """Una registrazione ridotta a quota di ciò che era ottenibile."""

    challenge: Any
    pct: float
    when: Any
    from_sheet: bool


def _quota(valore: Optional[int], massimo: Optional[int]) -> Optional[float]:
    """La percentuale, o ``None`` quando la scala non c'è.

    Il tetto a cento non è cosmesi: una voce a minuti si può superare, e un
    asse al 140 per cento renderebbe il radar illeggibile per tutti gli altri.
    """
    if valore is None or not massimo or massimo <= 0:
        return None
    return max(0.0, min(valore / massimo * 100, 100.0))


def _dal_catalogo(user_id: int) -> Tuple[List[Osservazione], int]:
    """Le prove del catalogo e di gara, dalla fonte unica dello storico."""
    from ..challenge.training_service import TrainingHistoryService

    osservazioni: List[Osservazione] = []
    senza_scala = 0
    for voce in TrainingHistoryService.get_drill_attempts(user_id):
        challenge = voce.get("challenge")
        if challenge is None or voce.get("attempted_at") is None:
            continue
        if voce["is_pass_fail"]:
            # Riuscita o no **è** una quota dell'ottenibile, con l'ottenibile a
            # uno. Mediata su molte prove dà la percentuale di successo, che è
            # la stessa domanda delle altre: «quanto di quello che potevi».
            quota: Optional[float] = 100.0 if voce["passed"] else 0.0
        else:
            quota = _quota(voce["score"], voce["max_score"])
        if quota is None:
            senza_scala += 1
            continue
        osservazioni.append(
            Osservazione(
                challenge=challenge,
                pct=quota,
                when=voce["attempted_at"],
                # Le prove nate in una scheda arrivano da qui (ADR-072), e
                # la riga dell'asse deve dirlo come diceva delle caselle.
                from_sheet=voce.get("source") == "sheet",
            )
        )
    return osservazioni, senza_scala


def training_days(user_id: int) -> set:
    """I **giorni** in cui ci si è allenati: una prova, o una seduta chiusa.

    Serve alla costanza (#316), che non chiede «quante prove» ma «quante
    volte»: dieci tiri in una sera sono una volta sola, e contare le
    registrazioni premierebbe chi segna fitto invece di chi torna.

    Qui entra **tutto**, anche ciò che una percentuale non ce l'ha: essersi
    allenati per venti minuti è essersi allenati. È la differenza fra questa
    domanda e quella del radar, ed è il motivo per cui non riusa le
    osservazioni.
    """
    from ..base import db
    from ..challenge.training_service import TrainingHistoryService
    from ..training_sheet.models import TrainingSession

    giorni = {
        voce["attempted_at"].date()
        for voce in TrainingHistoryService.get_drill_attempts(user_id)
        if voce.get("attempted_at") is not None
    }
    giorni |= {
        quando.date()
        for (quando,) in db.session.query(TrainingSession.ended_at)
        .filter(
            TrainingSession.user_id == user_id,
            TrainingSession.ended_at.isnot(None),
        )
        .all()
        if quando is not None
    }
    return giorni


def _dalle_schede(user_id: int) -> Tuple[List[Osservazione], int]:
    """Le caselle delle sedute **chiuse**: una seduta aperta è quella in corso.

    Una casella fatta di prove (ADR-072) **non** si conta: le sue prove sono
    già entrate dal catalogo, una osservazione ciascuna, e contarla ancora
    sarebbe contarla due volte. Restano le caselle senza prove — fatto, vinte,
    minuti, e quelle scritte prima che le prove esistessero.
    """
    from sqlalchemy.orm import joinedload, selectinload

    from ..base import db
    from ..training_sheet.measure import SheetMeasure
    from ..training_sheet.models import (
        TrainingEntry,
        TrainingSession,
        TrainingSheetItem,
    )

    righe = (
        db.session.query(TrainingEntry)
        .join(TrainingSession, TrainingEntry.session_id == TrainingSession.id)
        .options(
            joinedload(TrainingEntry.session),
            joinedload(TrainingEntry.item).joinedload(TrainingSheetItem.challenge),
            selectinload(TrainingEntry.attempts),
        )
        .filter(
            TrainingSession.user_id == user_id,
            TrainingSession.ended_at.isnot(None),
        )
        .all()
    )

    osservazioni: List[Osservazione] = []
    senza_scala = 0
    for entry in righe:
        voce = entry.item
        challenge = getattr(voce, "challenge", None)
        if challenge is None:
            continue
        if entry.attempts:
            continue
        misura = entry.measure_kind
        if misura is SheetMeasure.SCORE:
            # Il massimo lo dice l'esercizio, come nel catalogo: è la stessa
            # prova, segnata dentro una scheda.
            quota = _quota(entry.value, challenge.max_score)
        elif misura.caps_value:
            # Riusciti e partite vinte: il «su quanto» è quello **di quella
            # sera**, copiato sulla casella (ADR-067). Rileggerlo dalla voce di
            # oggi rifarebbe i conti su una scheda che nel frattempo è cambiata.
            quota = _quota(entry.value, entry.target_amount)
        else:
            quota = None
        if quota is None:
            senza_scala += 1
            continue
        osservazioni.append(
            Osservazione(
                challenge=challenge,
                pct=quota,
                when=entry.session.ended_at,
                from_sheet=True,
            )
        )
    return osservazioni, senza_scala


def osservazioni_di(user_id: int) -> Tuple[List[Osservazione], int]:
    """Tutte le osservazioni di una persona, e quante registrazioni restano fuori."""
    catalogo, fuori_catalogo = _dal_catalogo(user_id)
    schede, fuori_schede = _dalle_schede(user_id)
    return catalogo + schede, fuori_catalogo + fuori_schede


__all__ = ["Osservazione", "osservazioni_di", "training_days"]
