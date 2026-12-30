"""La pagina «Persone»: chi c'è, chi si allontana, chi non è mai partito (ADR-125)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set

from flask_babel import lazy_gettext as _l
from sqlalchemy import func, select

from models.base import db
from models.grafici.cielo import Cielo, Stella, cielo
from models.grafici.imbuto import Imbuto, imbuto
from models.kpi.attivita import leggi_attivita, persone_vere
from models.kpi.calendario import giorno_locale
from models.kpi.calendario import oggi as oggi_in_italia
from models.user.models import User
from models.user.session_models import UserSession

#: Fin qui un account è «nuovo», qualunque cosa abbia fatto.
GIORNI_DA_NUOVO = 30
#: Fin qui, dall'ultima cosa fatta, una persona è attiva.
GIORNI_DA_ATTIVO = 14
#: Oltre, non si sta allontanando: è andata.
GIORNI_DA_PERSO = 45
#: Su quante settimane si misura la regolarità.
SETTIMANE_DI_REGOLARITA = 12


class Segmento(Enum):
    """Ogni persona sta in uno solo."""

    NUOVI = "nuovi"
    ATTIVI = "attivi"
    SI_ALLONTANANO = "si_allontanano"
    PERSI = "persi"
    MAI_PARTITI = "mai_partiti"

    @property
    def nome(self) -> str:
        return str(_NOMI[self])

    @property
    def spiegazione(self) -> str:
        return str(_SPIEGAZIONI[self])


_NOMI: Dict[Segmento, Any] = {
    Segmento.NUOVI: _l("Nuovi"),
    Segmento.ATTIVI: _l("Attivi"),
    Segmento.SI_ALLONTANANO: _l("Si allontanano"),
    Segmento.PERSI: _l("Persi"),
    Segmento.MAI_PARTITI: _l("Mai partiti"),
}

_SPIEGAZIONI: Dict[Segmento, Any] = {
    Segmento.NUOVI: _l("Hanno un account da non più di 30 giorni."),
    Segmento.ATTIVI: _l("Hanno fatto qualcosa nelle ultime due settimane."),
    Segmento.SI_ALLONTANANO: _l("Non fanno niente da più di due settimane."),
    Segmento.PERSI: _l("Non fanno niente da più di 45 giorni."),
    Segmento.MAI_PARTITI: _l(
        "Hanno un account da più di 30 giorni e non hanno mai fatto niente."
    ),
}


@dataclass(frozen=True)
class Persona:
    user_id: int
    iscritto: date
    confermata: bool
    #: I giorni in cui ha fatto qualcosa.
    giorni: FrozenSet[date]
    #: L'ultima volta che ha aperto l'app, se la traccia c'è.
    vista: Optional[datetime]
    segmento: Segmento

    @property
    def ultimo_giorno(self) -> Optional[date]:
        return max(self.giorni, default=None)

    @property
    def ultimo_accesso(self) -> Optional[date]:
        return giorno_locale(self.vista) if self.vista else None

    def settimane(self, oggi: date) -> int:
        """In quante delle ultime dodici settimane ha fatto qualcosa."""
        fa = {(oggi - g).days // 7 for g in self.giorni if g <= oggi}
        return len({n for n in fa if n < SETTIMANE_DI_REGOLARITA})


@dataclass(frozen=True)
class RigaSegmento:
    user: User
    persona: Persona


@dataclass(frozen=True)
class PaginaPersone:
    quante: Mapping[Segmento, int]
    cielo: Cielo
    #: Iscritti, email confermata, hanno cominciato, sono tornati, attivi ora.
    imbuto: Imbuto
    segmento: Segmento
    righe: List[RigaSegmento]


def pagina_persone(segmento: Segmento, oggi: Optional[date] = None) -> PaginaPersone:
    oggi = oggi or oggi_in_italia()
    persone = leggi_persone(oggi)
    utenti = {
        u.id: u
        for u in db.session.execute(
            select(User).where(User.id.in_([p.user_id for p in persone]))
        ).scalars()
    }
    righe = [
        RigaSegmento(utenti[p.user_id], p) for p in persone if p.segmento is segmento
    ]
    return PaginaPersone(
        quante={s: sum(p.segmento is s for p in persone) for s in Segmento},
        cielo=cielo(
            [
                Stella(
                    user_id=p.user_id,
                    nome=utenti[p.user_id].username,
                    tono=p.segmento.value,
                    giorni_fa=(oggi - (p.ultimo_giorno or p.iscritto)).days,
                    quota=p.settimane(oggi) / SETTIMANE_DI_REGOLARITA,
                )
                for p in persone
            ],
            tacche=(GIORNI_DA_ATTIVO, GIORNI_DA_PERSO),
        ),
        imbuto=imbuto(passi(persone, oggi)),
        segmento=segmento,
        righe=sorted(righe, key=lambda r: _segno_di_vita(r.persona), reverse=True),
    )


def leggi_persone(oggi: date) -> List[Persona]:
    """Tutte le persone vere, con quello che serve a capire come stanno."""
    giorni: Dict[int, Set[date]] = defaultdict(set)
    for a in leggi_attivita():
        giorni[a.user_id].add(a.giorno)
    confermate = set(
        db.session.execute(select(User.id).where(User.is_verified.is_(True))).scalars()
    )
    viste: Dict[int, datetime] = {
        user_id: quando
        for user_id, quando in db.session.execute(
            select(UserSession.user_id, func.max(UserSession.last_seen_at)).group_by(
                UserSession.user_id
            )
        )
    }
    return [
        Persona(
            user_id=user_id,
            iscritto=iscritto,
            confermata=user_id in confermate,
            giorni=frozenset(giorni[user_id]),
            vista=viste.get(user_id),
            segmento=segmento_di(iscritto, max(giorni[user_id], default=None), oggi),
        )
        for user_id, iscritto in persone_vere().items()
    ]


def segmento_di(iscritto: date, ultimo: Optional[date], oggi: date) -> Segmento:
    """In che stato è una persona, dall'iscrizione e dall'ultima cosa fatta."""
    if (oggi - iscritto).days <= GIORNI_DA_NUOVO:
        return Segmento.NUOVI
    if ultimo is None:
        return Segmento.MAI_PARTITI
    fermo = (oggi - ultimo).days
    if fermo <= GIORNI_DA_ATTIVO:
        return Segmento.ATTIVI
    if fermo <= GIORNI_DA_PERSO:
        return Segmento.SI_ALLONTANANO
    return Segmento.PERSI


def passi(persone: Sequence[Persona], oggi: date) -> List[int]:
    """Quanti arrivano a ogni passo, fra chi ha fatto tutti quelli prima."""
    dal = oggi - timedelta(days=GIORNI_DA_ATTIVO)
    condizioni = (
        lambda p: True,
        lambda p: p.confermata,
        lambda p: len(p.giorni) >= 1,
        lambda p: len(p.giorni) >= 2,
        lambda p: max(p.giorni) >= dal,
    )
    rimasti, quanti = list(persone), []
    for condizione in condizioni:
        rimasti = [p for p in rimasti if condizione(p)]
        quanti.append(len(rimasti))
    return quanti


def _segno_di_vita(p: Persona) -> date:
    """L'ultimo giorno in cui si è visto, anche solo per iscriversi."""
    return max(
        g for g in (p.iscritto, p.ultimo_giorno, p.ultimo_accesso) if g is not None
    )
