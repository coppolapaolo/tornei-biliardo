"""Chi dirige la gara, e ciò che gestisce fuori dal gioco.

Le tre sezioni le mostrano la pagina della gara e «Impostazioni gara», e la
direzione anche un passo della preparazione: composte in un posto solo, le tre
pagine offrono gli stessi candidati e gli stessi elenchi.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from models.base import db
from models.categoria.avviso import avviso_senza_categoria
from models.categoria.models import Categoria
from models.categoria.service import CategoriaService
from models.competition.director_candidates import direttori_candidati
from models.competition.models import Gara
from models.squadra.models import Squadra
from models.squadra.service import SquadraService
from models.status_enum import EntityType
from models.user.models import DirectorAssignment, User

from .lettore import Lettore
from .sezione import Sezione


@dataclass(frozen=True)
class Direzione(Sezione):
    """La direzione di gara: chi c'è, chi si può aggiungere, chi può farlo."""

    #: I direttori del campionato, che dirigono anche le sue gare.
    inherited_directors: List[User]
    #: I candidati: i direttori della zona della gara (`director_candidates`).
    users: List[User]
    can_manage_directors: bool

    @classmethod
    def della(cls, gara: Gara, lettore: Lettore) -> "Direzione":
        ereditati = list(gara.campionato.directors) if gara.campionato else []
        gia_direttori = {d.id for d in ereditati} | _direttori_della_gara(gara)
        return cls(
            inherited_directors=ereditati,
            users=direttori_candidati(
                gara, escludi_ids=gia_direttori, richiedente_id=lettore.id
            ),
            can_manage_directors=lettore.gestisce,
        )


def _direttori_della_gara(gara: Gara) -> set[int]:
    assegnati = db.session.query(DirectorAssignment.user_id).filter(
        DirectorAssignment.entity_type == EntityType.GARA.value,
        DirectorAssignment.entity_id == gara.id,
    )
    direttori = {user_id for (user_id,) in assegnati}
    if gara.is_standalone and gara.director_id:
        direttori.add(gara.director_id)
    return direttori


@dataclass(frozen=True)
class Squadre(Sezione):
    """Le squadre (ADR-039), vuote dove la gara non separa i compagni."""

    squadra_owner_is_campionato: bool
    squadre: List[Squadra] = field(default_factory=list)
    #: Anche quelle disattivate.
    squadre_all: List[Squadra] = field(default_factory=list)
    squadra_counts: Dict[int, int] = field(default_factory=dict)
    squadre_editable: bool = False

    @classmethod
    def della(cls, gara: Gara) -> "Squadre":
        del_campionato = bool(gara.campionato_id)
        if not gara.separate_teammates:
            return cls(squadra_owner_is_campionato=del_campionato)
        return cls(
            squadra_owner_is_campionato=del_campionato,
            squadre=SquadraService.list_for_gara(gara),
            squadre_all=SquadraService.list_for_gara(gara, include_inactive=True),
            squadra_counts=SquadraService.counts_by_squadra(gara.id),
            squadre_editable=SquadraService.is_editable(gara),
        )


@dataclass(frozen=True)
class Categorie(Sezione):
    """Le categorie degli iscritti.

    Con l'handicap decidono l'ELO (ADR-049), con un listino dicono chi paga
    quanto (ADR-079). Senza nessuno dei due la gara non le usa: è tutto vuoto.
    """

    categoria_owner_is_campionato: bool
    categorie: List[Categoria] = field(default_factory=list)
    #: Anche quelle disattivate.
    categorie_all: List[Categoria] = field(default_factory=list)
    categoria_counts: Dict[int, int] = field(default_factory=dict)
    categorie_editable: bool = False
    iscritti_senza_categoria: int = 0
    #: Le voci attive che l'handicap in triangoli non sa ancora ordinare.
    categorie_senza_livello: int = 0
    #: Il livello proposto per una categoria nuova (ADR-095).
    prossimo_livello: Optional[int] = None
    avviso_categorie: str = ""

    @classmethod
    def della(cls, gara: Gara, lettore: Lettore) -> "Categorie":
        del_campionato = bool(gara.campionato_id)
        if not gara.usa_categorie:
            return cls(categoria_owner_is_campionato=del_campionato)
        categorie = CategoriaService.list_for_gara(gara)
        senza_livello = [c for c in categorie if c.livello is None]
        return cls(
            categoria_owner_is_campionato=del_campionato,
            categorie=categorie,
            categorie_all=CategoriaService.list_for_gara(gara, include_inactive=True),
            categoria_counts=CategoriaService.counts_by_categoria(gara.id),
            categorie_editable=CategoriaService.can_edit_inscription(
                gara, lettore.utente
            ),
            iscritti_senza_categoria=CategoriaService.count_senza_categoria(gara.id),
            categorie_senza_livello=(
                len(senza_livello) if gara.handicap_in_triangoli else 0
            ),
            prossimo_livello=CategoriaService.prossimo_livello(categorie),
            avviso_categorie=avviso_senza_categoria(gara),
        )
