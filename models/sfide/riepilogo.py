"""La pagina «Sfide»: prima quello che aspetta te, poi quello che è fissato."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List

from models.individual_match.match_models import IndividualMatch
from models.individual_match.quick_match_service import QuickMatchService
from models.individual_match.scored_match_service import ScoredMatchService
from models.individual_match.statistics_service import (
    IndividualMatchStatisticsService,
)
from models.partite.conteggio import Esiti
from models.partite.lettura import partite_di
from models.sfide.appuntamento import (
    Appuntamento,
    di_una_proposta,
    di_una_sfida,
    in_ordine_di_data,
)
from models.sfide.elenco import RigaSfida, riga_di
from models.sfide.rivali import MappaRivali, mappa_dei_rivali
from models.statistiche.domanda import Domanda
from models.user.models import User

#: Con quanti avversari si parte con un tocco solo.
ABITUALI = 4
#: Quante sfide finite si ricordano in fondo alla pagina.
ULTIME = 3


@dataclass(frozen=True)
class Riepilogo:
    #: Gli avversari di sempre, per cominciare subito.
    abituali: List[User]
    puo_segnare: bool
    in_corso: List[IndividualMatch]
    #: Tocca a me: risultati da confermare, sfide fissate per un giorno già
    #: passato e mai cominciate, inviti ricevuti.
    da_confermare: List[IndividualMatch]
    da_chiarire: List[Appuntamento]
    inviti: List[Appuntamento]
    #: Firmate da me: manca l'avversario.
    in_attesa: List[IndividualMatch]
    in_programma: List[Appuntamento]
    proposte_aperte: List[Appuntamento]
    #: Le partite di altri due che segno io (ADR-084).
    segnate: List[IndividualMatch]
    rivali: MappaRivali
    ultime: List[RigaSfida]
    esiti: Esiti


def riepilogo_di(lettore: Any, domanda: Domanda) -> Riepilogo:
    """La pagina di ``lettore``; ``domanda`` dà il fuso e il giorno di oggi."""
    dati = IndividualMatchStatisticsService.get_user_dashboard_data(lettore.id)
    da_giocare: List[IndividualMatch] = dati["active_matches"]
    giocate: List[IndividualMatch] = dati["awaiting_matches"]
    fissate = [
        di_una_sfida(sfida, domanda)
        for sfida in da_giocare
        if not sfida.is_being_played
    ]
    inviate = [di_una_proposta(p, domanda) for p in dati["sent_proposals"]]
    return Riepilogo(
        abituali=avversari_abituali(lettore.id),
        puo_segnare=ScoredMatchService.can_score(lettore),
        in_corso=[s for s in da_giocare if s.is_being_played],
        da_confermare=[s for s in giocate if s.awaits_decision_from(lettore.id)],
        da_chiarire=in_ordine_di_data(a for a in fissate if a.giorno < domanda.oggi),
        inviti=in_ordine_di_data(
            di_una_proposta(p, domanda) for p in dati["received_proposals"]
        ),
        in_attesa=[s for s in giocate if not s.awaits_decision_from(lettore.id)],
        in_programma=in_ordine_di_data(
            [*(a for a in fissate if a.giorno >= domanda.oggi), *inviate]
        ),
        proposte_aperte=in_ordine_di_data(
            di_una_proposta(p, domanda) for p in dati["open_proposals"]
        ),
        segnate=dati["scored_matches"],
        rivali=mappa_dei_rivali(
            partite_di(lettore.id), domanda.giorno_di, domanda.oggi
        ),
        ultime=[
            riga_di(sfida, lettore.id, domanda)
            for sfida in dati["recent_matches"][:ULTIME]
        ],
        esiti=dati["esiti"],
    )


def avversari_abituali(user_id: int) -> List[User]:
    """Chi si sfida più spesso, fra quelli con cui si può cominciare subito."""
    frequenti = IndividualMatchStatisticsService.get_frequent_opponents(
        user_id, limit=2 * ABITUALI
    )
    return [g for g in frequenti if QuickMatchService.can_be_opponent(g)][:ABITUALI]
