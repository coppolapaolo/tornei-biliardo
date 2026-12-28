"""«Cosa dicono i numeri»: le tre cose più marcate, scritte in una frase.

Ogni fatto porta il suo **scarto**, in punti percentuali rispetto a un
giocatore che vince la metà delle volte, o rispetto al termine di paragone. Si
mostrano i tre con lo scarto più grande. Chi non ha abbastanza partite per un
fatto semplicemente non lo legge.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, List, Optional, Sequence

from flask_babel import format_date
from flask_babel import gettext as _

from models.partite.conteggio import Esiti
from models.partite.voce import MatchEntry
from models.rating.rack_engine import probabilita_rack
from models.statistiche.domanda import MIN_PARTITE
from models.statistiche.partite import (
    Passi,
    avversari,
    esiti,
    finite_all_ultimo,
    per_disciplina,
)

QUANTI = 3


@dataclass(frozen=True)
class FattoInCifre:
    cifra: str
    frase: str
    scarto: float


def fatti(
    voci: Sequence[MatchEntry],
    passi: Passi,
    giorno_di: Callable[[MatchEntry], date],
) -> List[FattoInCifre]:
    """I fatti più marcati di queste partite, al più ``QUANTI``."""
    possibili = [
        _all_ultimo_triangolo(voci),
        _il_piu_forte_battuto(voci, passi, giorno_di),
        _contro_un_avversario(voci, giorno_di),
        _fra_le_discipline(voci),
        _in_gara_e_nelle_sfide(voci),
    ]
    trovati = [fatto for fatto in possibili if fatto is not None]
    return sorted(trovati, key=lambda f: f.scarto, reverse=True)[:QUANTI]


def _all_ultimo_triangolo(voci: Sequence[MatchEntry]) -> Optional[FattoInCifre]:
    conto = esiti(finite_all_ultimo(voci))
    if conto.giocate < MIN_PARTITE:
        return None
    return FattoInCifre(
        cifra=_vinte_e_perse(conto),
        frase=_("nelle partite decise all'ultimo triangolo."),
        scarto=abs(conto.percentuale_vittorie - 50),
    )


def _il_piu_forte_battuto(
    voci: Sequence[MatchEntry],
    passi: Passi,
    giorno_di: Callable[[MatchEntry], date],
) -> Optional[FattoInCifre]:
    battuti = [
        (passo.avversario, passo.avversario - passo.prima, voce)
        for voce in voci
        if voce.outcome == "won"
        and (passo := passi.get((voce.source, voce.match_id))) is not None
        and passo.avversario is not None
    ]
    if not battuti:
        return None
    elo, differenza, voce = max(battuti, key=lambda b: b[0])
    # Battere il più debole di tutti non è una notizia.
    if differenza <= 0:
        return None
    return FattoInCifre(
        cifra=str(round(elo)),
        frase=_(
            "è l'Elo più alto che hai battuto: "
            "%(nome)s, %(mio)s–%(suo)s il %(giorno)s.",
            nome=voce.opponents[0],
            mio=voce.my_score,
            suo=voce.opponent_score,
            giorno=format_date(giorno_di(voce), "d MMM y"),
        ),
        scarto=50 - probabilita_rack(0, differenza) * 100,
    )


def _contro_un_avversario(
    voci: Sequence[MatchEntry], giorno_di: Callable[[MatchEntry], date]
) -> Optional[FattoInCifre]:
    candidati = [
        a for a in avversari(voci, giorno_di) if a.esiti.giocate >= MIN_PARTITE
    ]
    if not candidati:
        return None

    def scarto(avversario) -> float:
        return abs(avversario.esiti.percentuale_vittorie - 50)

    scelto = max(candidati, key=scarto)
    return FattoInCifre(
        cifra=_vinte_e_perse(scelto.esiti),
        frase=_("contro %(nome)s, il tuo testa a testa più netto.", nome=scelto.nome),
        scarto=scarto(scelto),
    )


def _fra_le_discipline(voci: Sequence[MatchEntry]) -> Optional[FattoInCifre]:
    righe = [
        d
        for d in per_disciplina(voci)
        if d.disciplina is not None and d.esiti.giocate >= MIN_PARTITE
    ]
    if len(righe) < 2:
        return None
    migliore = max(righe, key=lambda d: d.esiti.percentuale_vittorie)
    peggiore = min(righe, key=lambda d: d.esiti.percentuale_vittorie)
    return _confronto(
        migliore.esiti,
        peggiore.esiti,
        _(
            "punti fra %(una)s, dove vinci di più, e %(altra)s.",
            una=migliore.nome,
            altra=peggiore.nome,
        ),
    )


def _in_gara_e_nelle_sfide(voci: Sequence[MatchEntry]) -> Optional[FattoInCifre]:
    sfide = esiti([v for v in voci if v.source == "individual"])
    gare = esiti([v for v in voci if v.source == "tournament"])
    if min(sfide.giocate, gare.giocate) < MIN_PARTITE:
        return None
    if gare.percentuale_vittorie >= sfide.percentuale_vittorie:
        return _confronto(
            gare, sfide, _("punti in più nelle vittorie in gara che nelle sfide.")
        )
    return _confronto(
        sfide, gare, _("punti in più nelle vittorie nelle sfide che in gara.")
    )


def _confronto(sopra: Esiti, sotto: Esiti, frase: str) -> Optional[FattoInCifre]:
    scarto = round(sopra.percentuale_vittorie) - round(sotto.percentuale_vittorie)
    if scarto <= 0:
        return None
    return FattoInCifre(cifra=f"+{scarto}", frase=frase, scarto=scarto)


def _vinte_e_perse(conto: Esiti) -> str:
    return f"{conto.vinte}–{conto.perse}"
