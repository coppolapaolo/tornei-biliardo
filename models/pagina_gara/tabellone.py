"""Il tabellone nella pagina del direttore (#240, ADR-081)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from models.classification.bracket_standings import bracket_positions
from models.competition.fase_finale_service import semina, turni_dei_gironi
from models.competition.models import Gara
from models.competition.tabellone_della_gara import (
    TabelloneDellaGara,
    nomi_del_turno_delle_finali,
    tabellone_della_gara,
)
from models.competition.tabellone_view import (
    Banda,
    Destinazione,
    FormaTabellone,
    NomeRound,
    Tabellone,
    bande_finali,
    costruisci_tabellone,
    destinazioni,
    forma_tabellone,
)
from models.match.models import Match
from models.matchmaking.fase_finale import taglia_del_tabellone
from models.status_enum import GaraStatus, MatchStatus

from .sezione import Sezione


@dataclass(frozen=True)
class TabelloneInPagina(Sezione):
    """Il tabellone, nelle gare che ne hanno uno da mostrare.

    Prima del sorteggio la forma che avrà con gli iscritti di adesso; dopo,
    l'albero con i nodi futuri, i nomi dei turni («Semifinali»), dove va chi
    vince e il compatto dei turni vicini a quello che si vede; a gara conclusa
    la classifica a bande (ADR-040). Le gare a turni restano senza.

    Il tabellone dopo i gironi compare dal suo sorteggio; mentre si giocano i
    gironi serve solo il nome del turno che sta per nascere. Le finali per
    piazzamento non sono un tabellone: hanno solo il nome del loro turno.
    """

    tabellone_della_gara: TabelloneDellaGara
    #: Il turno più avanti con partite.
    turni_giocati: int
    is_tabellone: bool = False
    #: Più nomi quando nello stesso turno si giocano colonne diverse.
    nomi_turni: Mapping[int, List[NomeRound]] = field(default_factory=dict)
    tabellino: List = field(default_factory=list)
    destinazioni: Dict[int, Destinazione] = field(default_factory=dict)
    forma: Optional[FormaTabellone] = None
    #: La forma è stimata sulla capienza: gli iscritti non bastano ancora.
    forma_stima: bool = False
    bande_finali: List[Banda] = field(default_factory=list)
    turno_finali: Optional[int] = None

    @classmethod
    def della(cls, gara: Gara, partite: Sequence[Match]) -> "TabelloneInPagina":
        quale = tabellone_della_gara(gara, partite)
        vuoto = cls(
            tabellone_della_gara=quale,
            is_tabellone=quale.da_mostrare,
            turni_giocati=max((m.round_number or 0 for m in partite), default=0),
        )
        finali = nomi_del_turno_delle_finali(gara, partite)
        if finali:
            return replace(vuoto, nomi_turni=finali, turno_finali=next(iter(finali)))
        if quale.nei_gironi:
            return replace(vuoto, nomi_turni=_nomi_da_sorteggiare(gara))
        if not quale.da_mostrare:
            return vuoto
        return vuoto._disegnato(gara, partite)

    def _disegnato(self, gara: Gara, partite: Sequence[Match]) -> "TabelloneInPagina":
        """Con la forma, prima del sorteggio, o con l'albero, dopo."""
        quale = self.tabellone_della_gara
        forma, stima = None, False
        if quale.di_formato and gara.status in (
            GaraStatus.SETUP.value,
            GaraStatus.INSCRIPTION.value,
        ):
            forma, stima = _forma_prevista(gara)
        con_la_forma = replace(self, forma=forma, forma_stima=stima)

        albero = costruisci_tabellone(
            partite,
            strategy=gara.matchmaking_strategy,
            finalina=bool(gara.third_place_match),
            turni_prima=quale.turni_prima,
        )
        if albero is None:
            return con_la_forma

        in_gioco = gara.status == GaraStatus.PLAYING.value
        turno = (gara.display_round or 1) if in_gioco else self.turni_giocati
        aperte = [m for m in partite if not MatchStatus.is_finished(m.status)]
        return replace(
            con_la_forma,
            nomi_turni=albero.nomi_turni(),
            tabellino=albero.compatto(turno),
            destinazioni=destinazioni(albero, aperte),
            bande_finali=_bande(gara, quale, albero),
        )


def _forma_prevista(gara: Gara) -> Tuple[Optional[FormaTabellone], bool]:
    """La forma con gli iscritti di adesso, e se è una stima.

    Senza abbastanza iscritti si stima sulla capienza: è ciò che il direttore
    sta preparando, e la pagina lo dice.
    """
    forma = _forma(gara, gara.get_active_inscriptions_count())
    if forma is not None or not gara.max_participants:
        return forma, False
    stimata = _forma(gara, gara.max_participants)
    return stimata, stimata is not None


def _forma(gara: Gara, giocatori: int) -> Optional[FormaTabellone]:
    return forma_tabellone(
        giocatori,
        gara.matchmaking_strategy,
        double_ko_rounds=gara.double_ko_rounds,
    )


def _bande(gara: Gara, quale: TabelloneDellaGara, albero: Tabellone) -> List[Banda]:
    """La classifica a bande. Dopo i gironi vale invece quella della gara, che
    ha in cima il tabellone."""
    if not quale.di_formato or gara.status != GaraStatus.COMPLETED.value:
        return []
    return bande_finali(bracket_positions(gara), albero)


def _nomi_da_sorteggiare(gara: Gara) -> Mapping[int, List[NomeRound]]:
    """I nomi dei turni del tabellone dopo i gironi, prima del suo sorteggio.

    Solo a gironi finiti: è allora che il comando dice «Avvia le semifinali».
    Chi passa lo dice `semina`, la stessa che userà il sorteggio: con un
    ritiro i qualificati possono essere meno di `K` per girone, e la taglia
    cambia.
    """
    gironi = turni_dei_gironi(gara)
    if (gara.current_round or 0) < gironi:
        return {}
    qualificati, _girone_di = semina(gara)
    if len(qualificati) < 2:
        return {}
    albero = costruisci_tabellone(
        [],
        strategy=gara.matchmaking_strategy,
        finalina=bool(gara.third_place_match),
        turni_prima=gironi,
        taglia_da_sorteggiare=taglia_del_tabellone(len(qualificati)),
    )
    return albero.nomi_turni() if albero is not None else {}
