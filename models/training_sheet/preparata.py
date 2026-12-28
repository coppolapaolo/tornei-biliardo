"""«Quanto tempo hai?»: una seduta già pronta, scelta sui numeri di chi si allena.

Si comincia da un esercizio che riesce, per scaldarsi; poi vengono i consigli di
«Per te», col loro motivo; quello che manca lo mettono gli esercizi del proprio
livello e i più provati. ``prepara`` propone e non scrive niente: la scheda nasce
quando si preme un pulsante, con le voci rimaste spuntate (ADR-113).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from flask_babel import format_date
from flask_babel import gettext as _

from ..base import db, utc_now
from ..challenge.catalog_view import (
    SI_SALE,
    CatalogFilter,
    CatalogScope,
    ExerciseCard,
    build_catalog,
)
from ..challenge.consigli import Advice, build_advice
from ..challenge.models import Challenge
from ..exceptions import ValidationError
from ..transaction.manager import transactional
from ..user.models import User
from .measure import SheetMeasure
from .models import TrainingSheet
from .services import SheetItemSpec, TrainingSheetService

#: Quanti esercizi stanno in quei minuti: circa dieci a testa, mai uno solo.
ESERCIZI_PER_TEMPO: Dict[int, int] = {15: 2, 30: 3, 45: 4, 60: 6}
TEMPI = tuple(ESERCIZI_PER_TEMPO)

#: Una prova a punteggio dura circa tre minuti, col tavolo da ripreparare.
MINUTI_PER_PROVA = 3


@dataclass(frozen=True)
class VocePreparata:
    consiglio: Advice
    measure: SheetMeasure
    amount: int

    @property
    def challenge(self) -> Challenge:
        return self.consiglio.challenge


def prepara(user_id: int, minuti: int) -> List[VocePreparata]:
    """Le voci proposte per quei minuti. Meno del previsto se il catalogo è corto."""
    quanti = ESERCIZI_PER_TEMPO[minuti]
    per_me = build_catalog(user_id, CatalogFilter(scope=CatalogScope.FOR_ME)).cards
    tutti = build_catalog(user_id, CatalogFilter()).cards
    riscaldamento = _riscaldamento(tutti)

    scelti: Dict[int, Advice] = {}
    if riscaldamento is not None:
        scelti[riscaldamento.challenge.id] = riscaldamento
    candidati = [
        *build_advice(user_id, limit=quanti),
        *(
            Advice(card=c, kicker=_("Per te"), reason=_("È del tuo livello."))
            for c in per_me
        ),
        *(
            Advice(card=c, kicker=_("I più provati"), reason=_("Lo provano in tanti."))
            for c in tutti
            if not c.saputo
        ),
    ]
    for consiglio in candidati:
        if len(scelti) >= quanti:
            break
        scelti.setdefault(consiglio.challenge.id, consiglio)
    return [
        VocePreparata(consiglio, *_misura(consiglio.challenge, minuti))
        for consiglio in scelti.values()
    ]


def _riscaldamento(cards: Sequence[ExerciseCard]) -> Optional[Advice]:
    """L'esercizio che riesce meglio: chi non ne ha comincia dal primo consiglio."""
    riescono = [c for c in cards if (c.mine.quota or 0) >= SI_SALE]
    if not riescono:
        return None
    return Advice(
        card=max(riescono, key=lambda c: c.mine.quota or 0),
        kicker=_("Per scaldarti"),
        reason=_("Ti riesce già."),
    )


def _misura(challenge: Challenge, minuti: int) -> tuple[SheetMeasure, int]:
    a_testa = minuti // ESERCIZI_PER_TEMPO[minuti]
    misura = SheetMeasure.for_challenge(challenge)
    if misura is SheetMeasure.MADE:
        return misura, a_testa // 5 * 5
    return misura, a_testa // MINUTI_PER_PROVA


@transactional(domain="training_sheet")
def crea_preparata(
    actor: User, minuti: int, challenge_ids: Sequence[int], *, da_tenere: bool
) -> TrainingSheet:
    """La scheda con le voci scelte: per oggi soltanto, o fra quelle di sempre."""
    if minuti not in ESERCIZI_PER_TEMPO:
        raise ValidationError(_("Scegli quanto tempo hai."))
    voci = []
    for challenge_id in dict.fromkeys(challenge_ids):
        challenge = db.session.get(Challenge, challenge_id)
        if challenge is None or not challenge.is_active:
            continue
        misura, quanto = _misura(challenge, minuti)
        voci.append(
            SheetItemSpec(challenge_id=challenge.id, measure=misura, amount=quanto)
        )
    if not voci:
        raise ValidationError(_("Lascia almeno un esercizio."))
    nome = _(
        "%(n)s minuti, %(giorno)s", n=minuti, giorno=format_date(utc_now(), "d MMMM")
    )
    scheda = TrainingSheetService.create_sheet(actor, nome)
    TrainingSheetService.save_composition(scheda.id, actor, name=nome, items=voci)
    scheda.is_one_off = not da_tenere
    return scheda


__all__ = ["TEMPI", "VocePreparata", "crea_preparata", "prepara"]
