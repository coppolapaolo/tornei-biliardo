"""Una riga di `match` o di `individual_match`, vista da chi l'ha giocata.

Qui, e solo qui, si sa come le due tabelle scrivono la stessa cosa: che nelle
partite a set il punteggio conta i set, che nelle partite a tre il terzo
giocatore sta su `TrioMatch`, che l'esito di una sfida non ancora chiusa è
quello dichiarato. Tradurre non è scegliere: la riga può essere in qualunque
stato, e **quali** partite contino lo decide `models/partite/lettura.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, List, Optional, Tuple

from models.certificazione import (
    Livello,
    esito_dichiarato,
    livello_di_partita_per,
    livello_di_sfida_per,
)
from models.match.models import Match, TrioMatch
from models.match.trio_config import trio_racks_lost

if TYPE_CHECKING:
    from models.competition.models import Gara
    from models.individual_match.match_models import IndividualMatch
    from models.organizzatore.garanzia import IndiceGaranzia


@dataclass(frozen=True)
class MatchEntry:
    """Una partita giocata, comunque sia nata.

    Le partite di torneo e le sfide individuali stanno su due tabelle con
    colonne diverse. Restano due tabelle — non è questo il posto per unificarle
    — ma escono dal servizio con **questa** forma, così chi le mostra non deve
    più sapere da dove vengono.

    ``source`` e ``match_id`` bastano al template per costruire il link giusto:
    l'URL non si compone qui, perché un servizio che chiama ``url_for`` smette
    di funzionare fuori da una richiesta (script, migration, test unitari).
    """

    source: str  # 'tournament' | 'individual'
    match_id: int
    context: str  # 'campionato' | 'gara' | 'individuale'
    played_on: Optional[date]
    #: Quando è finita; se non è scritto, la data più vicina che la riga ha.
    #: `played_on` è il giorno da mostrare, questo serve a mettere in ordine.
    ended_at: datetime
    opponents: List[str]
    my_score: Optional[int]
    opponent_score: Optional[int]
    outcome: str  # 'won' | 'lost' | 'tie'
    discipline: Optional[str]
    venue: Optional[str]
    competition: Optional[str]
    is_trio: bool = False
    #: Giocata a set: `my_score` e `opponent_score` contano i set.
    is_multi_set: bool = False
    #: Gli avversari per id: uno, o due in una partita a tre.
    opponent_ids: Tuple[int, ...] = ()
    #: Triangoli vinti e persi, **sempre triangoli**. `my_score` e
    #: `opponent_score` sono il risultato da mostrare, che nelle partite a set
    #: conta i set e nelle partite a tre non ha un avversario solo.
    racks_won: int = 0
    racks_lost: int = 0
    #: Il turno della gara; una sfida individuale non ne ha.
    round_number: Optional[int] = None
    #: Gara e campionato di provenienza, quando ci sono. Non servono a
    #: mostrare la riga — `competition` è già il testo — ma a chi deve
    #: decidere se **nasconderla**: il proprietario di un profilo può nascondere
    #: una partita o un campionato intero, e senza questi due la voce non si
    #: riconosce più una volta uscita dall'ORM.
    gara_id: Optional[int] = None
    campionato_id: Optional[int] = None
    #: Chi garantisce il risultato (ADR-083): un direttore, i due giocatori,
    #: o solo chi ha firmato. Decide in quali viste la voce compare.
    livello: Optional[Livello] = None
    #: Che partita era, quando chi l'ha giocata l'ha scritto: esiste solo
    #: sulle sfide individuali (la partita di gara ha già `competition`).
    description: Optional[str] = None
    #: La sfida contro un non registrato chiusa con una firma sola
    #: (2026-10-18): ``"registrata"``, ``"contestata"`` o ``None``. Il
    #: livello è *In attesa* in tutti e due i casi; la riga dice perché.
    firma: Optional[str] = None
    #: La gara di chi non è ancora garante (ADR-093): ``"attesa"`` finché
    #: l'attesa non è scaduta, ``"contestata"`` se gli iscritti l'hanno
    #: contestata, ``None`` altrimenti. La riga lo dice, con la data.
    garanzia: Optional[str] = None
    garanzia_fino_al: Optional[datetime] = None

    @property
    def in_attesa(self) -> bool:
        """Firmata da uno solo: la riga lo dice, invece di sembrare chiusa."""
        return self.livello is Livello.IN_ATTESA


def voce_da_match(
    match: Match,
    user_id: int,
    garanzia: Optional["IndiceGaranzia"] = None,
    adesso: Optional[datetime] = None,
) -> MatchEntry:
    """La partita di gara, a due o a tre, per ``user_id``.

    ``garanzia`` e ``adesso`` servono a chi traduce molte partite: la gara che
    attende la garanzia (ADR-093) si legge una volta per tutte.
    """
    gara = match.gara
    campionato = gara.campionato if gara else None
    if campionato is not None:
        context = "campionato"
        competition = f"{campionato.name} · {gara.display_name}"
    elif gara is not None:
        context = "gara"
        competition = gara.display_name
    else:
        # Un match senza gara è una partita sciolta: la sua gara è stata
        # cancellata, o è un vecchio dato. Non è una sfida individuale vera,
        # ma per chi legge è la stessa cosa.
        context = "individuale"
        competition = None

    trio = match.trio_match if match.is_trio else None
    if trio is not None:
        avversari = [
            g
            for g in (trio.player1, trio.player2, trio.player3)
            if g is not None and g.id != user_id
        ]
        mio, suo = _triangoli_nel_trio(trio, user_id), None
        racks_won = mio
        racks_lost = trio_racks_lost(mio, match.effective_distance)
    else:
        sono_p1 = match.player1_id == user_id
        avversario = match.player2 if sono_p1 else match.player1
        avversari = [avversario] if avversario else []
        mio, suo = _dal_mio_lato(match.player1_score, match.player2_score, sono_p1)
        racks_won, racks_lost = _triangoli(match, sono_p1)

    return MatchEntry(
        source="tournament",
        match_id=match.id,
        context=context,
        played_on=(gara.date if gara and gara.date else None)
        or (match.created_at.date() if match.created_at else None),
        ended_at=match.ended_at or match.created_at,
        opponents=[g.username for g in avversari],
        opponent_ids=tuple(g.id for g in avversari),
        my_score=mio,
        opponent_score=suo,
        racks_won=racks_won,
        racks_lost=racks_lost,
        outcome=esito_per(match.winner_id, user_id),
        discipline=match.discipline or (gara.discipline if gara else None),
        venue=gara.location if gara else None,
        competition=competition,
        is_trio=bool(match.is_trio),
        is_multi_set=bool(match.is_multi_set),
        round_number=match.round_number,
        gara_id=gara.id if gara else None,
        campionato_id=campionato.id if campionato else None,
        livello=livello_di_partita_per(match, user_id, garanzia),
        garanzia=_segno_della_garanzia(gara, adesso, garanzia),
        garanzia_fino_al=gara.garanzia_fino_al if gara else None,
    )


def voce_da_sfida(sfida: "IndividualMatch", user_id: int) -> MatchEntry:
    """La sfida individuale, per ``user_id``.

    L'esito è quello **dichiarato** da chi l'ha firmata: ``winner_id`` lo
    scrive la seconda firma, e leggendo quello ogni sfida in attesa
    sembrerebbe un pareggio.
    """
    sono_p1 = sfida.player1_id == user_id
    avversario = sfida.player2 if sono_p1 else sfida.player1
    mio, suo = _dal_mio_lato(sfida.player1_score, sfida.player2_score, sono_p1)
    racks_won, racks_lost = _triangoli(sfida, sono_p1)
    quando = sfida.ended_at or sfida.scheduled_at
    return MatchEntry(
        source="individual",
        match_id=sfida.id,
        context="individuale",
        played_on=quando.date() if quando else None,
        ended_at=quando,
        opponents=[avversario.username] if avversario else [],
        opponent_ids=(avversario.id,) if avversario else (),
        my_score=mio,
        opponent_score=suo,
        racks_won=racks_won,
        racks_lost=racks_lost,
        outcome=esito_per(esito_dichiarato(sfida), user_id),
        discipline=sfida.discipline,
        venue=sfida.location,
        competition=None,
        is_multi_set=sfida.is_multi_set,
        livello=livello_di_sfida_per(sfida, user_id),
        description=sfida.description,
        firma=(
            "contestata"
            if sfida.is_contested
            else ("registrata" if sfida.is_recorded_by_one else None)
        ),
    )


def esito_per(winner_id: Optional[int], user_id: int) -> str:
    """Vinta, persa o pari. Il pari esiste: nei trio può non vincere nessuno."""
    if winner_id is None:
        return "tie"
    return "won" if winner_id == user_id else "lost"


def _dal_mio_lato(uno: Optional[int], due: Optional[int], sono_p1: bool) -> Tuple:
    return (uno, due) if sono_p1 else (due, uno)


def _triangoli(partita: "Match | IndividualMatch", sono_p1: bool) -> Tuple[int, int]:
    """Triangoli vinti e persi in una partita a due, di gara o sfida.

    ``player*_score`` non li dice sempre: nelle partite a set conta i **set**, e
    nella partita di gara comprende il vantaggio di partenza, che non si gioca
    (ADR-095).
    """
    if partita.is_multi_set:
        uno = sum(s.player1_racks or 0 for s in partita.sets)
        due = sum(s.player2_racks or 0 for s in partita.sets)
    elif isinstance(partita, Match):
        uno, due = partita.racks_won
    else:
        uno, due = partita.player1_score or 0, partita.player2_score or 0
    return _dal_mio_lato(uno, due, sono_p1)


def _triangoli_nel_trio(trio: TrioMatch, user_id: int) -> int:
    posto = trio.get_player_index(user_id)
    return trio.player_racks_list[posto] if posto >= 0 else 0


def _segno_della_garanzia(
    gara: Optional["Gara"],
    adesso: Optional[datetime],
    indice: Optional["IndiceGaranzia"],
) -> Optional[str]:
    """Il segno della riga per la gara che attende la garanzia (ADR-093)."""
    from models.organizzatore.garanzia import StatoGaranzia, stato_della_gara

    stato = stato_della_gara(gara, adesso, indice)
    if stato is StatoGaranzia.CONTESTATA:
        return "contestata"
    if stato is StatoGaranzia.IN_ATTESA:
        return "attesa"
    return None
