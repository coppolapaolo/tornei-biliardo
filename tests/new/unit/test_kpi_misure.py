"""Le definizioni dei KPI (ADR-100): settimane, zone, ritorno, coppie chiuse."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest

from models.kpi.attivita import Attivita, Funzione
from models.kpi.calendario import giorno_locale, lunedi, settimane_complete
from models.kpi.misure import (
    Quota,
    attivi_per_settimana,
    chi_arriva_alla_tappa,
    chi_comincia,
    chi_torna,
    coppie_chiuse,
    uso_delle_funzioni,
)
from models.kpi.presenze import Presenza
from models.kpi.zone import zone
from models.location.vicino import Luogo

pytestmark = pytest.mark.unit

LUNEDI = date(2026, 11, 30)


def _fa(user_id: int, giorno: date, funzione: Funzione = Funzione.SFIDA) -> Attivita:
    return Attivita(user_id, funzione, giorno)


def _mezzogiorno(giorno: date) -> datetime:
    return datetime.combine(giorno, time(12))


def _luogo(id: int, citta: str, lat=None, lng=None) -> Luogo:
    return Luogo(id, f"Sala {id}", citta, None, lat, lng)


UDINE = _luogo(1, "Udine", 46.06, 13.24)
CIVIDALE = _luogo(2, "Cividale", 46.09, 13.43)
ROMA = _luogo(3, "Roma", 41.90, 12.50)


class TestCalendario:
    @pytest.mark.parametrize(
        "utc, giorno",
        [
            # D'inverno l'Italia è avanti di un'ora, d'estate di due.
            (datetime(2026, 1, 10, 22, 59), date(2026, 1, 10)),
            (datetime(2026, 1, 10, 23, 0), date(2026, 1, 11)),
            (datetime(2026, 7, 10, 21, 59), date(2026, 7, 10)),
            (datetime(2026, 7, 10, 22, 0), date(2026, 7, 11)),
        ],
    )
    def test_il_giorno_e_quello_dell_orologio_della_sala(self, utc, giorno):
        assert giorno_locale(utc) == giorno

    def test_la_settimana_va_da_lunedi_a_domenica(self):
        assert lunedi(LUNEDI) == LUNEDI
        assert lunedi(LUNEDI + timedelta(days=6)) == LUNEDI
        assert lunedi(LUNEDI + timedelta(days=7)) == LUNEDI + timedelta(days=7)

    def test_la_settimana_in_corso_non_e_completa(self):
        domenica = LUNEDI + timedelta(days=6)
        assert settimane_complete(domenica, 2) == [
            LUNEDI - timedelta(days=14),
            LUNEDI - timedelta(days=7),
        ]


class TestChiComincia:
    def test_conta_chi_fa_qualcosa_entro_sette_giorni(self):
        persone = {1: LUNEDI, 2: LUNEDI, 3: LUNEDI}
        attivita = [
            _fa(1, LUNEDI + timedelta(days=7)),
            _fa(2, LUNEDI + timedelta(days=8)),
        ]
        assert chi_comincia(persone, attivita, [LUNEDI]) == {LUNEDI: Quota(1, 3)}

    def test_le_partite_riscattate_non_contano_come_inizio(self):
        attivita = [_fa(1, LUNEDI - timedelta(days=30))]
        assert chi_comincia({1: LUNEDI}, attivita, [LUNEDI])[LUNEDI].quanti == 0

    def test_una_settimana_senza_iscritti_non_ha_percentuale(self):
        quota = chi_comincia({}, [], [LUNEDI])[LUNEDI]
        assert quota == Quota(0, 0)
        assert quota.percento is None


class TestChiTorna:
    ISCRITTO = date(2026, 6, 1)

    def _torna(self, giorni_dopo: int, al: date = date(2026, 12, 1)) -> dict:
        attivita = [
            _fa(1, self.ISCRITTO),
            _fa(1, self.ISCRITTO + timedelta(days=giorni_dopo)),
        ]
        return chi_torna({1: self.ISCRITTO}, attivita, al)[self.ISCRITTO]

    @pytest.mark.parametrize("giorni, torna", [(20, 0), (21, 1), (35, 1), (36, 0)])
    def test_la_finestra_e_una_settimana_prima_e_una_dopo(self, giorni, torna):
        assert self._torna(giorni)[4] == Quota(torna, 1)

    def test_chi_non_ha_cominciato_non_si_conta(self):
        assert chi_torna({1: self.ISCRITTO}, [], date(2026, 12, 1)) == {}

    def test_si_aspetta_la_fine_della_finestra(self):
        ultimo_giorno = self.ISCRITTO + timedelta(days=35)
        assert self._torna(28, al=ultimo_giorno)[4] == Quota(0, 0)
        assert self._torna(28, al=ultimo_giorno + timedelta(days=1))[4] == Quota(1, 1)


class TestUso:
    def test_riusata_vuol_dire_in_un_altro_giorno(self):
        attivita = [_fa(1, LUNEDI), _fa(1, LUNEDI), _fa(2, LUNEDI)]
        attivita.append(_fa(2, LUNEDI + timedelta(days=1)))
        sfida = uso_delle_funzioni(attivita)[0]
        assert (sfida.funzione, sfida.provata, sfida.riusata) == (Funzione.SFIDA, 2, 1)

    def test_le_funzioni_mai_usate_si_vedono(self):
        assert {uso.funzione for uso in uso_delle_funzioni([])} == set(Funzione)

    def test_chi_usa_due_funzioni_e_una_persona_attiva_sola(self):
        attivita = [_fa(1, LUNEDI), _fa(1, LUNEDI, Funzione.GARA)]
        assert attivi_per_settimana(attivita, [LUNEDI]) == {LUNEDI: 1}


def _serata(sala_id, giocatori, giorno=LUNEDI, primo_id=0):
    """Una partita per coppia di ``giocatori`` nella sala."""
    return [
        Presenza(("sfida", primo_id + i // 2), g, _mezzogiorno(giorno), sala_id)
        for i, g in enumerate(giocatori)
    ]


class TestZone:
    SETTIMANE = [LUNEDI + timedelta(days=7 * n) for n in range(4)]

    def _stagione(self, quante_settimane, quanti):
        return [
            p
            for n, settimana in enumerate(self.SETTIMANE[:quante_settimane])
            for p in _serata(1, range(quanti), settimana, primo_id=100 * n)
        ]

    @pytest.mark.parametrize(
        "settimane, persone, viva", [(3, 6, True), (2, 6, False), (4, 5, False)]
    )
    def test_viva_con_sei_persone_in_tre_settimane_su_quattro(
        self, settimane, persone, viva
    ):
        presenze = self._stagione(settimane, persone)
        [udine], _ = zone(presenze, {1: UDINE}, range(10), [])
        assert udine.e_viva(self.SETTIMANE) is viva

    def test_i_non_registrati_si_contano_a_parte(self):
        presenze = self._stagione(4, 6)
        [udine], _ = zone(presenze, {1: UDINE}, range(3), range(3, 6))
        assert udine.quante_persone(self.SETTIMANE) == [3] * 4
        assert len(udine.non_registrati[LUNEDI]) == 3
        assert not udine.e_viva(self.SETTIMANE)

    def test_le_sale_entro_trenta_km_sono_una_zona_sola(self):
        presenze = _serata(2, [1, 2]) + _serata(1, [3, 4, 5, 6], primo_id=10)
        presenze += _serata(3, [7, 8], primo_id=20)
        luoghi = {1: UDINE, 2: CIVIDALE, 3: ROMA}
        trovate, _ = zone(presenze, luoghi, range(10), [])
        assert [(z.nome, set(z.sale)) for z in trovate] == [
            ("Udine", {1, 2}),
            ("Roma", {3}),
        ]

    def test_senza_coordinate_decide_la_citta(self):
        luoghi = {1: _luogo(1, "Udine"), 2: _luogo(2, "UDINE "), 3: _luogo(3, "")}
        presenze = _serata(1, [1, 2]) + _serata(2, [3, 4], primo_id=10)
        presenze += _serata(3, [5, 6], primo_id=20)
        trovate, _ = zone(presenze, luoghi, range(10), [])
        assert [set(z.sale) for z in trovate] == [{1, 2}, {3}]

    def test_le_partite_senza_sala_si_contano(self):
        trovate, senza_sala = zone(_serata(None, [1, 2, 3, 4]), {}, range(10), [])
        assert (trovate, senza_sala) == ([], 2)


class TestCoppieChiuse:
    def _sfide(self, uno, due, quante, primo_id=0):
        return [
            Presenza(("sfida", primo_id + n), g, _mezzogiorno(LUNEDI), None)
            for n in range(quante)
            for g in (uno, due)
        ]

    def test_dieci_sfide_sempre_fra_loro(self):
        assert coppie_chiuse(self._sfide(1, 2, 10)) == [frozenset({1, 2})]
        assert coppie_chiuse(self._sfide(1, 2, 9)) == []

    def test_basta_che_uno_dei_due_giochi_con_altri(self):
        altre = self._sfide(1, 3, 3, primo_id=100)
        assert coppie_chiuse(self._sfide(1, 2, 10) + altre) == []

    def test_contano_anche_le_partite_di_gara(self):
        gara = [Presenza(("gara", n), 1, _mezzogiorno(LUNEDI), None) for n in range(3)]
        assert coppie_chiuse(self._sfide(1, 2, 10) + gara) == []


class TestChiArrivaAllaTappa:
    AL = date(2026, 12, 27)

    def test_conta_chi_ci_arriva_entro_trenta_giorni(self):
        persone = {n: date(2026, 11, 2) for n in (1, 2, 3)}
        raggiunta = {1: date(2026, 12, 2), 2: date(2026, 12, 3)}
        quote = chi_arriva_alla_tappa(persone, raggiunta, self.AL)
        assert quote == {date(2026, 11, 1): Quota(1, 3)}

    def test_chi_non_ha_avuto_i_suoi_giorni_non_conta(self):
        persone = {1: date(2026, 11, 27)}
        assert chi_arriva_alla_tappa(persone, {1: date(2026, 11, 28)}, self.AL) == {}

    def test_la_tappa_fatta_da_non_registrato_vale(self):
        persone = {1: date(2026, 11, 2)}
        quote = chi_arriva_alla_tappa(persone, {1: date(2026, 9, 1)}, self.AL)
        assert quote[date(2026, 11, 1)] == Quota(1, 1)
