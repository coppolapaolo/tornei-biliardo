"""«Il tuo allenamento»: dove si è, abilità per abilità, e quanto si è cambiati.

Un esercizio con due abilità entra in **entrambe**: le categorie sono un
vocabolario, non una partizione, e dividere il suo punteggio a metà direbbe che
quel tiro è valso meno (ADR-068). Il cambiamento si misura sugli stessi esercizi
(ADR-112, `confronto.py`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from flask_babel import gettext as _

from ..challenge.vocabulary import Abilita, CategoryAxis, Gesto
from .confronto import Confronto, confronta, livello
from .finestra import Finestra
from .osservazioni import Osservazione, osservazioni_di

#: Quante osservazioni servono perché la percentuale di un asse voglia dire
#: qualcosa. Sotto, l'asse resta **sul radar** — dove la forma si legge come un
#: insieme — ma senza numero: un asse costruito su due prove è rumore disegnato
#: bene (#181).
MIN_OSSERVAZIONI = 5

#: Le due soglie che separano le tre bande. Non sono del dominio — nessuno ha
#: mai deciso che il settanta per cento sia «solido» — sono un modo di dire a
#: parole ciò che il numero dice in cifre, e stanno qui perché si cambino in un
#: posto solo.
SOGLIA_SOLIDO = 70
SOGLIA_CRESCITA = 50


@dataclass(frozen=True)
class AxisRow:
    """Un asse del radar: com'è adesso, quanto è cambiato, e su quante prove."""

    value: Any
    label: str
    pct: int
    #: Il cambiamento sugli stessi esercizi, o ``None`` se non ce n'è.
    delta: Optional[int]
    count: int
    sheet_count: int

    @property
    def pct_before(self) -> Optional[int]:
        """Da dove si parte: l'adesso, meno il cambiamento misurato.

        Non è la media del periodo prima, che su esercizi diversi direbbe
        un'altra cosa: così fra i due contorni del radar c'è solo il progresso.
        """
        if self.delta is None:
            return None
        return max(0, min(self.pct - self.delta, 100))

    @property
    def is_thin(self) -> bool:
        return self.count < MIN_OSSERVAZIONI

    @property
    def band(self) -> str:
        if self.pct >= SOGLIA_SOLIDO:
            return _("solido")
        if self.pct >= SOGLIA_CRESCITA:
            return _("in crescita")
        return _("da costruire")


@dataclass(frozen=True)
class Andamento:
    asse: CategoryAxis
    #: Una riga per ogni voce del vocabolario allenata, nel suo ordine.
    radar_rows: List[AxisRow]
    pct: Optional[int]
    confronto: Confronto
    attempts: int
    sheet_attempts: int
    #: Quante registrazioni non si sono potute mettere in percentuale. Si
    #: contano per poterlo dire: un numero che sparisce senza spiegazione è un
    #: numero sbagliato.
    senza_scala: int = 0

    @property
    def is_empty(self) -> bool:
        return self.attempts == 0

    @property
    def rows(self) -> List[AxisRow]:
        """Gli assi di cui si può parlare, dal più forte."""
        return sorted(
            (riga for riga in self.radar_rows if not riga.is_thin),
            key=lambda riga: (-riga.pct, riga.label),
        )

    @property
    def thin(self) -> List[AxisRow]:
        """Gli assi che stanno sul grafico ma non prendono un numero."""
        return [riga for riga in self.radar_rows if riga.is_thin]


def _per_asse(
    osservazioni: Sequence[Osservazione], asse: CategoryAxis
) -> Dict[Any, List[Osservazione]]:
    raccolta: Dict[Any, List[Osservazione]] = {}
    for osservazione in osservazioni:
        challenge = osservazione.challenge
        voci = challenge.abilita if asse == CategoryAxis.ABILITA else challenge.gesti
        for voce in voci:
            raccolta.setdefault(voce, []).append(osservazione)
    return raccolta


def build_andamento(user_id: int, finestra: Finestra, asse: CategoryAxis) -> Andamento:
    """L'andamento di questo giocatore su un asse, in un periodo."""
    tutte, senza_scala = osservazioni_di(user_id)
    precedente = finestra.precedente
    adesso = finestra.fra(tutte)
    prima = precedente.fra(tutte) if precedente else []
    voci_adesso, voci_prima = _per_asse(adesso, asse), _per_asse(prima, asse)

    righe: List[AxisRow] = []
    for voce in Abilita if asse == CategoryAxis.ABILITA else Gesto:
        sue = voci_adesso.get(voce, [])
        media = livello(sue)
        if media is None:
            continue
        righe.append(
            AxisRow(
                value=voce,
                label=voce.display_name,
                pct=media,
                delta=confronta(sue, voci_prima.get(voce, [])).delta,
                count=len(sue),
                sheet_count=sum(o.from_sheet for o in sue),
            )
        )

    return Andamento(
        asse=asse,
        radar_rows=righe,
        pct=livello(adesso),
        confronto=confronta(adesso, prima),
        attempts=len(adesso),
        sheet_attempts=sum(o.from_sheet for o in adesso),
        senza_scala=senza_scala,
    )


__all__ = [
    "Andamento",
    "AxisRow",
    "build_andamento",
    "MIN_OSSERVAZIONI",
    "SOGLIA_CRESCITA",
    "SOGLIA_SOLIDO",
]
