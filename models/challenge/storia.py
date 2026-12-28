"""La storia di un giocatore su un esercizio: che cosa mostra la sua pagina.

Sola lettura. Le prove vengono da `TrainingHistoryService`, la stessa fonte
dello storico: catalogo, schede e gare insieme, perché al tavolo sono lo stesso
gesto. La geometria del grafico sta in `models/grafici/scala.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from itertools import groupby
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

from flask_babel import format_date
from flask_babel import gettext as _

from models.grafici.scala import MEDIA_DI, Scala, Segno, scala
from utils.local_time import to_local_naive

from .difficulty import Difficolta, peers
from .execution_view import decimal_label
from .models import Challenge
from .training_service import TrainingHistoryService

#: Quante prove entrano nel grafico: di più, sul telefono i punti si toccano.
MAX_PUNTI = 40
#: Con una o due prove non c'è un andamento da guardare: basta la cifra.
MIN_PUNTI = 3
#: Per dire se si è migliorati servono due gruppi di cinque che non si toccano.
MIN_PER_IL_CAMBIO = 2 * MEDIA_DI


@dataclass(frozen=True)
class Storia:
    """Com'è andato chi guarda, dalla prova più recente alla più vecchia."""

    prove: List[Dict[str, Any]]
    #: Su quante delle ultime prove è fatta `cifra`: al più cinque.
    contate: int = 0
    #: La media delle ultime prove, o quante sono riuscite. ``None`` senza esiti.
    cifra: Optional[str] = None
    #: Quanto è cambiata la cifra rispetto alle prime cinque prove.
    cambio: Optional[float] = None
    record: Optional[int] = None
    dal: Optional[date] = None
    grafico: Optional[Scala] = None

    @property
    def provato(self) -> bool:
        return bool(self.prove)

    @property
    def cambio_scritto(self) -> str:
        """«+1,6» o «−0,4», col segno sempre scritto."""
        valore = self.cambio or 0
        return ("+" if valore > 0 else "−") + decimal_label(abs(valore))


@dataclass(frozen=True)
class Confronto:
    """A quanto arrivano gli altri, nella stessa unità della propria cifra."""

    titolo: str
    giocatori: int
    cifra: str


def _prove_del_giocatore(challenge: Challenge, user_id: int) -> List[Dict[str, Any]]:
    """Tutte le prove del giocatore su questo esercizio, dalla più recente."""
    return [
        voce
        for voce in TrainingHistoryService.get_drill_attempts(user_id)
        if voce["challenge_id"] == challenge.id
    ]


def prove_per_mese(
    challenge: Challenge, user_id: int, tz: ZoneInfo
) -> List[Tuple[date, List[Dict[str, Any]]]]:
    """Le stesse prove raccolte per mese: il primo del mese e le sue prove."""
    datate = [
        (to_local_naive(voce["attempted_at"], tz).date().replace(day=1), voce)
        for voce in _prove_del_giocatore(challenge, user_id)
        if voce["attempted_at"] is not None
    ]
    return [
        (mese, [voce for _mese, voce in gruppo])
        for mese, gruppo in groupby(datate, key=lambda coppia: coppia[0])
    ]


def storia(challenge: Challenge, user_id: int, tz: ZoneInfo) -> Storia:
    prove = _prove_del_giocatore(challenge, user_id)
    fatte = [
        (to_local_naive(voce["attempted_at"], tz).date(), valore, voce)
        for voce in reversed(prove)
        if voce["attempted_at"] is not None
        and (valore := _valore(challenge, voce)) is not None
    ]
    if not fatte:
        return Storia(prove=prove)

    valori = [valore for _giorno, valore, _voce in fatte]
    ultime = valori[-MEDIA_DI:]
    record = None if challenge.pass_fail_only else max(valori)
    return Storia(
        prove=prove,
        contate=len(ultime),
        cifra=(
            str(sum(ultime))
            if challenge.pass_fail_only
            else decimal_label(sum(ultime) / len(ultime))
        ),
        cambio=_cambio(challenge, fatte),
        record=record,
        dal=fatte[0][0],
        grafico=_grafico(challenge, fatte, record),
    )


def _valore(challenge: Challenge, voce: Dict[str, Any]) -> Optional[int]:
    if challenge.pass_fail_only:
        return None if voce["passed"] is None else int(voce["passed"])
    return voce["score"]


def _cambio(challenge: Challenge, fatte: Sequence[tuple]) -> Optional[float]:
    """Le ultime cinque contro le prime cinque, se sono di sere diverse."""
    if len(fatte) < MIN_PER_IL_CAMBIO or fatte[0][0] == fatte[-1][0]:
        return None
    valori = [valore for _giorno, valore, _voce in fatte]
    scarto = sum(valori[-MEDIA_DI:]) - sum(valori[:MEDIA_DI])
    cambio = scarto if challenge.pass_fail_only else round(scarto / MEDIA_DI, 1)
    return cambio or None


def _grafico(
    challenge: Challenge, fatte: Sequence[tuple], record: Optional[int]
) -> Optional[Scala]:
    if len(fatte) < MIN_PUNTI:
        return None
    ultime = fatte[-MAX_PUNTI:]
    cima = _cima(challenge, record)
    # Il record si accende una volta sola, sull'ultima prova che l'ha toccato.
    d_oro = max(
        (n for n, (_giorno, valore, _voce) in enumerate(ultime) if valore == record),
        default=None,
    )
    return scala(
        [
            Segno(
                giorno=giorno,
                quota=min(valore / cima, 1.0),
                testo=_racconta(challenge, giorno, voce),
                record=n == d_oro,
            )
            for n, (giorno, valore, voce) in enumerate(ultime)
        ],
        in_fila=True,
    )


def _cima(challenge: Challenge, record: Optional[int]) -> int:
    """Il fondoscala: il massimo dell'esercizio o, se non c'è, il proprio record."""
    if challenge.pass_fail_only:
        return 1
    return challenge.max_score or record or 1


def _racconta(challenge: Challenge, giorno: date, voce: Dict[str, Any]) -> str:
    """La frase di un punto toccato: «4 nov: 6 su 10 · destra»."""
    if challenge.pass_fail_only:
        esito = _("riuscita") if voce["passed"] else _("non riuscita")
    elif challenge.max_score:
        esito = _("%(n)s su %(max)s", n=voce["score"], max=challenge.max_score)
    else:
        esito = str(voce["score"])
    frase = f"{format_date(giorno, 'd MMM y')}: {esito}"
    return f"{frase} · {voce['variant']}" if voce["variant"] else frase


def confronto(
    challenge: Challenge, user_id: int, difficolta: Difficolta
) -> Optional[Confronto]:
    """Chi ha la tua forza, o in mancanza chiunque l'abbia provato."""
    pari = peers(challenge, user_id)
    if pari is not None:
        return Confronto(
            titolo=_("Chi ha la tua forza"),
            giocatori=pari.players,
            cifra=_quota_scritta(challenge, pari.quota),
        )
    if difficolta.has_estimate and difficolta.quota is not None:
        return Confronto(
            titolo=_("Chi l'ha provato"),
            giocatori=difficolta.players,
            cifra=_quota_scritta(challenge, difficolta.quota),
        )
    return None


def _quota_scritta(challenge: Challenge, quota: int) -> str:
    if challenge.pass_fail_only or not challenge.max_score:
        return f"{quota}%"
    return decimal_label(quota * challenge.max_score / 100)


__all__ = ["Confronto", "Storia", "confronto", "prove_per_mese", "storia"]
