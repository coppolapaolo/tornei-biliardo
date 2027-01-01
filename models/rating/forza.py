"""La forza per l'handicap: l'ELO rifatto partendo dalla categoria.

Le categorie si incontrano quasi solo in partite che non muovono l'ELO
(ADR-049). Partendo tutti da 1200, i loro rating restano quindi due scale
separate: il 1210 di un A dice «un po' meglio della media degli A», non quanto
vale contro un C. Qui si rigiocano le stesse partite con lo stesso motore, ma
ognuno parte dal valore della propria categoria. Chi ha giocato contro altre
categorie finisce dove dicono i risultati, e la partenza pesa sempre meno; per
gli altri resta l'unica informazione che c'è.

Modulo puro come `rack_engine`: niente database. L'ELO pubblico non lo usa e
non ne viene toccato.
"""

from __future__ import annotations

import math
from typing import Dict, Mapping

from . import rack_engine

#: Quanto vale un livello di categoria se la gara non dice altro. Misurato il
#: 2027-01-01 sulle gare vere: fra 34 e 158 punti fra un B e un C alla pari.
PUNTI_PER_LIVELLO = 100


class Forze:
    """Le forze dei giocatori, aggiornate una partita alla volta."""

    def __init__(self, partenze: Mapping[int, float]):
        self._forza: Dict[int, float] = dict(partenze)
        self._giocati: Dict[int, int] = {}
        # Di chi non si conosce la categoria non si sa nulla: parte in mezzo.
        self._ignota = (
            sum(partenze.values()) / len(partenze) if partenze else rack_engine.PARTENZA
        )

    def di(self, giocatore: int) -> float:
        return self._forza.get(giocatore, self._ignota)

    def differenza(self, uno: int, due: int) -> float:
        """Di quanto `uno` è più forte di `due`; negativa se è più debole."""
        return self.di(uno) - self.di(due)

    def impara(self, uno: int, due: int, vinti_uno: int, vinti_due: int) -> None:
        """Aggiorna le due forze con i triangoli vinti **al tavolo**."""
        delta = rack_engine.variazione(
            self.di(uno),
            self.di(due),
            vinti_uno,
            vinti_due,
            self._giocati.get(uno, 0),
            self._giocati.get(due, 0),
        )
        self._forza[uno], self._forza[due] = self.di(uno) + delta, self.di(due) - delta
        for giocatore in (uno, due):
            self._giocati[giocatore] = (
                self._giocati.get(giocatore, 0) + vinti_uno + vinti_due
            )


def vantaggio(differenza: float, triangoli: int) -> int:
    """Il +n del più debole che porta più vicino al 50% una partita.

    `differenza` è quella fra i due, `triangoli` quanti se ne giocano, in
    numero esatto. Il pareggio vale mezza vittoria.
    """
    q = rack_engine.probabilita_rack(0, abs(differenza))

    def quota(n: int) -> float:
        totale = 0.0
        for vinti in range(triangoli + 1):
            saldo = 2 * vinti + n - triangoli
            esito = 1.0 if saldo > 0 else 0.5 if saldo == 0 else 0.0
            totale += (
                esito
                * math.comb(triangoli, vinti)
                * q**vinti
                * (1 - q) ** (triangoli - vinti)
            )
        return totale

    return min(range(triangoli + 1), key=lambda n: abs(quota(n) - 0.5))
