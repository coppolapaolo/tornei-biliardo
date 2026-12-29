"""Durante la gara ognuno riceve avversario e tavolo (ADR-114).

SPECIFICHE.md, «Avvisi sul telefono»: chi gioca è avvisato quando comincia il
turno e quando la sua partita riceve un tavolo.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from models import User
from models.base import utc_now
from models.competition.inscription_service import InscriptionService
from models.competition.round_cancellation import RoundCancellationService
from models.competition.round_service import RoundService
from models.competition.services import GaraService
from models.match.match_service import MatchService
from models.match.models import Match
from models.match.table_assignment_service import TableAssignmentService
from models.matchmaking.configuration import MatchmakingStrategy, OddNumberPolicy
from models.notification.models import (
    Notification,
    NotificationStatus,
    NotificationType,
)
from models.status_enum import Discipline, MatchStatus
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


def _utente(db_session, ruolo: str) -> User:
    segno = uuid.uuid4().hex[:8]
    utente = User(username=f"{ruolo}_{segno}", email=f"{segno}@test.local", role=ruolo)
    utente.set_password("x")
    db_session.add(utente)
    db_session.commit()
    return utente


@pytest.fixture
def avvia(db_session):
    def costruisci(
        giocatori=4,
        tavoli=("1", "2"),
        strategia=MatchmakingStrategy.ROUND_ROBIN.value,
        dispari=OddNumberPolicy.BYE.value,
    ):
        gara = GaraService.create_gara(
            campionato_id=None,
            number=1,
            name="Coppa dei turni",
            date=date.today() + timedelta(days=7),
            location="Sala",
            description="",
            rounds_count=3,
            min_participants=2,
            max_participants=16,
            entry_fee=0.0,
            discipline=Discipline.EIGHT_BALL.value,
            distance=3,
            is_race_to=True,
            director_id=_utente(db_session, UserRole.DIRECTOR.value).id,
            matchmaking_strategy=strategia,
            first_round_policy="random",
            odd_number_policy=dispari,
            anti_rematch_enabled=strategia == MatchmakingStrategy.AMALFI.value,
        )
        gara.set_available_tables(list(tavoli))
        InscriptionService.open_inscriptions(
            gara.id, utc_now() - timedelta(hours=1), utc_now() + timedelta(hours=1)
        )
        for _ in range(giocatori):
            InscriptionService.inscribe_user(
                _utente(db_session, UserRole.PLAYER.value).id, gara.id
            )
        RoundService.start_first_round(gara.id)
        return gara

    return costruisci


def _avvisi(user_id: int | None = None) -> list[Notification]:
    query = Notification.query.filter_by(
        notification_type=NotificationType.TURNO_DI_GARA
    )
    if user_id is not None:
        query = query.filter_by(user_id=user_id)
    return query.order_by(Notification.id).all()


def _partite(gara, turno=1) -> list[Match]:
    return (
        Match.query.filter_by(gara_id=gara.id, round_number=turno)
        .order_by(Match.id)
        .all()
    )


def _chiudi(match: Match) -> None:
    match.player1_score, match.player2_score = 3, 0
    match.winner_id = match.player1_id
    MatchService.to_completed(match.id, closed_by_director=True)


def test_chi_ha_un_tavolo_riceve_un_avviso_solo_con_avversario_e_tavolo(avvia):
    gara = avvia()
    assert len(_avvisi()) == 4
    for match in _partite(gara):
        (avviso,) = _avvisi(match.player1_id)
        assert avviso.title == f"Turno 1: tavolo {match.table_assignment}"
        assert match.player2.username in avviso.message
        assert match.player1.username not in avviso.message
        assert avviso.action_url == f"/gara/{gara.id}#turno-1"


def test_chi_aspetta_sa_l_avversario_e_poi_il_tavolo(avvia):
    gara = avvia(tavoli=("7",))
    in_gioco, in_attesa = sorted(
        _partite(gara), key=lambda m: m.table_assignment is None
    )
    (prima,) = _avvisi(in_attesa.player1_id)
    assert prima.title == f"Turno 1: giochi con {in_attesa.player2.username}"
    assert "tavolo" in prima.message

    _chiudi(in_gioco)

    prima, poi = _avvisi(in_attesa.player1_id)
    assert poi.title == "Turno 1: tavolo 7"
    # Ne resta da leggere uno solo, quello che vale adesso.
    assert prima.status == NotificationStatus.EXPIRED
    assert poi.status != NotificationStatus.EXPIRED


def test_senza_tavoli_configurati_non_si_promette_un_tavolo(avvia):
    avvia(tavoli=())
    assert len(_avvisi()) == 4
    assert all("tavolo" not in a.title + a.message for a in _avvisi())


@pytest.mark.parametrize(
    "dispari, prova",
    [
        (OddNumberPolicy.BYE.value, False),
        (OddNumberPolicy.BYE_WITH_CHALLENGE.value, True),
    ],
)
def test_chi_ha_la_x_lo_sa(avvia, dispari, prova):
    gara = avvia(
        giocatori=5, strategia=MatchmakingStrategy.AMALFI.value, dispari=dispari
    )
    (x,) = [m for m in _partite(gara) if m.is_bye]
    (avviso,) = _avvisi(x.player1_id)
    assert avviso.title == "Turno 1: hai la X"
    assert ("prova" in avviso.message) is prova
    assert len(_avvisi()) == 5


def test_col_trio_gli_avversari_sono_due(avvia):
    gara = avvia(
        giocatori=5,
        strategia=MatchmakingStrategy.AMALFI.value,
        dispari=OddNumberPolicy.TRIO.value,
    )
    (trio,) = [m for m in _partite(gara) if m.is_trio]
    (avviso,) = _avvisi(trio.trio_match.player3_id)
    assert trio.player1.username in avviso.message
    assert trio.player2.username in avviso.message


def test_con_la_formula_casuale_il_turno_si_annuncia_quando_comincia(avvia):
    """I turni nascono tutti all'avvio: annunciarli allora direbbe tre avversari."""
    gara = avvia(tavoli=(), strategia=MatchmakingStrategy.RANDOM.value)
    prima, seconda = _partite(gara)
    assert len(_avvisi()) == 4

    _chiudi(prima)
    assert len(_avvisi()) == 4
    _chiudi(seconda)

    del_secondo = [a for a in _avvisi() if a.title.startswith("Turno 2")]
    assert len(del_secondo) == 4
    assert len(_avvisi()) == 8


def test_il_tavolo_cambiato_si_dice_a_tutte_e_due_le_partite(avvia, db_session):
    gara = avvia()
    una, altra = _partite(gara)
    suo, dell_altra = una.table_assignment, altra.table_assignment
    riuscito, messaggio, _scambiata = TableAssignmentService.reassign_table(
        una.id, dell_altra
    )
    assert riuscito, messaggio
    assert _avvisi(una.player1_id)[-1].title == f"Turno 1: tavolo {dell_altra}"
    assert _avvisi(altra.player1_id)[-1].title == f"Turno 1: tavolo {suo}"


def test_il_turno_annullato_porta_via_i_suoi_avvisi(avvia):
    gara = avvia()
    RoundCancellationService.cancel_first_round_startup(gara.id)
    assert _avvisi() == []

    RoundService.start_first_round(gara.id)
    assert len(_avvisi()) == 4


def test_la_partita_chiusa_non_annuncia_un_tavolo(avvia):
    from models.match.avvisi_turno import avvisa_del_tavolo

    match = _partite(avvia())[0]
    match.status = MatchStatus.CLOSED_UNILATERALLY.value
    prima = len(_avvisi())
    avvisa_del_tavolo(match)
    assert len(_avvisi()) == prima
