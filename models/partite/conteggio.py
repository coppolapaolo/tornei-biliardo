"""I conti su un elenco di partite già lette.

Funzioni pure: ricevono le voci e non toccano il database, così due schermate
che partono dallo stesso elenco non possono dare numeri diversi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Sequence

from models.certificazione import Vista
from models.partite.voce import MatchEntry


@dataclass(frozen=True)
class Esiti:
    """Quante partite vinte, perse e pari: il conto senza le partite."""

    vinte: int = 0
    perse: int = 0
    pari: int = 0

    @property
    def giocate(self) -> int:
        return self.vinte + self.perse + self.pari

    @property
    def percentuale_vittorie(self) -> float:
        return round(self.vinte / self.giocate * 100, 1) if self.giocate else 0.0

    def __add__(self, altri: "Esiti") -> "Esiti":
        return Esiti(
            self.vinte + altri.vinte, self.perse + altri.perse, self.pari + altri.pari
        )


@dataclass
class MatchStats:
    """Aggregated statistics for filtered match history."""

    total_matches: int
    won_matches: int
    lost_matches: int
    win_percentage: float
    total_racks_won: int
    total_racks_lost: int
    #: Quante partite per provenienza — {'campionato': n, 'gara': n,
    #: 'individuale': n}. È la torta, e si conta qui: un template che conta può
    #: contare diversamente dalla riga sopra.
    by_context: Dict[str, int] = field(default_factory=dict)
    #: I pareggi, contati e non dedotti: un «esattamente N» con N pari può
    #: finire in parità, e senza questo campo chi mostra V/P/X doveva
    #: ricavarli per sottrazione.
    tied_matches: int = 0


def statistiche(voci: Sequence[MatchEntry]) -> MatchStats:
    """Vittorie, sconfitte, pareggi, triangoli e provenienza delle voci."""
    totale = len(voci)
    vinte = sum(1 for v in voci if v.outcome == "won")
    perse = sum(1 for v in voci if v.outcome == "lost")
    pari = sum(1 for v in voci if v.outcome == "tie")
    vinti = sum(v.racks_won for v in voci)
    persi = sum(v.racks_lost for v in voci)

    per_contesto = {"campionato": 0, "gara": 0, "individuale": 0}
    for v in voci:
        per_contesto[v.context] = per_contesto.get(v.context, 0) + 1

    return MatchStats(
        total_matches=totale,
        won_matches=vinte,
        lost_matches=perse,
        win_percentage=round((vinte / totale * 100) if totale else 0, 1),
        total_racks_won=vinti,
        total_racks_lost=persi,
        by_context=per_contesto,
        tied_matches=pari,
    )


def statistiche_per_vista(voci: Sequence[MatchEntry]) -> Dict[Vista, MatchStats]:
    """Gli aggregati delle stesse voci in ognuna delle tre viste (ADR-083).

    Le voci vanno prese nella vista *Tutte*, che le contiene tutte: le altre
    si ottengono togliendo, mai rileggendo il database, così i tre numeri
    vengono dallo stesso elenco e non possono contraddirsi.
    """
    return {
        vista: statistiche([v for v in voci if vista.comprende(v.livello)])
        for vista in Vista
    }


def serie_di_vittorie(voci: Sequence[MatchEntry]) -> int:
    """La serie più lunga di vittorie di fila. Un pareggio la interrompe."""
    lunga = corrente = 0
    for voce in sorted(voci, key=lambda v: (v.ended_at, v.source, v.match_id)):
        corrente = corrente + 1 if voce.outcome == "won" else 0
        lunga = max(lunga, corrente)
    return lunga
