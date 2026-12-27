"""I contenuti che si possono segnalare, visti tutti allo stesso modo (ADR-109).

Per ognuno: come si chiama, chi lo cura e dove lo si corregge. Un tipo nuovo si
aggiunge qui e in `regole.MOTIVI`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from models.base import db
from models.segnalazione.models import TipoContenuto

#: Un endpoint e i suoi argomenti: l'indirizzo lo compone la route.
Pagina = Tuple[str, Dict[str, int]]


@dataclass(frozen=True)
class Contenuto:
    tipo: TipoContenuto
    id: int
    nome: str
    #: Chi riceve l'avviso. Vuoto quando non lo cura nessuno.
    curatori: List[Any]
    pagina: Pagina
    #: Dove si corregge; None per un nome, che si cambia nella pagina
    #: dell'avviso.
    correzione: Optional[Pagina]

    def curato_da(self, user: Any) -> bool:
        """Chi può correggerlo o dire «È tutto a posto»."""
        if not getattr(user, "is_authenticated", False):
            return False
        return bool(user.is_admin) or any(c.id == user.id for c in self.curatori)


def trova_contenuto(tipo: TipoContenuto, contenuto_id: int) -> Optional[Contenuto]:
    """Il contenuto, o None se non c'è o non è di quelli che si segnalano."""
    return _COSTRUTTORI[tipo](contenuto_id)


def _sala(venue_id: int) -> Optional[Contenuto]:
    from models.location.gestione import gestore_di
    from models.location.models import BilliardHall
    from models.user.models import User

    sala = db.session.get(BilliardHall, venue_id)
    if sala is None or not sala.is_active:
        return None
    curatore = gestore_di(venue_id)
    if curatore is None and sala.added_by_id is not None:
        curatore = db.session.get(User, sala.added_by_id)
    return Contenuto(
        tipo=TipoContenuto.SALA,
        id=venue_id,
        nome=sala.name,
        curatori=[curatore] if curatore is not None else [],
        pagina=("admin.venue.venue_detail", {"venue_id": venue_id}),
        correzione=("admin.venue.edit_venue", {"venue_id": venue_id}),
    )


def _gara(gara_id: int) -> Optional[Contenuto]:
    from models.competition.models import Gara
    from models.giudizio.service import organizzatori_della_gara

    gara = db.session.get(Gara, gara_id)
    if gara is None or gara.is_prova:
        return None
    pagina = ("admin.competition.gara_detail", {"gara_id": gara_id})
    return Contenuto(
        tipo=TipoContenuto.GARA,
        id=gara_id,
        nome=gara.display_name,
        curatori=organizzatori_della_gara(gara),
        pagina=pagina,
        correzione=pagina,
    )


def _esercizio(challenge_id: int) -> Optional[Contenuto]:
    from models.challenge.models import Challenge

    esercizio = db.session.get(Challenge, challenge_id)
    if esercizio is None or not esercizio.is_active:
        return None
    return Contenuto(
        tipo=TipoContenuto.ESERCIZIO,
        id=challenge_id,
        nome=esercizio.get_display_name(),
        curatori=[esercizio.created_by] if esercizio.created_by else [],
        pagina=("challenge.challenge_detail", {"challenge_id": challenge_id}),
        correzione=("challenge.edit_challenge", {"challenge_id": challenge_id}),
    )


def _nome(user_id: int) -> Optional[Contenuto]:
    """Il nome di una persona. Di un giocatore non registrato lo cura chi l'ha
    creato (ADR-085)."""
    from models.user.models import User

    persona = db.session.get(User, user_id)
    if persona is None or persona.is_deleted or persona.is_admin:
        return None
    if persona.is_fittizio:
        return None
    curatore = persona
    if persona.is_placeholder:
        curatore = db.session.get(User, persona.created_by_id)
    return Contenuto(
        tipo=TipoContenuto.NOME,
        id=user_id,
        nome=persona.username,
        curatori=[curatore] if curatore is not None else [],
        pagina=("player.view_profile", {"user_id": user_id}),
        correzione=None,
    )


_COSTRUTTORI: Dict[TipoContenuto, Callable[[int], Optional[Contenuto]]] = {
    TipoContenuto.SALA: _sala,
    TipoContenuto.GARA: _gara,
    TipoContenuto.ESERCIZIO: _esercizio,
    TipoContenuto.NOME: _nome,
}
