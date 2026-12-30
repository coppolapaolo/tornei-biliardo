"""La cronaca: che cosa succede nell'app, dalla cosa più recente (ADR-125).

Racconta gli stessi fatti che i KPI contano. Dice chi e quando, mai con quale
risultato: le schede di allenamento restano di chi le possiede, anche per
l'amministratore.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Set

from flask_babel import gettext as _
from flask_babel import lazy_gettext as _l
from sqlalchemy import select

from models.base import db
from models.competition.models import Gara
from models.kpi.attivita import Fatto, Funzione, persone_vere
from models.kpi.calendario import giorno_locale
from models.match.models import Match
from models.user.models import User


class Argomento(Enum):
    """Di che cosa parla una voce: è il filtro della cronaca."""

    PARTITE = "partite"
    ALLENAMENTO = "allenamento"
    GARE = "gare"
    PERSONE = "persone"

    @property
    def nome(self) -> str:
        return str(_NOMI[self])


_NOMI: Dict[Argomento, Any] = {
    Argomento.PARTITE: _l("Partite"),
    Argomento.ALLENAMENTO: _l("Allenamento"),
    Argomento.GARE: _l("Gare"),
    Argomento.PERSONE: _l("Persone"),
}

ARGOMENTI: Mapping[Funzione, Argomento] = {
    Funzione.GARA: Argomento.PARTITE,
    Funzione.SFIDA: Argomento.PARTITE,
    Funzione.TPA: Argomento.PARTITE,
    Funzione.ALLENAMENTO: Argomento.ALLENAMENTO,
    Funzione.SCHEDA: Argomento.ALLENAMENTO,
    Funzione.ESAME: Argomento.ALLENAMENTO,
    Funzione.OBIETTIVO: Argomento.ALLENAMENTO,
    Funzione.ESERCIZIO_CREATO: Argomento.ALLENAMENTO,
    Funzione.SCHEDA_PROPOSTA: Argomento.ALLENAMENTO,
    Funzione.ISCRIZIONE: Argomento.GARE,
    Funzione.ORGANIZZA: Argomento.GARE,
    Funzione.RICHIESTA_GARA: Argomento.GARE,
    Funzione.GIUDIZIO: Argomento.GARE,
    Funzione.AMICIZIA: Argomento.PERSONE,
    Funzione.SEGNALAZIONE: Argomento.PERSONE,
}

#: Qui una voce è la partita, con tutti quelli che l'hanno giocata.
_PARTITE = (Funzione.GARA, Funzione.SFIDA)
#: Qui l'oggetto del fatto è già la gara.
_SULLA_GARA = (Funzione.ISCRIZIONE, Funzione.ORGANIZZA, Funzione.GIUDIZIO)


@dataclass(frozen=True)
class Voce:
    """Una riga della cronaca."""

    quando: datetime
    persone: List[User]
    argomento: Argomento
    che_cosa: str
    #: Quante volte nella giornata: trenta prove sono una riga sola.
    volte: int = 1
    gara: Optional[Gara] = None

    @property
    def giorno(self) -> date:
        return giorno_locale(self.quando)


def cronaca(
    fatti: Iterable[Fatto], dal: datetime, argomento: Optional[Argomento] = None
) -> List[Voce]:
    """Le voci di tutti da ``dal`` in poi, su un argomento o su tutti."""
    scelti = [f for f in fatti if argomento in (None, ARGOMENTI[f.funzione])]
    voci = racconta(scelti, dal)
    if argomento in (None, Argomento.PERSONE):
        voci += _nuovi_account(dal)
    return sorted(voci, key=lambda v: v.quando, reverse=True)


def racconta(fatti: Iterable[Fatto], dal: datetime) -> List[Voce]:
    """Le voci di questi fatti e basta, dalla più recente."""
    gruppi: Dict[Any, List[Fatto]] = defaultdict(list)
    for fatto in fatti:
        if fatto.quando >= dal:
            gruppi[_chiave(fatto)].append(fatto)

    utenti = _utenti({f.user_id for gruppo in gruppi.values() for f in gruppo})
    gare = _gare(f for gruppo in gruppi.values() for f in gruppo)
    voci = [_voce(gruppo, utenti, gare) for gruppo in gruppi.values()]
    return sorted(voci, key=lambda v: v.quando, reverse=True)


def _chiave(fatto: Fatto) -> Any:
    if fatto.funzione in _PARTITE:
        return fatto.funzione, fatto.oggetto_id
    return fatto.funzione, fatto.user_id, giorno_locale(fatto.quando)


def _voce(
    gruppo: List[Fatto], utenti: Mapping[int, User], gare: Mapping[Any, Gara]
) -> Voce:
    primo = gruppo[0]
    oggetti: Set[int] = {f.oggetto_id for f in gruppo}
    ids: FrozenSet[int] = frozenset(f.user_id for f in gruppo)
    return Voce(
        quando=max(f.quando for f in gruppo),
        persone=sorted((utenti[i] for i in ids), key=lambda u: u.username.lower()),
        argomento=ARGOMENTI[primo.funzione],
        che_cosa=primo.funzione.nome,
        volte=len(oggetti),
        gara=(
            gare.get((primo.funzione, primo.oggetto_id)) if len(oggetti) == 1 else None
        ),
    )


def _utenti(ids: Set[int]) -> Dict[int, User]:
    righe = db.session.execute(select(User).where(User.id.in_(ids)))
    return {u.id: u for u in righe.scalars()}


def _gare(fatti: Iterable[Fatto]) -> Dict[Any, Gara]:
    """Di che gara parla ogni fatto, per funzione e oggetto."""
    partite: Set[int] = set()
    dirette: Set[Any] = set()
    for f in fatti:
        if f.funzione is Funzione.GARA:
            partite.add(f.oggetto_id)
        elif f.funzione in _SULLA_GARA:
            dirette.add((f.funzione, f.oggetto_id))

    trovate: Dict[Any, Gara] = {}
    delle_partite = db.session.execute(
        select(Match.id, Gara)
        .join(Gara, Gara.id == Match.gara_id)
        .where(Match.id.in_(partite))
    )
    for partita_id, gara in delle_partite:
        trovate[Funzione.GARA, partita_id] = gara
    per_id = {
        g.id: g
        for g in db.session.execute(
            select(Gara).where(Gara.id.in_({gara_id for _f, gara_id in dirette}))
        ).scalars()
    }
    for funzione, gara_id in dirette:
        if gara_id in per_id:
            trovate[funzione, gara_id] = per_id[gara_id]
    return trovate


def _nuovi_account(dal: datetime) -> List[Voce]:
    veri = persone_vere()
    nuovi = db.session.execute(select(User).where(User.created_at >= dal)).scalars()
    return [
        Voce(u.created_at, [u], Argomento.PERSONE, _("Nuovo account"))
        for u in nuovi
        if u.id in veri
    ]
