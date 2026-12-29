"""Durante la gara ognuno sa contro chi gioca e a che tavolo.

Una partita si annuncia in due momenti. Quando **riceve il tavolo**, che è
quando si comincia; e quando **nasce il turno**, se un tavolo non c'è ancora:
così chi aspetta sa già chi ha di fronte. Con i turni tutti creati all'avvio
(formula casuale) il turno nasce, per chi gioca, quando si chiude quello prima.

Di avvisi da leggere ne resta uno solo per giocatore e gara, l'ultimo: gli altri
dicono un tavolo o un avversario vecchio.
"""

from __future__ import annotations

from typing import Any, List

from flask_babel import lazy_gettext as _l

from models.base import db
from models.matchmaking.configuration import OddNumberPolicy
from models.status_enum import MatchStatus
from utils.lingua import TestoNotifica

from .models import Match


def pagina_del_turno(gara_id: int, turno: int) -> str:
    """Dove porta l'avviso. È anche il segno da cui si riconosce."""
    return f"/gara/{gara_id}#turno-{turno}"


def avvisa_del_tavolo(match: Match) -> None:
    """La partita ha un tavolo, il primo o uno diverso: i suoi lo sanno."""
    if not match.table_assignment or match.status != MatchStatus.PLAYING.value:
        return
    for giocatore in _giocatori(match):
        _avvisa(
            match,
            giocatore,
            titolo=_l(
                "Turno %(turno)s: tavolo %(tavolo)s",
                turno=match.round_number,
                tavolo=match.table_assignment,
            ),
            messaggio=_l(
                "Giochi con %(avversario)s. Gara: %(gara)s.",
                avversario=_avversari(match, giocatore),
                gara=match.gara.name,
            ),
        )


def avvisa_del_turno(gara_id: int, turno: int) -> None:
    """Il turno è cominciato: lo sa anche chi non ha ancora un tavolo.

    Chi ha già ricevuto un avviso per questo turno non ne riceve un altro,
    quindi si può chiamare più volte.
    """
    from models.notification.models import Notification

    avvisati = {
        user_id
        for (user_id,) in db.session.query(Notification.user_id).filter(
            Notification.action_url == pagina_del_turno(gara_id, turno)
        )
    }
    partite = Match.query.filter_by(gara_id=gara_id, round_number=turno).order_by(
        Match.id
    )
    for match in partite:
        if not match.is_bye and match.status != MatchStatus.PENDING.value:
            continue
        for giocatore in _giocatori(match):
            if giocatore.id not in avvisati:
                _avvisa_senza_tavolo(match, giocatore)


def dimentica_i_turni(gara_id: int, turni: List[int]) -> None:
    """I turni annullati non sono mai esistiti: i loro avvisi spariscono."""
    from models.notification.models import Notification

    Notification.query.filter(
        Notification.action_url.in_(  # type: ignore[attr-defined]
            [pagina_del_turno(gara_id, turno) for turno in turni]
        )
    ).delete(synchronize_session=False)


def _avvisa_senza_tavolo(match: Match, giocatore: Any) -> None:
    gara = match.gara
    if match.is_bye:
        con_prova = gara.odd_number_policy == OddNumberPolicy.BYE_WITH_CHALLENGE.value
        titolo = _l("Turno %(turno)s: hai la X", turno=match.round_number)
        messaggio = (
            _l(
                "Non hai un avversario: al suo posto c'è una prova. Gara: %(gara)s.",
                gara=gara.name,
            )
            if con_prova
            else _l(
                "In questo turno non hai un avversario. Gara: %(gara)s.",
                gara=gara.name,
            )
        )
    else:
        titolo = _l(
            "Turno %(turno)s: giochi con %(avversario)s",
            turno=match.round_number,
            avversario=_avversari(match, giocatore),
        )
        messaggio = (
            _l(
                "Ti avvisiamo appena si libera un tavolo. Gara: %(gara)s.",
                gara=gara.name,
            )
            if gara.get_available_tables()
            else _l("Gara: %(gara)s.", gara=gara.name)
        )
    _avvisa(match, giocatore, titolo, messaggio)


def _avvisa(
    match: Match, giocatore: Any, titolo: TestoNotifica, messaggio: TestoNotifica
) -> None:
    from models.notification.factory import NotificationFactory
    from models.notification.models import NotificationPriority, NotificationType

    _fai_scadere_i_precedenti(match.gara_id, giocatore.id)
    # La fabbrica scrive l'errore nel log e va avanti: un avviso non riuscito
    # non ferma il turno.
    NotificationFactory.create_bulk_notification(
        user_ids=[giocatore.id],
        notification_type=NotificationType.TURNO_DI_GARA,
        title=titolo,
        message=messaggio,
        priority=NotificationPriority.HIGH,
        related_entities={"gara_id": match.gara_id},
        action_url=pagina_del_turno(match.gara_id, match.round_number),
        action_text=_l("Apri la gara"),
    )


def _fai_scadere_i_precedenti(gara_id: int, user_id: int) -> None:
    from models.notification.models import (
        Notification,
        NotificationStatus,
        NotificationType,
    )

    Notification.query.filter(
        Notification.user_id == user_id,
        Notification.notification_type == NotificationType.TURNO_DI_GARA,
        Notification.action_url.startswith(f"/gara/{gara_id}#"),
        Notification.status.in_(  # type: ignore[attr-defined]
            [NotificationStatus.PENDING, NotificationStatus.SENT]
        ),
    ).update({"status": NotificationStatus.EXPIRED}, synchronize_session=False)


def _tutti(match: Match) -> List[Any]:
    trio = match.trio_match if match.is_trio else None
    terzo = trio.player3 if trio is not None else None
    return [g for g in (match.player1, match.player2, terzo) if g is not None]


def _giocatori(match: Match) -> List[Any]:
    """Chi va avvisato: i giocatori inventati di una prova non leggono."""
    return [g for g in _tutti(match) if not g.is_fittizio]


def _avversari(match: Match, giocatore: Any) -> str:
    return ", ".join(g.username for g in _tutti(match) if g.id != giocatore.id)
