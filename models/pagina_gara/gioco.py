"""La fase della gara e il turno che si gioca, per chi dirige.

Le regole stanno in `models/competition/direttore_view.py` e il comando in
`models/dashboard/comandi.py`; qui si chiedono e si mettono insieme.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from models.competition.correzione_turni import (
    PerimetroCorrezione,
    perimetro_correzione,
)
from models.competition.direttore_view import (
    ConteggiTurno,
    ContestoCampionato,
    FaseGara,
    SchedaPartita,
    StatoProvaX,
    Tacca,
    Tavolo,
    conteggi_turno,
    contesto_campionato,
    fase_della_gara,
    partite_del_turno,
    prima_in_attesa,
    scheda_partita,
    spareggio_nella_striscia,
    stato_partita,
    striscia,
    tavoli_del_turno,
)
from models.competition.models import Gara
from models.competition.round_manager import AdvancedRoundManager
from models.dashboard.comandi import ComandoVM, comando_per
from models.match.models import Match
from models.match.table_assignment_service import TableAssignmentService
from models.match.turni import turni_chiusi
from models.status_enum import GaraStatus, ProvaDerivedStatus

from .classifica import Spareggio
from .lettore import Lettore
from .sezione import Sezione


@dataclass(frozen=True)
class Fase(Sezione):
    """Dove è arrivata la gara e che cosa aspetta dal direttore."""

    fase: FaseGara
    striscia: List[Tacca]
    comando: Optional[ComandoVM]
    #: La gara dentro un campionato; None per una gara singola.
    campionato_ctx: Optional[ContestoCampionato]

    @classmethod
    def della(cls, gara: Gara, spareggio: Spareggio) -> "Fase":
        fase = fase_della_gara(gara.status, playoff=gara.is_playoff)
        con_spareggio = spareggio_nella_striscia(
            fase,
            ha_dati_ssr=spareggio.has_ssr_data,
            parimerito_aperti=spareggio.has_unresolved_tiebreakers,
            turni_conclusi=turni_tutti_giocati(gara),
        )
        return cls(
            fase=fase,
            striscia=striscia(
                fase, con_spareggio=con_spareggio, con_iscrizioni=not gara.is_playoff
            ),
            comando=comando_per(gara),
            campionato_ctx=contesto_campionato(gara),
        )


def turni_tutti_giocati(gara: Gara) -> bool:
    return gara.get_real_status() == ProvaDerivedStatus.TOURNAMENT_COMPLETED.value


@dataclass(frozen=True)
class MenuTurno:
    """L'annullamento dell'avvio, nel menu accanto al turno che si vede."""

    turno: int
    #: `gara` (la formula casuale crea i turni tutti insieme), `primo`, `turno`.
    tipo: str
    #: Nessuna partita da annullare ha segnato (`Gara.can_cancel_round`).
    annullabile: bool

    @classmethod
    def del_turno(cls, gara: Gara, turno: int) -> "MenuTurno":
        if gara.creates_all_rounds_at_startup():
            turni = range(1, (gara.rounds_count or turno) + 1)
            return cls(
                turno=turno,
                tipo="gara",
                annullabile=all(gara.can_cancel_round(n) for n in turni),
            )
        return cls(
            turno=turno,
            tipo="primo" if turno == 1 else "turno",
            annullabile=gara.can_cancel_round(turno),
        )


@dataclass(frozen=True)
class Tavoli(Sezione):
    """I tavoli della gara e chi li occupa."""

    available_tables: List[str]
    #: Da un tavolo alla partita che ci si gioca.
    occupied_tables: Dict[str, int]

    @classmethod
    def della(cls, gara: Gara) -> "Tavoli":
        return cls(
            available_tables=TableAssignmentService.get_table_names_for_gara(gara.id),
            occupied_tables=TableAssignmentService.get_occupied_tables(gara.id),
        )


@dataclass(frozen=True)
class Turno(Sezione):
    """Il turno che si vede; fuori dal gioco resta solo lo stato delle partite.

    È `display_round` e non `current_round`: con i turni pre-generati il
    secondo resta indietro mentre il turno dopo è già in gioco.
    """

    #: Lo stato di ogni partita della gara: i turni chiusi restano in pagina.
    stati_partite: Dict[int, str]
    #: Quali partite si possono ancora riaprire: tavolo, ritiro, azzeramento.
    match_can_modify: Dict[int, bool]
    #: Per ogni turno con partite, cosa si può correggere di quelle chiuse.
    correzioni_turni: Dict[int, PerimetroCorrezione]
    partite_turno: List[Match] = field(default_factory=list)
    schede_partite: Dict[int, SchedaPartita] = field(default_factory=dict)
    turno_concluso: bool = False
    #: A turno concluso, le X con la prova da convalidare: trattengono il turno
    #: dopo (`pendenze_turno`) e restano card, con «Convalida».
    x_da_convalidare: List[int] = field(default_factory=list)
    prossima_in_attesa: Optional[Match] = None
    tavoli_turno: List[Tavolo] = field(default_factory=list)
    tavoli_occupanti: Dict[str, str] = field(default_factory=dict)
    conteggi: Optional[ConteggiTurno] = None
    menu_turno: Optional[MenuTurno] = None

    @classmethod
    def della(
        cls, gara: Gara, partite: Sequence[Match], tavoli: Tavoli, lettore: Lettore
    ) -> "Turno":
        stati = {m.id: stato_partita(m).value for m in partite}
        modificabili = {
            m.id: AdvancedRoundManager.can_modify_match(m.id)[0] for m in partite
        }
        correzioni = {
            n: perimetro_correzione(gara, n)
            for n in sorted({m.round_number for m in partite if m.round_number})
        }
        if gara.status != GaraStatus.PLAYING.value:
            return cls(
                stati_partite=stati,
                match_can_modify=modificabili,
                correzioni_turni=correzioni,
            )

        turno = gara.display_round or 1
        del_turno = partite_del_turno(partite, turno, lettore.id)
        schede = {m.id: scheda_partita(m) for m in del_turno}
        concluso = turno in turni_chiusi(del_turno)
        al_tavolo = tavoli_del_turno(partite, tavoli.available_tables)
        return cls(
            stati_partite=stati,
            match_can_modify=modificabili,
            correzioni_turni=correzioni,
            partite_turno=del_turno,
            schede_partite=schede,
            turno_concluso=concluso,
            x_da_convalidare=_x_da_convalidare(schede) if concluso else [],
            prossima_in_attesa=prima_in_attesa(partite, turno),
            tavoli_turno=al_tavolo,
            tavoli_occupanti={
                t.nome: " – ".join(t.giocatori) for t in al_tavolo if not t.libero
            },
            conteggi=conteggi_turno(
                partite,
                turno,
                gara.rounds_count or turno,
                tavoli.available_tables,
                tavoli.occupied_tables,
            ),
            menu_turno=MenuTurno.del_turno(gara, turno),
        )


def _x_da_convalidare(schede: Dict[int, SchedaPartita]) -> List[int]:
    return [
        match_id
        for match_id, scheda in schede.items()
        if scheda.prova is not None and scheda.prova.stato != StatoProvaX.CONVALIDATA
    ]
