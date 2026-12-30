"""«Come va» una sala: le regole sulle presenze, senza database."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from itertools import count

import pytest

from models.grafici.settimana import settimana
from models.kpi.presenze import Presenza
from models.statistiche.sala import (
    Frequenza,
    alla_prima_volta,
    composizione,
    fascia,
    frequenza,
    persone,
    quando,
    serata,
    tavoli,
)

pytestmark = pytest.mark.unit

_numeri = count(1)


def _partita(quando_: datetime, *chi: int, tipo: str = "sfida"):
    """Le presenze di una partita finita a quell'ora UTC."""
    chiave = (tipo, next(_numeri))
    return [Presenza(chiave, uno, quando_, 1) for uno in chi]


def _il(giorno: date, *chi: int, **campi):
    return _partita(datetime.combine(giorno, time(20)), *chi, **campi)


class TestSerata:
    def test_l_una_di_notte_e_ancora_la_sera_prima(self):
        # In Italia sono le 00:30 di sabato 5 dicembre.
        (presenza,) = _partita(datetime(2026, 12, 4, 23, 30), 1)
        assert serata(presenza) == date(2026, 12, 4)

    @pytest.mark.parametrize(
        "ora, attesa",
        [(6, 0), (16, 0), (17, 1), (19, 1), (20, 2), (22, 3), (23, 3), (0, 3), (5, 3)],
    )
    def test_le_fasce_coprono_le_ventiquattro_ore(self, ora, attesa):
        assert fascia(time(ora, 59)) == attesa


class TestPersone:
    OGGI = date(2026, 12, 10)

    def test_il_mese_in_corso_contro_gli_stessi_giorni_di_quello_prima(self):
        presenze = [
            *_il(date(2026, 12, 3), 1, 2),
            *_il(date(2026, 12, 9), 1, 3),
            *_il(date(2026, 11, 10), 1, 4),
            *_il(date(2026, 11, 11), 5, 6),
        ]
        esito = persone(presenze, self.OGGI, 12)
        assert (esito.questo_mese, esito.mese_prima) == (3, 2)

    def test_la_linea_non_comincia_prima_della_prima_partita(self):
        presenze = [*_il(date(2026, 9, 3), 1, 2), *_il(date(2026, 12, 3), 1, 2, 3)]
        curva = persone(presenze, self.OGGI, 12).linea
        assert curva is not None
        assert [p.campione.valore for p in curva.punti] == [2, 0, 0, 3]

    def test_tre_mesi_sono_tre_punti(self):
        presenze = [*_il(date(2025, 1, 3), 1, 2)]
        curva = persone(presenze, self.OGGI, 3).linea
        assert curva is not None
        assert [p.campione.giorno.month for p in curva.punti] == [10, 11, 12]


class TestFrequenza:
    def test_abituale_e_almeno_un_giorno_al_mese_in_media(self):
        oggi = date(2026, 12, 30)
        inizio = date(2026, 10, 1)
        presenze = [*_il(inizio, 1, 2, 3)]
        for giorni in (30, 60):
            presenze += _il(inizio + timedelta(days=giorni), 1, 4)
        presenze += _il(inizio + timedelta(days=30), 2)
        # Tre mesi: 1 è venuto tre volte, 2 e 4 due, 3 una.
        assert frequenza(presenze, oggi) == Frequenza(1, 2, 1)

    def test_due_partite_nella_stessa_sera_sono_un_giorno(self):
        sera = date(2026, 12, 1)
        presenze = [*_il(sera, 1, 2), *_il(sera, 1, 2)]
        assert frequenza(presenze, sera).una_volta == 2

    def test_nessuno(self):
        assert frequenza([], date(2026, 12, 1)).persone == 0


class TestQuando:
    def test_conta_le_partite_e_non_le_persone(self):
        # Due martedì: le 20 UTC sono le 21 in Italia.
        presenze = [*_il(date(2026, 12, 1), 1, 2), *_il(date(2026, 12, 8), 1, 2)]
        presenze += _partita(datetime(2026, 12, 11, 22), 3, 4)
        esito = quando(presenze, date(2026, 12, 14))
        assert esito.pieno == (1, 2)
        assert esito.a_settimana(2) == 1
        accese = {(c.giorno, c.fascia): c.quante for c in esito.ruota.caselle}
        assert {k: v for k, v in accese.items() if v} == {(1, 2): 2, (4, 3): 1}

    def test_la_ruota_ha_una_casella_per_giorno_e_fascia(self):
        ruota = settimana({(0, 0): 1, (6, 3): 10}, 4)
        assert len(ruota.caselle) == 28
        assert ruota.caselle[0].tono > 0
        assert ruota.caselle[-1].tono == 100
        assert ruota.giorni[0][1] == min(y for _x, y in ruota.giorni)


class TestTavoliEComposizione:
    def test_un_tavolo_mai_usato_si_vede_e_uno_fuori_elenco_anche(self):
        elenco = tavoli(["1", "2"], {"2": 4, "TV": 2})
        assert [(t.nome, t.partite, t.tono) for t in elenco] == [
            ("1", 0, 0),
            ("2", 4, 100),
            ("TV", 2, 50),
        ]

    def test_sotto_cinque_partite_niente_percentuale(self):
        giorno = date(2026, 12, 1)
        presenze = [p for _ in range(4) for p in _il(giorno, 1, 2, tipo="gara")]
        assert composizione(presenze).quota_di_gara is None
        presenze += _il(giorno, 1, 2)
        assert composizione(presenze).quota_di_gara == 80

    def test_la_prima_volta_e_la_piu_vecchia(self):
        dopo = _il(date(2026, 12, 8), 1)
        prima = _il(date(2026, 12, 1), 1, tipo="gara")
        assert alla_prima_volta([*dopo, *prima])[1].partita[0] == "gara"
