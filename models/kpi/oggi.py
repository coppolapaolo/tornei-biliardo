"""La pagina «Oggi» dell'amministratore: adesso, confrontato col solito (ADR-125)."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from sqlalchemy import select

from models.base import db, utc_now
from models.grafici.orologio import Orologio, orologio
from models.kpi.attivita import Fatto, Funzione, leggi_fatti, persone_vere
from models.kpi.calendario import SETTIMANA, giorno_locale, istante, ora_locale
from models.kpi.cronaca import Argomento, Voce, cronaca
from models.kpi.in_attesa import InAttesa, in_attesa
from models.user.claim_request import ClaimRequest
from models.user.models import User
from models.user.session_models import INATTIVITA_MASSIMA, UserSession

#: Su quanti giorni si fa la media di «un giorno normale».
GIORNI_DEL_SOLITO = 28
#: Quanti giorni mostra la cronaca, e fin dove si può tornare indietro.
GIORNI_DI_CRONACA = 3
GIORNI_DI_CRONACA_AL_MASSIMO = 28
#: Oltre, la pagina sul telefono non finisce più.
VOCI_AL_MASSIMO = 200


@dataclass(frozen=True)
class Confronto:
    """Un numero di oggi, e lo stesso una settimana fa alla stessa ora."""

    oggi: int
    una_settimana_fa: int


@dataclass(frozen=True)
class PaginaOggi:
    entrate: Confronto
    attive: Confronto
    nuovi_account: Confronto
    partite: Confronto
    collegati: int
    giornata: Orologio
    in_attesa: List[InAttesa]
    voci: List[Voce]
    #: Ce n'erano di più di quante se ne mostrano.
    troncata: bool


def pagina_oggi(
    amministratore: Any,
    riscatti: Sequence[ClaimRequest] = (),
    argomento: Optional[Argomento] = None,
    giorni: int = GIORNI_DI_CRONACA,
    adesso: Optional[datetime] = None,
) -> PaginaOggi:
    """Tutto quello che mostra la pagina, calcolato adesso."""
    adesso = adesso or utc_now()
    oggi = giorno_locale(adesso)
    giorni = max(1, min(giorni, GIORNI_DI_CRONACA_AL_MASSIMO))
    mezzanotte = istante(oggi)
    fatti = [
        f
        for f in leggi_fatti(istante(oggi - timedelta(days=GIORNI_DEL_SOLITO)))
        if f.quando <= adesso
    ]
    # L'orologio, non sette volte 24 ore: a cavallo dell'ora legale differiscono.
    finestre = (
        (mezzanotte, adesso),
        (istante(oggi - SETTIMANA), istante(oggi - SETTIMANA, ora_locale(adesso))),
    )
    persone = persone_vere()
    voci = cronaca(fatti, istante(oggi - timedelta(days=giorni - 1)), argomento)

    return PaginaOggi(
        entrate=Confronto(*(_entrate(persone, *f) for f in finestre)),
        attive=Confronto(
            *(len({x.user_id for x in _fra(fatti, *f)}) for f in finestre)
        ),
        nuovi_account=Confronto(*(_nuovi(persone, *f) for f in finestre)),
        partite=Confronto(*(_partite(_fra(fatti, *f)) for f in finestre)),
        collegati=_collegati(persone, adesso),
        giornata=orologio(
            oggi=_persone_per_ora(_fra(fatti, mezzanotte, adesso)),
            solito=_media_per_ora([f for f in fatti if f.quando < mezzanotte]),
        ),
        in_attesa=in_attesa(amministratore, riscatti),
        voci=voci[:VOCI_AL_MASSIMO],
        troncata=len(voci) > VOCI_AL_MASSIMO,
    )


def _fra(fatti: Sequence[Fatto], dal: datetime, al: datetime) -> List[Fatto]:
    return [f for f in fatti if dal <= f.quando <= al]


def _entrate(persone: Mapping[int, Any], dal: datetime, al: datetime) -> int:
    """Chi aveva l'app aperta in qualche momento fra ``dal`` e ``al``."""
    righe = db.session.execute(
        select(UserSession.user_id).where(
            UserSession.last_seen_at >= dal, UserSession.started_at <= al
        )
    )
    return len(persone.keys() & set(righe.scalars()))


def _nuovi(persone: Mapping[int, Any], dal: datetime, al: datetime) -> int:
    righe = db.session.execute(
        select(User.id).where(User.created_at >= dal, User.created_at <= al)
    )
    return len(persone.keys() & set(righe.scalars()))


def _collegati(persone: Mapping[int, Any], adesso: datetime) -> int:
    righe = db.session.execute(
        select(UserSession.user_id).where(
            UserSession.ended_at.is_(None),
            UserSession.last_seen_at >= adesso - INATTIVITA_MASSIMA,
        )
    )
    return len(persone.keys() & set(righe.scalars()))


def _partite(fatti: Sequence[Fatto]) -> int:
    """Partite diverse: ognuna è un fatto per ciascun giocatore."""
    giocate = (Funzione.GARA, Funzione.SFIDA)
    return len({(f.funzione, f.oggetto_id) for f in fatti if f.funzione in giocate})


def _persone_per_ora(fatti: Sequence[Fatto]) -> Dict[int, int]:
    """Quante persone diverse hanno fatto qualcosa in ogni ora."""
    ore: Dict[int, Set[int]] = defaultdict(set)
    for f in fatti:
        ore[ora_locale(f.quando).hour].add(f.user_id)
    return {ora: len(chi) for ora, chi in ore.items()}


def _media_per_ora(fatti: Sequence[Fatto]) -> Dict[int, float]:
    per_giorno: Dict[Any, List[Fatto]] = defaultdict(list)
    for f in fatti:
        per_giorno[giorno_locale(f.quando)].append(f)
    somme: Counter = Counter()
    for del_giorno in per_giorno.values():
        somme.update(_persone_per_ora(del_giorno))
    return {ora: somma / GIORNI_DEL_SOLITO for ora, somma in somme.items()}
