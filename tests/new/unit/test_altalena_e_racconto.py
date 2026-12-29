"""L'altalena di un testa a testa, e la frase che racconta una partita."""

import pytest

from models.grafici.altalena import NODI_SEPARATI, altalena
from models.sfide.fine import racconto


@pytest.fixture(autouse=True)
def _lingua(app):
    with app.test_request_context():
        yield


def _passi(*versi):
    return [(verso, "") for verso in versi]


def test_senza_passi_non_c_e_disegno():
    assert altalena([]) is None


def test_sale_con_una_vittoria_scende_con_una_sconfitta_e_col_pari_resta():
    """SPECIFICHE.md: «sale di uno con una vittoria, scende di uno con una
    sconfitta, e col pari resta dov'è»."""
    disegno = altalena(_passi(1, 0, -1, -1))
    su, pari, meta, sotto = [nodo.y for nodo in disegno.nodi]
    assert su == pari < meta == 50 < sotto
    assert disegno.saldo == -1


def test_una_vittoria_sola_non_sembra_una_fuga():
    una = altalena(_passi(1)).nodi[0].y
    fuga = altalena(_passi(1, 1, 1)).nodi[-1].y
    assert 50 > una > fuga


@pytest.mark.parametrize("quanti", [1, 8, 200])
def test_i_nodi_stanno_nel_riquadro_e_le_strisce_lo_coprono(quanti):
    nodi = altalena(_passi(*[1] * quanti)).nodi
    assert all(0 < nodo.x < 100 and 0 < nodo.y < 100 for nodo in nodi)
    assert nodi[0].inizio == 0
    assert nodi[-1].inizio + nodi[-1].larghezza == pytest.approx(100)


def test_troppi_nodi_lasciano_solo_il_filo():
    assert not altalena(_passi(*[1] * NODI_SEPARATI)).fitta
    assert altalena(_passi(*[1] * (NODI_SEPARATI + 1))).fitta


@pytest.mark.parametrize(
    "triangoli, frase",
    [
        ("IIII", "Sempre avanti tu."),
        ("AAIA", "Sempre avanti Ada."),
        ("IAIIAAII", "Dal 3–3 hai chiuso con 2 triangoli di fila."),
        ("AIAA", "Dal 1–1 Ada ha chiuso con 2 triangoli di fila."),
        ("AAAIIIII", "Eri sotto 0–3 e l'hai ribaltata."),
        ("IIAAA", "Eri avanti 2–0, poi Ada l'ha ribaltata."),
        ("IAIAI", "Decisa dall'ultimo triangolo, sul 2–2."),
        ("IAIIAI", "Siete stati pari fino al 1–1."),
        ("IA", "Finita in parità."),
        ("", None),
    ],
)
def test_la_partita_in_una_frase(triangoli, frase):
    """I = vinto da chi legge, A = dall'altra persona."""
    assert racconto([t == "I" for t in triangoli], "Ada") == frase
