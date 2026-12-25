"""Le due pagine della gara: di chi la dirige e di chi la guarda."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set

from models.competition.direttore_view import EsercizioFraITurni, gioca
from models.competition.gara_challenge import (
    GaraChallenge,
    GaraChallengeClassification,
)
from models.competition.models import Gara, Inscription
from models.competition.tabellone_della_gara import (
    nomi_del_turno_delle_finali,
    nomi_delle_finali,
    tabellone_della_gara,
)
from models.competition.tabellone_view import NomeRound
from models.match.models import Match
from models.matchmaking.bracket_view import has_bracket_coordinates
from models.organizzatore.prima_gara import RequisitoDiAvvio
from models.squadra.models import Squadra
from models.squadra.service import SquadraService
from models.status_enum import MatchStatus

from .classifica import Classifica, Spareggio
from .direzione import Categorie, Direzione, Squadre
from .esercizi import (
    EsercizioPersonale,
    classifica_degli_esercizi,
    esercizi_da_registrare,
    esercizi_della_gara,
    esercizi_personali,
)
from .gioco import Fase, Tavoli, Turno, turni_tutti_giocati
from .giudizio import AvvisoGaranzia, avviso_garanzia, giudizio_in_sospeso
from .iscrizioni import (
    IscrizioneDiChiGuarda,
    IscrizioniDaDirigere,
    iscrizioni_della_gara,
)
from .lettore import Lettore
from .organizzatore import CardOrganizza, card_organizza, requisito_avvio
from .sezione import Sezione
from .tabellone import TabelloneInPagina


@dataclass(frozen=True)
class Base(Sezione):
    """Quello che le due pagine mostrano allo stesso modo."""

    gara: Gara
    user_can_manage: bool
    inscriptions: List[Inscription]
    forfeit_user_ids: Set[int]
    all_matches: List[Match]
    #: C'è un tabellone sorteggiato da guardare nella sua pagina (US-13).
    has_bracket_view: bool
    #: Il nome di ogni finale per piazzamento (ADR-081); vuoto altrove.
    nomi_partite_finali: Dict[int, NomeRound]
    gara_challenges: List[GaraChallenge]
    requisito_avvio: Optional[RequisitoDiAvvio]
    garanzia_gara: Optional[AvvisoGaranzia]
    classifica: Classifica
    spareggio: Spareggio

    @classmethod
    def della(cls, gara: Gara, lettore: Lettore) -> "Base":
        iscrizioni = iscrizioni_della_gara(gara)
        partite = _partite(gara)
        return cls(
            gara=gara,
            user_can_manage=lettore.gestisce,
            inscriptions=iscrizioni,
            forfeit_user_ids={i.user_id for i in iscrizioni if i.is_forfeit},
            all_matches=partite,
            has_bracket_view=(
                tabellone_della_gara(gara, partite).da_mostrare
                and has_bracket_coordinates(partite)
            ),
            nomi_partite_finali=nomi_delle_finali(partite),
            gara_challenges=esercizi_della_gara(gara),
            requisito_avvio=requisito_avvio(gara),
            garanzia_gara=avviso_garanzia(gara, lettore),
            classifica=Classifica.della(gara),
            spareggio=Spareggio.della(gara, lettore),
        )


def _partite(gara: Gara) -> List[Match]:
    return (
        Match.query.filter_by(gara_id=gara.id)
        .order_by(Match.round_number, Match.id)
        .all()
    )


@dataclass(frozen=True)
class PaginaDelDirettore(Sezione):
    """`direttore/gara.html`: la fase in corso e il suo comando (ADR-059)."""

    base: Base
    direzione: Direzione
    squadre: Squadre
    categorie: Categorie
    iscrizioni: IscrizioniDaDirigere
    fase: Fase
    tavoli: Tavoli
    turno: Turno
    tabellone: TabelloneInPagina
    esercizi_turni: List[EsercizioFraITurni]
    challenge_classification: List[GaraChallengeClassification]


def pagina_del_direttore(gara: Gara, lettore: Lettore) -> PaginaDelDirettore:
    base = Base.della(gara, lettore)
    partite, esercizi = base.all_matches, base.gara_challenges
    tavoli = Tavoli.della(gara)
    return PaginaDelDirettore(
        base=base,
        direzione=Direzione.della(gara, lettore),
        squadre=Squadre.della(gara),
        categorie=Categorie.della(gara, lettore),
        iscrizioni=IscrizioniDaDirigere.della(gara, base.inscriptions),
        fase=Fase.della(gara, base.spareggio),
        tavoli=tavoli,
        turno=Turno.della(gara, partite, tavoli, lettore),
        tabellone=TabelloneInPagina.della(gara, partite),
        esercizi_turni=esercizi_da_registrare(gara, esercizi, partite),
        challenge_classification=classifica_degli_esercizi(gara, esercizi),
    )


@dataclass(frozen=True)
class PaginaDiChiGuarda(Sezione):
    """`gara_detail.html`: per il giocatore iscritto, chi passa e l'ospite."""

    base: Base
    iscrizione: IscrizioneDiChiGuarda
    organizza: Optional[CardOrganizza]
    giudizio_in_sospeso: bool
    #: La prossima partita di chi legge, in cima alla vista dei turni.
    my_active_match: Optional[Match]
    user_challenge_data: List[EsercizioPersonale]
    squadre: List[Squadra]
    squadre_editable: bool
    nomi_turno_finali: Dict[int, List[NomeRound]]
    #: Turni giocati e pari merito sciolti: resta da chiudere la gara.
    is_gara_ending: bool


def pagina_di_chi_guarda(gara: Gara, lettore: Lettore) -> PaginaDiChiGuarda:
    base = Base.della(gara, lettore)
    con_squadre = gara.separate_teammates
    return PaginaDiChiGuarda(
        base=base,
        iscrizione=IscrizioneDiChiGuarda.della(gara, lettore),
        organizza=card_organizza(gara, lettore),
        giudizio_in_sospeso=giudizio_in_sospeso(gara, lettore),
        my_active_match=_partita_da_giocare(base.all_matches, lettore),
        user_challenge_data=esercizi_personali(base.gara_challenges, lettore),
        squadre=SquadraService.list_for_gara(gara) if con_squadre else [],
        squadre_editable=con_squadre and SquadraService.is_editable(gara),
        nomi_turno_finali=nomi_del_turno_delle_finali(gara, base.all_matches),
        is_gara_ending=_sta_per_finire(gara, base.spareggio),
    )


def _sta_per_finire(gara: Gara, spareggio: Spareggio) -> bool:
    if spareggio.has_unresolved_tiebreakers:
        return False
    return spareggio.has_ssr_data or turni_tutti_giocati(gara)


def _partita_da_giocare(partite: Sequence[Match], lettore: Lettore) -> Optional[Match]:
    """La prima non finita di chi legge: `partite` è in ordine di turno.

    L'amministratore non gioca.
    """
    if lettore.utente is None or lettore.e_admin:
        return None
    return next(
        (
            m
            for m in partite
            if not MatchStatus.is_finished(m.status)
            and not m.is_bye
            and gioca(m, lettore.id)
        ),
        None,
    )
