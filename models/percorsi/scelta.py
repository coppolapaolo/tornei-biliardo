"""Quale passo proporre in home: funzioni pure, senza database (ADR-107)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Collection, Iterable, List, Mapping, Optional, Sequence

from models.percorsi.registro import CITTA, Percorso, Tappa

#: Per quanti giorni la home dice «Fatto: …».
GIORNI_DI_FATTO = 7


@dataclass(frozen=True)
class Avanzamento:
    """A che punto è una persona in un percorso."""

    percorso: Percorso
    #: Codice della tappa e giorno in cui è stata raggiunta.
    raggiunte: Mapping[str, date]

    @property
    def tappe(self) -> Sequence[Tappa]:
        return self.percorso.tappe

    def fatta(self, tappa: Tappa) -> bool:
        return tappa.codice in self.raggiunte

    @property
    def fatte(self) -> int:
        return sum(self.fatta(t) for t in self.tappe)

    @property
    def finito(self) -> bool:
        return self.fatte == len(self.tappe)

    @property
    def prossima(self) -> Optional[Tappa]:
        return next((t for t in self.tappe if not self.fatta(t)), None)

    @property
    def ultimo_passo(self) -> Optional[date]:
        """Il giorno dell'ultimo passo, o None se non si è cominciato."""
        passi = [g for codice, g in self.raggiunte.items() if codice != CITTA]
        return max(passi, default=None)


@dataclass(frozen=True)
class Passo:
    """La tappa proposta, col percorso di cui fa parte."""

    avanzamento: Avanzamento
    tappa: Tappa


def prossimo_passo(
    percorsi: Iterable[Avanzamento],
    interessi: Collection[str],
    nascosti: Collection[str],
    gara_in_zona: Callable[[], bool],
) -> Optional[Passo]:
    """Il passo da proporre, o None se non ne resta nessuno.

    Prima i percorsi già cominciati, dall'ultimo toccato, poi quelli degli
    interessi, poi gli altri nell'ordine del registro. ``gara_in_zona`` si
    chiede solo se serve, perché costa.
    """
    percorsi = list(percorsi)
    esperto = any(a.finito for a in percorsi)
    aperti = [
        a
        for a in percorsi
        if not a.finito
        and a.percorso.codice not in nascosti
        and (esperto or not a.percorso.per_esperti)
    ]
    for avanzamento in _in_ordine(aperti, interessi):
        tappa = avanzamento.prossima
        if tappa and (not tappa.vuole_una_gara or gara_in_zona()):
            return Passo(avanzamento, tappa)
    return None


def _in_ordine(
    percorsi: List[Avanzamento], interessi: Collection[str]
) -> List[Avanzamento]:
    # `sorted` è stabile: a pari chiave resta l'ordine del registro.
    return sorted(
        percorsi,
        key=lambda a: (
            -(a.ultimo_passo or date.min).toordinal(),
            a.percorso.interesse not in interessi,
        ),
    )


def appena_fatta(
    percorsi: Iterable[Avanzamento], nascosti: Collection[str], oggi: date
) -> Optional[Tappa]:
    """L'ultima tappa raggiunta, se è di questa settimana."""
    limite = oggi - timedelta(days=GIORNI_DI_FATTO)
    recenti = [
        (a.raggiunte[t.codice], posto, t)
        for a in percorsi
        if a.percorso.codice not in nascosti
        for posto, t in enumerate(a.tappe)
        if t.fatto and a.fatta(t) and a.raggiunte[t.codice] > limite
    ]
    # Più tappe nello stesso giorno: vale la più avanti.
    return max(recenti, key=lambda r: r[:2], default=(None, 0, None))[2]
