"""Quali partite ha giocato una persona: l'unico posto che lo decide (ADR-096).

Le partite di gara stanno su ``match`` (e il terzo di una partita a tre solo su
``trio_match``), le sfide su ``individual_match``. Chi chiede le partite di un
giocatore passa di qui, e riceve voci della stessa forma. Interrogare una sola
tabella non dà errore: mostra meno partite di quelle giocate.

Quanto una partita è certificata resta deciso in ``models/certificazione.py``.
I conti su **molti** giocatori insieme non passano di qui: restano query
aggregate, con le condizioni di quel modulo.

La lettura carica le partite in memoria, ed è una scelta: unire in SQL due
sorgenti con schemi diversi vorrebbe dire scrivere due volte ogni regola. Lo
storico di un giocatore è nell'ordine delle centinaia di righe.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import joinedload, selectinload

from models.base import db, utc_now
from models.campionato.models import Campionato
from models.certificazione import (
    VISTA_PREDEFINITA,
    Vista,
    partite_della_vista,
    sfide_della_vista,
    vincitore_dichiarato,
)
from models.competition.models import Gara
from models.individual_match.match_models import IndividualMatch
from models.match.models import Match, TrioMatch
from models.partite.conteggio import Esiti
from models.partite.filtri import HistoryFilters
from models.partite.voce import MatchEntry, voce_da_match, voce_da_sfida

#: Quando una riga è finita, come `MatchEntry.ended_at`.
_FINE_PARTITA = func.coalesce(Match.ended_at, Match.created_at)
_FINE_SFIDA = func.coalesce(IndividualMatch.ended_at, IndividualMatch.scheduled_at)


def partite_di(
    user_id: int,
    filtri: Optional[HistoryFilters] = None,
    vista: Vista = VISTA_PREDEFINITA,
) -> List[MatchEntry]:
    """Le partite giocate da ``user_id``, dalla più recente.

    ``vista`` dice quanto certificate devono essere (ADR-083). Il turno di
    riposo (la X) non è una partita: non c'è un avversario.
    """
    filtri = filtri or HistoryFilters()
    voci = _voci_di_gara(user_id, filtri, vista) + _voci_di_sfida(
        user_id, filtri, vista
    )
    if filtri.context:
        voci = [v for v in voci if v.context == filtri.context]
    # Le righe senza data vanno in fondo, non in cima.
    return sorted(
        voci, key=lambda v: (v.played_on is not None, v.played_on), reverse=True
    )


def ultime_partite_di(
    user_id: int, quante: int, vista: Vista = VISTA_PREDEFINITA
) -> List[MatchEntry]:
    """Le ultime ``quante`` partite finite, dalla più recente.

    Come `partite_di`, ma il taglio lo fa il database: la home non carica
    tutto lo storico per mostrarne dieci.
    """
    di_gara = _partite_di_gara(user_id, vista).order_by(
        _FINE_PARTITA.desc(), Match.id.desc()
    )
    di_sfida = _sfide(user_id, vista).order_by(
        _FINE_SFIDA.desc(), IndividualMatch.id.desc()
    )
    voci = _traduci_partite(di_gara.limit(quante), user_id) + _traduci_sfide(
        di_sfida.limit(quante), user_id
    )
    return sorted(voci, key=lambda v: v.ended_at, reverse=True)[:quante]


def sfide_di(user_id: int, vista: Vista = VISTA_PREDEFINITA) -> List[MatchEntry]:
    """Le sole sfide individuali, dall'ultima finita."""
    voci = _traduci_sfide(_sfide(user_id, vista), user_id)
    return sorted(voci, key=lambda v: (v.ended_at, v.match_id), reverse=True)


def esiti_di(
    user_id: int,
    vista: Vista = VISTA_PREDEFINITA,
    dal: Optional[datetime] = None,
) -> Esiti:
    """Quante partite ha vinto, perso e pareggiato ``user_id``.

    Le stesse partite di `partite_di`, contate dal database: serve dove il
    conto si chiede per molti giocatori uno dopo l'altro, come gli sblocchi.
    Con ``dal`` contano solo quelle finite da quel momento in poi.
    """
    di_gara, di_sfida = _partite_di_gara(user_id, vista), _sfide(user_id, vista)
    if dal is not None:
        di_gara = di_gara.filter(_FINE_PARTITA >= dal)
        di_sfida = di_sfida.filter(_FINE_SFIDA >= dal)
    return _conta_esiti(di_gara, Match.winner_id, user_id) + _conta_esiti(
        di_sfida, vincitore_dichiarato(), user_id
    )


def esiti_delle_sfide_di(user_id: int, vista: Vista = VISTA_PREDEFINITA) -> Esiti:
    """Come `esiti_di`, per le sole sfide individuali."""
    return _conta_esiti(_sfide(user_id, vista), vincitore_dichiarato(), user_id)


def partite_per_avversario(
    user_id: int, vista: Vista = VISTA_PREDEFINITA
) -> Dict[int, int]:
    """Quante partite ha giocato ``user_id`` con ciascun avversario."""
    di_gara = _partite_di_gara(user_id, vista).with_entities(
        Match.player1_id,
        Match.player2_id,
        TrioMatch.player1_id,
        TrioMatch.player2_id,
        TrioMatch.player3_id,
    )
    di_sfida = _sfide(user_id, vista).with_entities(
        IndividualMatch.player1_id, IndividualMatch.player2_id
    )
    # Per riga un insieme: in una partita a tre i primi due stanno sia su
    # `match` sia su `trio_match`.
    return Counter(
        giocatore
        for query in (di_gara, di_sfida)
        for riga in query
        for giocatore in set(riga) - {user_id, None}
    )


def avversari_di(user_id: int, vista: Vista = VISTA_PREDEFINITA) -> Set[int]:
    """Gli id di chi ha giocato contro ``user_id``, in gara o in una sfida."""
    return set(partite_per_avversario(user_id, vista))


def sale_delle_sfide_di(user_id: int, vista: Vista = VISTA_PREDEFINITA) -> Set[str]:
    """Le sale in cui ``user_id`` ha giocato sfide individuali."""
    righe = _sfide(user_id, vista).with_entities(IndividualMatch.location).distinct()
    return {sala for (sala,) in righe if sala}


def righe_di_gara(user_id: int) -> Any:
    """Le righe di ``match`` di una persona, in **qualunque** stato.

    Per chi deve consegnare tutto, come l'archivio dei dati personali. Per le
    partite giocate c'è `partite_di`.
    """
    return (
        db.session.query(Match)
        .outerjoin(Gara, Gara.id == Match.gara_id)
        .outerjoin(Campionato, Campionato.id == Gara.campionato_id)
        .outerjoin(TrioMatch, Match.id == TrioMatch.match_id)
        .filter(
            or_(
                Match.player1_id == user_id,
                Match.player2_id == user_id,
                TrioMatch.player1_id == user_id,
                TrioMatch.player2_id == user_id,
                TrioMatch.player3_id == user_id,
            )
        )
    )


def righe_di_sfida(user_id: int) -> Any:
    """Le righe di ``individual_match`` di una persona, in qualunque stato."""
    return db.session.query(IndividualMatch).filter(
        or_(
            IndividualMatch.player1_id == user_id,
            IndividualMatch.player2_id == user_id,
        )
    )


def _partite_di_gara(user_id: int, vista: Vista) -> Any:
    return righe_di_gara(user_id).filter(
        partite_della_vista(vista, user_id), Match.is_bye.is_(False)
    )


def _sfide(user_id: int, vista: Vista) -> Any:
    # Con la persona: nella partita di altri due il livello è suo (ADR-084).
    return righe_di_sfida(user_id).filter(sfide_della_vista(vista, user_id=user_id))


def _conta_esiti(query: Any, vincitore: Any, user_id: int) -> Esiti:
    vinte, pari, giocate = query.with_entities(
        func.count(case((vincitore == user_id, 1))),
        func.count(case((vincitore.is_(None), 1))),
        func.count(),
    ).one()
    return Esiti(vinte=vinte, perse=giocate - vinte - pari, pari=pari)


def _voci_di_gara(
    user_id: int, filtri: HistoryFilters, vista: Vista
) -> List[MatchEntry]:
    query = _filtra_partite(_partite_di_gara(user_id, vista), user_id, filtri)
    return _traduci_partite(
        query.order_by(Gara.date.desc().nullslast(), Match.created_at.desc()), user_id
    )


def _traduci_partite(query: Any, user_id: int) -> List[MatchEntry]:
    from models.organizzatore.garanzia import IndiceGaranzia

    partite = query.options(
        joinedload(Match.player1),
        joinedload(Match.player2),
        joinedload(Match.gara).joinedload(Gara.campionato),
        joinedload(Match.trio_match),
        selectinload(Match.sets),
    ).all()
    garanzia = IndiceGaranzia.per_le_partite(partite)
    adesso = utc_now()
    return [voce_da_match(m, user_id, garanzia, adesso) for m in partite]


def _voci_di_sfida(
    user_id: int, filtri: HistoryFilters, vista: Vista
) -> List[MatchEntry]:
    # Una sfida non appartiene mai a una gara o a un campionato.
    if filtri.campionato_id or filtri.gara_id:
        return []
    voci = _traduci_sfide(
        _filtra_sfide(_sfide(user_id, vista), user_id, filtri), user_id
    )
    # L'esito si filtra sulla voce: in SQL leggerebbe `winner_id`, che una
    # sfida in attesa non ha ancora.
    if filtri.result in ("won", "lost"):
        voci = [v for v in voci if v.outcome == filtri.result]
    return voci


def _traduci_sfide(query: Any, user_id: int) -> List[MatchEntry]:
    sfide = query.options(
        joinedload(IndividualMatch.player1),
        joinedload(IndividualMatch.player2),
        selectinload(IndividualMatch.sets),
    )
    return [voce_da_sfida(sfida, user_id) for sfida in sfide]


def _filtra_partite(query: Any, user_id: int, filters: HistoryFilters) -> Any:
    """I filtri dello storico sulle partite di gara."""

    # Discipline filter (check both match override and gara discipline)
    if filters.discipline:
        query = query.filter(
            or_(
                Match.discipline == filters.discipline,
                and_(
                    Match.discipline.is_(None),
                    Gara.discipline == filters.discipline,
                ),
            )
        )

    # Venue filter (partial match on location)
    if filters.venue:
        query = query.filter(Gara.location.ilike(f"%{filters.venue}%"))

    # Opponent filter. Nei trio l'avversario puo' comparire solo su
    # TrioMatch.player1/2/3_id (Match.player1/2_id tengono 2 dei 3
    # giocatori): la query base garantisce gia' che user_id partecipi,
    # qui basta verificare la presenza dell'avversario nel trio.
    if filters.opponent_id:
        query = query.filter(
            or_(
                and_(
                    Match.is_trio == False,  # noqa: E712
                    or_(
                        and_(
                            Match.player1_id == user_id,
                            Match.player2_id == filters.opponent_id,
                        ),
                        and_(
                            Match.player2_id == user_id,
                            Match.player1_id == filters.opponent_id,
                        ),
                    ),
                ),
                and_(
                    Match.is_trio == True,  # noqa: E712
                    or_(
                        TrioMatch.player1_id == filters.opponent_id,
                        TrioMatch.player2_id == filters.opponent_id,
                        TrioMatch.player3_id == filters.opponent_id,
                    ),
                ),
            )
        )

    # Date range filter. I match standalone hanno gara_id NULL → Gara.date
    # NULL (outerjoin): `NULL >= date` e' NULL/falsy e li escluderebbe da
    # qualsiasi filtro data. Fallback su Match.created_at per quelli.
    if filters.date_from:
        query = query.filter(
            or_(
                Gara.date >= filters.date_from,
                and_(
                    Gara.date.is_(None),
                    func.date(Match.created_at) >= filters.date_from,
                ),
            )
        )
    if filters.date_to:
        query = query.filter(
            or_(
                Gara.date <= filters.date_to,
                and_(
                    Gara.date.is_(None),
                    func.date(Match.created_at) <= filters.date_to,
                ),
            )
        )

    # Result filter
    if filters.result == "won":
        query = query.filter(Match.winner_id == user_id)
    elif filters.result == "lost":
        query = query.filter(Match.winner_id.isnot(None), Match.winner_id != user_id)

    # Campionato filter
    if filters.campionato_id:
        query = query.filter(Gara.campionato_id == filters.campionato_id)

    # Gara filter
    if filters.gara_id:
        query = query.filter(Match.gara_id == filters.gara_id)

    return query


def _filtra_sfide(query: Any, user_id: int, filters: HistoryFilters) -> Any:
    """Gli stessi filtri sulle sfide, che non hanno né gara né turno."""
    if filters.discipline:
        query = query.filter(IndividualMatch.discipline == filters.discipline)
    if filters.venue:
        query = query.filter(IndividualMatch.location.ilike(f"%{filters.venue}%"))
    if filters.opponent_id:
        query = query.filter(
            or_(
                and_(
                    IndividualMatch.player1_id == user_id,
                    IndividualMatch.player2_id == filters.opponent_id,
                ),
                and_(
                    IndividualMatch.player2_id == user_id,
                    IndividualMatch.player1_id == filters.opponent_id,
                ),
            )
        )
    giorno = func.date(_FINE_SFIDA)
    if filters.date_from:
        query = query.filter(giorno >= filters.date_from)
    if filters.date_to:
        query = query.filter(giorno <= filters.date_to)
    return query
