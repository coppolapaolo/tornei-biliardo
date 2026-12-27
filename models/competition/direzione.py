"""Chi dirige una gara: l'elenco (`direzione_della_gara`) e il permesso
(`puo_gestire_gara`).

Il titolare non sta dove stanno i co-direttori. `Gara.directors` legge le
assegnazioni sulla **gara**, cioè i co-direttori; il titolare è
`gara.director_id` in una gara singola, e i direttori del **campionato** in
una gara di campionato (gli stessi che `puo_gestire_gara` lascia passare). Chi
leggeva solo `gara.directors` mostrava come organizzatore il co-direttore e non
il direttore: la vetrina, fino al 16/10/2026.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional

from models.base import db
from models.status_enum import EntityType
from models.user.models import DirectorAssignment
from models.user.permissions import PermissionChecker

from .models import Gara


@dataclass(frozen=True)
class Direttore:
    utente: Any
    #: Il titolare della gara (o un direttore del campionato), non un
    #: co-direttore aggiunto sulla gara.
    titolare: bool


def direzione_della_gara(gara: Any) -> List[Direttore]:
    """I titolari prima, poi i co-direttori; ognuno una volta sola."""
    titolari: List[Any] = []
    if getattr(gara, "campionato_id", None):
        campionato = getattr(gara, "campionato", None)
        titolari = list(getattr(campionato, "directors", None) or [])
    elif getattr(gara, "director", None) is not None:
        titolari = [gara.director]

    elenco: List[Direttore] = []
    visti = set()
    for utente, titolare in [(u, True) for u in titolari] + [
        (u, False) for u in (getattr(gara, "directors", None) or [])
    ]:
        if utente.id in visti:
            continue
        visti.add(utente.id)
        elenco.append(Direttore(utente=utente, titolare=titolare))
    return elenco


def titolarita() -> Any:
    """I titolari di ogni gara, come sottoquery `(user_id, gara_id)`.

    È `direzione_della_gara(...).titolare` detta in SQL, per contare: il
    direttore di una gara singola, i direttori del campionato per le altre.
    """
    singole = db.select(Gara.director_id.label("user_id"), Gara.id.label("gara_id"))
    di_campionato = db.select(DirectorAssignment.user_id, Gara.id).join(
        Gara, Gara.campionato_id == DirectorAssignment.entity_id
    )
    return db.union(
        singole.where(Gara.campionato_id.is_(None), Gara.director_id.isnot(None)),
        di_campionato.where(
            DirectorAssignment.entity_type == EntityType.CAMPIONATO.value
        ),
    ).subquery()


def puo_gestire_gara(user: Any, gara_id: Optional[int]) -> bool:
    """L'amministratore, il titolare, i co-direttori e i direttori del campionato.

    I co-direttori hanno **sempre** il ruolo di direttore: lo impongono
    `GaraService.add_director` e `TournamentService.add_director` (decisione
    2026-06-10).
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if user.is_admin:
        return True
    gara = db.session.get(Gara, gara_id) if gara_id is not None else None
    if gara is None:
        return False
    if _co_dirige(user.id, gara.id):
        return True
    if gara.campionato_id:
        return PermissionChecker.can_manage_campionato(user, gara.campionato_id)
    return gara.director_id == user.id


def _co_dirige(user_id: int, gara_id: int) -> bool:
    return (
        db.session.query(DirectorAssignment)
        .filter_by(
            entity_type=EntityType.GARA.value, entity_id=gara_id, user_id=user_id
        )
        .first()
        is not None
    )


__all__ = ["Direttore", "direzione_della_gara", "puo_gestire_gara"]
