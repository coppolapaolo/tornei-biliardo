"""Le regole del modulo semplice che non sono valori di un campo (ADR-090)."""

from datetime import date

import pytest

from models.competition.constants import DEFAULT_MIN_PARTICIPANTS
from models.competition.modulo_gara import (
    DISCIPLINE_SEMPLICI,
    DISTANZA_SEMPLICE,
    FORMATI_SEMPLICI,
    ModuloGara,
    nome_composto,
)
from models.matchmaking.configuration import MatchmakingStrategy, minimum_players_for
from models.status_enum import Discipline

pytestmark = pytest.mark.unit


def test_i_formati_sono_girone_ed_eliminazione_diretta():
    assert [f.strategia for f in FORMATI_SEMPLICI] == [
        MatchmakingStrategy.ROUND_ROBIN,
        MatchmakingStrategy.DIRECT_ELIMINATION,
    ]


def test_il_girone_va_da_tre_a_otto():
    """Decisione del committente, 2026-12-20: il girone del semplice parte da 3."""
    girone = FORMATI_SEMPLICI[0]
    assert girone.max_iscritti == 8
    assert girone.min_iscritti == 3


def test_il_girone_da_tre_e_accettato_dalla_strategia():
    """Il minimo del semplice non scende sotto quello che il girone regge."""
    from models.matchmaking.strategies.round_robin import RoundRobinStrategy

    girone = FORMATI_SEMPLICI[0]
    strategia = RoundRobinStrategy()
    assert girone.min_iscritti >= strategia.min_players
    assert strategia.supports_byes
    # Tre giocatori: tre turni, ognuno riposa una volta (SPECIFICHE.md).
    assert strategia.get_total_rounds_needed(girone.min_iscritti) == 3


def test_il_completo_parte_ancora_da_sei():
    assert DEFAULT_MIN_PARTICIPANTS == 6


def test_l_eliminazione_diretta_va_da_quattro_a_trentadue():
    """Il 4 è il tabellone più piccolo del dominio, non un numero scritto qui."""
    elim = FORMATI_SEMPLICI[1]
    assert elim.min_iscritti == 4
    assert elim.min_iscritti == minimum_players_for(elim.strategia.value)
    assert elim.max_iscritti == 32


def test_discipline_e_distanza_della_tavola():
    assert DISCIPLINE_SEMPLICI == (
        Discipline.NINE_BALL,
        Discipline.EIGHT_BALL,
        Discipline.TEN_BALL,
    )
    assert DISTANZA_SEMPLICE == 5


@pytest.mark.parametrize(
    "grezzo, atteso",
    [
        ("semplice", ModuloGara.SEMPLICE),
        (" Completa ", ModuloGara.COMPLETA),
        ("esperto", None),
        (None, None),
    ],
)
def test_normalize(grezzo, atteso):
    assert ModuloGara.normalize(grezzo) is atteso


def test_il_nome_si_compone_da_disciplina_e_data(app):
    with app.test_request_context():
        assert (
            nome_composto(Discipline.NINE_BALL.value, date(2027, 8, 12))
            == "Palla 9 del 12 agosto"
        )
