"""La sezione Allenamento: quanto si è cambiati, dove si è forti, i record."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from flask_babel import format_decimal
from flask_babel import gettext as _
from flask_babel import ngettext

from models.andamento import Andamento, AxisRow, Cambio, Finestra, build_andamento
from models.base import db, utc_now
from models.challenge.training_service import TrainingHistoryService
from models.challenge.vocabulary import CategoryAxis
from models.grafici.pendenza import Pendenza, pendenza
from models.grafici.radar import Radar, Voce, radar
from models.percorsi.settimane import istanti_di_allenamento
from models.statistiche.domanda import Domanda
from models.training_sheet.models import TrainingSession

#: Quanti esercizi in salita e quanti record si mostrano.
IN_SALITA = 3
RECORD = 5
#: Una seduta più lunga è stata dimenticata aperta: le sue ore non contano.
SEDUTA_PIU_LUNGA = timedelta(hours=8)


@dataclass(frozen=True)
class Salita:
    """Un esercizio in cui si è migliorati."""

    cambio: Cambio
    disegno: Pendenza
    frase: str


@dataclass(frozen=True)
class Record:
    """Un punteggio mai raggiunto prima, o un esame superato."""

    nome: str
    giorno: date
    cifra: str
    #: Il record battuto; ``None`` per un esame.
    prima_era: Optional[int] = None
    challenge_id: Optional[int] = None


@dataclass(frozen=True)
class Allenamento:
    andamento: Andamento
    radar: Optional[Radar]
    salite: List[Salita]
    record: List[Record]
    giorni: int
    prove: int
    ore: int


def sezione_allenamento(domanda: Domanda, asse: CategoryAxis) -> Allenamento:
    andamento = build_andamento(
        domanda.user_id, Finestra(domanda.dal_istante, utc_now()), asse
    )
    prove = TrainingHistoryService.get_drill_attempts(domanda.user_id)
    return Allenamento(
        andamento=andamento,
        radar=radar([_voce(riga) for riga in andamento.radar_rows]),
        salite=[_salita(c) for c in andamento.confronto.saliti[:IN_SALITA]],
        record=_record(domanda, prove),
        giorni=len(giorni_di_allenamento(domanda)),
        prove=sum(_nel_periodo(domanda, voce["attempted_at"]) for voce in prove),
        ore=_ore(domanda),
    )


def giorni_di_allenamento(domanda: Domanda) -> Set[date]:
    return {
        domanda.giorno(istante)
        for istante in istanti_di_allenamento(domanda.user_id, domanda.dal_istante)
    }


def _nel_periodo(domanda: Domanda, quando: Optional[datetime]) -> bool:
    return quando is not None and domanda.comprende(domanda.giorno(quando))


# ── le abilità ──────────────────────────────────────────────────────────────
def _voce(riga: AxisRow) -> Voce:
    return Voce(
        nome=riga.label,
        adesso=riga.pct,
        prima=riga.pct_before,
        cifra="" if riga.is_thin else f"{riga.pct}%",
        testo=_frase(riga),
    )


def _frase(riga: AxisRow) -> str:
    prove = ngettext("%(num)s prova", "%(num)s prove", riga.count)
    if riga.is_thin:
        return _(
            "%(voce)s: %(prove)s, ancora poche per un numero",
            voce=riga.label,
            prove=prove,
        )
    pezzi = [f"{riga.label}: {riga.pct}%"]
    if riga.delta is not None:
        pezzi.append(_("%(delta)s sugli stessi esercizi", delta=f"{riga.delta:+d}"))
    pezzi.append(prove)
    if riga.sheet_count:
        pezzi.append(
            ngettext("%(num)s da una scheda", "%(num)s dalle schede", riga.sheet_count)
        )
    return " · ".join(pezzi)


def _salita(cambio: Cambio) -> Salita:
    challenge = cambio.challenge
    massimo = None if challenge.pass_fail_only else challenge.max_score
    if massimo:
        frase = _(
            "da %(prima)s a %(adesso)s su %(massimo)s",
            prima=format_decimal(cambio.prima * massimo / 100, "0.#"),
            adesso=format_decimal(cambio.adesso * massimo / 100, "0.#"),
            massimo=massimo,
        )
    else:
        frase = _(
            "riesce il %(adesso)s%% delle volte, prima il %(prima)s%%",
            prima=round(cambio.prima),
            adesso=round(cambio.adesso),
        )
    return Salita(cambio, pendenza(cambio.prima, cambio.adesso), frase)


# ── i record ────────────────────────────────────────────────────────────────
def _record(domanda: Domanda, prove: List[Dict[str, Any]]) -> List[Record]:
    """I più recenti del periodo: l'ultimo di ogni esercizio, e gli esami passati."""
    trovati = [
        *_record_degli_esercizi(domanda, prove),
        *_esami_superati(domanda),
    ]
    return sorted(trovati, key=lambda r: r.giorno, reverse=True)[:RECORD]


def _record_degli_esercizi(
    domanda: Domanda, prove: List[Dict[str, Any]]
) -> List[Record]:
    """Un record è un punteggio più alto di tutti quelli prima.

    La prima prova di un esercizio non lo è: non ha battuto niente.
    """
    migliori: Dict[int, int] = {}
    ultimi: Dict[int, Tuple[Dict[str, Any], int]] = {}
    for voce in reversed(prove):
        if voce["is_pass_fail"] or voce["score"] is None:
            continue
        chi, punteggio = voce["challenge_id"], voce["score"]
        da_battere = migliori.get(chi)
        if da_battere is not None and punteggio > da_battere:
            ultimi[chi] = (voce, da_battere)
        migliori[chi] = max(punteggio, da_battere or punteggio)
    return [
        Record(
            nome=voce["challenge_name"],
            giorno=domanda.giorno(voce["attempted_at"]),
            cifra=str(voce["score"]),
            prima_era=battuto,
            challenge_id=chi,
        )
        for chi, (voce, battuto) in ultimi.items()
        if _nel_periodo(domanda, voce["attempted_at"])
    ]


def _esami_superati(domanda: Domanda) -> List[Record]:
    """Ogni esame una volta: il giorno in cui è stato superato la prima."""
    primi: Dict[int, Dict[str, Any]] = {}
    for esame in reversed(TrainingHistoryService.get_exam_history(domanda.user_id)):
        if esame["passed"] and esame["exam"] is not None:
            primi.setdefault(esame["exam"].id, esame)
    return [
        Record(
            nome=esame["exam_name"],
            giorno=domanda.giorno(esame["completed_at"]),
            cifra=_punteggio_d_esame(esame),
        )
        for esame in primi.values()
        if _nel_periodo(domanda, esame["completed_at"])
    ]


def _punteggio_d_esame(esame: Dict[str, Any]) -> str:
    massimo = esame["max_possible_score"]
    return f"{esame['total_score']}/{massimo}" if massimo else str(esame["total_score"])


# ── le ore ──────────────────────────────────────────────────────────────────
def _ore(domanda: Domanda) -> int:
    """Le ore delle sedute chiuse: delle prove sciolte la durata non si sa."""
    durate = [
        fine - inizio
        for inizio, fine in db.session.query(
            TrainingSession.started_at, TrainingSession.ended_at
        ).filter(
            TrainingSession.user_id == domanda.user_id,
            TrainingSession.ended_at.isnot(None),
        )
        if _nel_periodo(domanda, inizio) and fine - inizio <= SEDUTA_PIU_LUNGA
    ]
    return round(sum(durate, timedelta()) / timedelta(hours=1))
