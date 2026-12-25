"""«Questo turno è chiuso?» ha una risposta sola (`models/match/turni.py`)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from models.match.turni import turni_chiusi
from models.status_enum import MatchStatus

pytestmark = pytest.mark.unit

DIRETTORE = MatchStatus.CLOSED_UNILATERALLY.value
GIOCATORI = MatchStatus.CONFIRMED_BY_BOTH.value


def _partite(*righe):
    return [SimpleNamespace(round_number=n, status=stato) for n, stato in righe]


def test_chiuso_quando_ogni_sua_partita_e_conclusa():
    """Vale quanto l'altra la chiusura del direttore e quella dei giocatori."""
    partite = _partite((1, DIRETTORE), (1, GIOCATORI), (2, DIRETTORE))
    assert turni_chiusi(partite) == {1, 2}


@pytest.mark.parametrize("aperta", [MatchStatus.PENDING.value, "playing"])
def test_una_partita_aperta_tiene_aperto_il_suo_turno_e_non_gli_altri(aperta):
    partite = _partite((1, aperta), (1, DIRETTORE), (2, DIRETTORE))
    assert turni_chiusi(partite) == {2}


def test_senza_partite_non_c_e_nessun_turno_chiuso():
    assert turni_chiusi([]) == set()


def test_una_partita_senza_turno_non_conta():
    assert turni_chiusi(_partite((None, DIRETTORE))) == set()
