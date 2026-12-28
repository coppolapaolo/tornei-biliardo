"""Quanti runout ha fatto un giocatore, e quanti di quelli erano break and run.

**Un numero, due fonti** (ADR-056):

* il flag sul triangolo, per le partite segnate col tabellone — tutte le gare,
  e le sfide senza referto TPA;
* il tally derivato dal referto, per le sfide col referto TPA.

Non serve una precedenza fra le due, e non è una svista: i due segnapunti **non
convivono mai** sulla stessa partita. `TpaReferto` ha solo
`individual_match_id`, e sulle sfide il tabellone sta già dietro
`{% if user_is_player and not tpa_live %}` (ADR-044); sui match di gara il
referto non esiste proprio. Quindi le due fonti non possono contare lo stesso
triangolo due volte, e si sommano.

TRAPPOLA — I DUE CONTATORI DEL TPA SONO DISGIUNTI
-------------------------------------------------
Qui «runout» è l'**insieme** e break and run un suo sottoinsieme, che è come
parlano i giocatori: «26, di cui 9 break and run». Nel motore TPA no:
`is_run_out = not is_break_and_run and …`, quindi `tally.run_outs` conta solo
quelli **senza** spaccata. Il totale è `run_outs + break_and_runs`: chi
leggesse `tally.run_outs` e lo stampasse come «runout totali» mostrerebbe 17
invece di 26.

**Contano solo i triangoli delle partite che si stanno guardando**: chi chiede
passa le voci di `models/partite/`, già scelte per certificazione, periodo e
visibilità. Qui non c'è una seconda regola su quali partite valgano.

I **triangoli perfetti** restano fuori di proposito: contarli vuol dire contare
gli errori, e il tabellone gli errori non li vede. Continuano a vivere nella
pagina del referto.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Mapping, Optional, Sequence, Tuple

from models.base import db
from models.partite.voce import MatchEntry

__all__ = ["Runout", "runout_di"]


@dataclass(frozen=True)
class Runout:
    totale: int
    #: La parte di quelli che ha anche aperto chi li ha chiusi.
    break_and_run: int


def runout_di(
    user_id: int,
    voci: Sequence[MatchEntry],
    tpa: Optional[Mapping[str, Any]] = None,
) -> Runout:
    """I runout di ``user_id`` nelle partite ``voci``.

    ``tpa`` sono i numeri di `TpaStatsService.career_stats` sulle stesse
    partite: la pagina li ha già, e ricalcolarli vorrebbe dire rigiocare ogni
    referto una seconda volta.
    """
    dal_tabellone = _dai_triangoli(user_id, voci)
    dal_referto = _dal_referto(tpa)
    return Runout(
        totale=dal_tabellone.totale + dal_referto.totale,
        break_and_run=dal_tabellone.break_and_run + dal_referto.break_and_run,
    )


def _dai_triangoli(user_id: int, voci: Sequence[MatchEntry]) -> Runout:
    """I triangoli marcati col trattino, sulle due tabelle dei triangoli.

    Il break and run non è un secondo flag: è un runout che ha aperto chi l'ha
    vinto, come in `Rack.is_break_and_run` e nel motore TPA.

    Un ``break_player_id`` vuoto non conta come break and run, ed è la risposta
    onesta: sui triangoli scritti prima dell'ADR-056, e su quelli nati da un
    risultato inserito in blocco dal direttore, chi ha aperto non lo sa
    nessuno.
    """
    from models.individual_match.match_models import IndividualRack
    from models.match.models import Rack

    guardate = {(voce.source, voce.match_id) for voce in voci}
    chi_apriva: List[Optional[int]] = []
    for provenienza, modello in (("tournament", Rack), ("individual", IndividualRack)):
        marcati: List[Tuple[int, Optional[int]]] = (
            db.session.query(modello.match_id, modello.break_player_id)
            .filter(
                modello.winner_id == user_id,
                modello.is_run_out.is_(True),
                modello.is_deleted.is_(False),
            )
            .all()
        )
        chi_apriva += [
            apriva
            for match_id, apriva in marcati
            if (provenienza, match_id) in guardate
        ]
    return Runout(len(chi_apriva), chi_apriva.count(user_id))


def _dal_referto(tpa: Optional[Mapping[str, Any]]) -> Runout:
    """I runout riconosciuti dal motore TPA, rimessi insieme.

    `run_outs + break_and_runs` e non `run_outs`: vedi la trappola in cima al
    modulo.
    """
    if not tpa:
        return Runout(0, 0)
    con_spaccata = tpa["break_and_runs"]
    return Runout(tpa["run_outs"] + con_spaccata, con_spaccata)
