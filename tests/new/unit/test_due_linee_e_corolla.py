"""La geometria di «Andamento» e «Funzioni» (ADR-125)."""

from datetime import date, timedelta

import pytest

from models.grafici.corolla import corolla
from models.grafici.due_linee import due_linee
from models.kpi.periodo import Periodo

GIORNI = [date(2026, 12, 1) + timedelta(days=n) for n in range(3)]


def test_i_due_periodi_stanno_sulla_stessa_scala():
    linee = due_linee(GIORNI, [1, 2, 4], [8, 0, 0])
    assert [p.y for p in linee.passi] == [88.75, 77.5, 55.0]
    assert linee.tracciato_prima.startswith("0.00,10.00")
    assert [(p.valore, p.prima) for p in linee.passi] == [(1, 8), (2, 0), (4, 0)]


def test_senza_un_periodo_prima_c_e_una_linea_sola():
    linee = due_linee(GIORNI, [0, 0, 0], None)
    assert linee.tracciato_prima == ""
    assert [(p.y, p.prima) for p in linee.passi] == [(100, None)] * 3


def test_un_petalo_a_zero_si_tocca_ma_non_si_vede():
    pieno, vuoto = corolla([(4, 1), (0, 0)]).petali
    assert pieno.tracciato and pieno.tracciato_dentro
    assert (vuoto.tracciato, vuoto.tracciato_dentro) == ("", "")
    assert vuoto.bersaglio


def test_tutti_a_zero_non_dividono_per_zero():
    assert [p.quanti for p in corolla([(0, 0)] * 3).petali] == [0, 0, 0]


@pytest.mark.parametrize("periodo", list(Periodo))
def test_i_periodi_sono_fatti_di_passi_interi(periodo):
    assert periodo.giorni % periodo.passo == 0
    oggi = date(2026, 12, 30)
    primo = periodo.primo_giorno(oggi)
    assert (oggi - primo).days == periodo.giorni - 1
    assert (primo - periodo.primo_giorno_di_prima(oggi)).days == periodo.giorni


def test_si_confronta_solo_se_l_app_c_era_gia():
    oggi = date(2026, 12, 30)
    inizio = Periodo.MESE.primo_giorno_di_prima(oggi)
    assert Periodo.MESE.confrontabile(oggi, {1: inizio, 2: oggi})
    assert not Periodo.MESE.confrontabile(oggi, {1: inizio + timedelta(days=1)})
    assert not Periodo.MESE.confrontabile(oggi, {})
