"""Il ritmo dei triangoli dice se una partita è stata segnata al tavolo."""

import pytest

from scripts.quanti_triangoli_dal_vivo import come_e_segnata


def _righe(*secondi):
    return [
        (f"2026-01-01 20:{s // 60:02d}:{s % 60:02d}" if s is not None else None,)
        for s in secondi
    ]


@pytest.mark.unit
@pytest.mark.parametrize(
    "secondi, atteso",
    [
        ((0, 300, 720, 1000), "dal vivo"),
        ((0, 0, 1, 1), "tutta insieme"),
        ((0, 10, 22, 31), "in fretta"),
        ((0, 300), "non si sa"),
        ((0, 300, None), "non si sa"),
    ],
)
def test_come_e_segnata(secondi, atteso):
    assert come_e_segnata(_righe(*secondi)) == atteso
