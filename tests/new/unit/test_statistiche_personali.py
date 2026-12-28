"""I conti di «Le tue statistiche» (ADR-111), sulle voci e senza database."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from itertools import count
from typing import Dict, Optional, Tuple
from zoneinfo import ZoneInfo

import pytest

from models.partite.voce import MatchEntry
from models.rating.rack_engine import probabilita_rack
from models.rating.storia import Passo
from models.statistiche.domanda import Domanda, Periodo
from models.statistiche.elo import curva_elo
from models.statistiche.fatti import fatti
from models.statistiche.gare import MIN_GARE, piazzamenti, sezione_gare
from models.statistiche.partite import (
    avversari,
    esiti,
    finite_all_ultimo,
    per_disciplina,
    per_forza,
    sezione_partite,
)
from models.status_enum import Discipline

pytestmark = pytest.mark.unit

ROMA = ZoneInfo("Europe/Rome")
OGGI = date(2026, 12, 28)
_id = count(1)


def _voce(mio=5, suo=3, *, giorni_fa=0, avversario=(2, "Bea"), **campi) -> MatchEntry:
    quando = datetime(2026, 12, 28, 20) - timedelta(days=giorni_fa)
    base = dict(
        source="individual",
        match_id=next(_id),
        context="individuale",
        played_on=quando.date(),
        ended_at=quando,
        opponents=[avversario[1]],
        opponent_ids=(avversario[0],),
        my_score=mio,
        opponent_score=suo,
        outcome="won" if mio > suo else "lost" if mio < suo else "tie",
        discipline=Discipline.EIGHT_BALL.value,
        venue=None,
        competition=None,
        racks_won=mio,
        racks_lost=suo,
    )
    base.update(campi)
    return MatchEntry(**base)


def _domanda(periodo=Periodo.DODICI_MESI) -> Domanda:
    return Domanda(user_id=1, oggi=OGGI, fuso=ROMA, periodo=periodo)


def _giorno(voce: MatchEntry) -> date:
    return _domanda().giorno_di(voce)


def _passi(
    *coppie: Tuple[MatchEntry, float, Optional[float]],
) -> Dict[Tuple[str, int], Passo]:
    return {
        (v.source, v.match_id): Passo(
            partita=(v.source, v.match_id),
            quando=v.ended_at,
            prima=mio,
            dopo=mio,
            avversario=suo,
        )
        for v, mio, suo in coppie
    }


class TestDomanda:
    def test_dodici_mesi_comprendono_oggi_e_non_lo_stesso_giorno_dell_anno_prima(self):
        domanda = _domanda()
        assert domanda.dal == date(2025, 12, 29)
        assert domanda.comprende(OGGI)
        assert not domanda.comprende(date(2025, 12, 28))

    def test_sempre_non_ha_inizio_ma_il_quadrante_resta_di_un_anno(self):
        domanda = _domanda(Periodo.SEMPRE)
        assert domanda.dal is None and domanda.dal_istante is None
        assert domanda.dal_per_l_anno == date(2025, 12, 29)

    def test_il_confine_e_la_mezzanotte_di_chi_legge(self):
        assert _domanda().dal_istante == datetime(2025, 12, 28, 23)

    def test_la_partita_dopo_mezzanotte_cade_nel_giorno_di_chi_legge(self):
        voce = _voce(ended_at=datetime(2026, 12, 27, 23, 30))
        assert _domanda().giorno_di(voce) == OGGI

    def test_una_partita_di_gara_cade_nel_giorno_della_gara(self):
        voce = _voce(
            source="tournament",
            gara_id=4,
            played_on=date(2026, 5, 2),
            ended_at=datetime(2026, 5, 3, 0, 30),
        )
        assert _domanda().giorno_di(voce) == date(2026, 5, 2)

    @pytest.mark.parametrize("valore", [None, "", "ieri"])
    def test_un_periodo_sconosciuto_vale_dodici_mesi(self, valore):
        assert Periodo.da_valore(valore) is Periodo.DODICI_MESI


class TestUltimoTriangolo:
    def test_conta_chi_finisce_con_un_triangolo_di_scarto(self):
        voci = [_voce(5, 4), _voce(4, 5), _voce(5, 3), _voce(3, 3)]
        assert esiti(finite_all_ultimo(voci)).giocate == 2

    def test_vale_il_punteggio_con_il_vantaggio_dell_handicap(self):
        # 5-4 partendo da 2-0: ha vinto tre triangoli e ne ha persi quattro.
        voce = _voce(5, 4, racks_won=3, racks_lost=4)
        assert finite_all_ultimo([voce]) == [voce]

    def test_due_set_a_uno_non_sono_l_ultimo_triangolo(self):
        assert not finite_all_ultimo(
            [_voce(2, 1, is_multi_set=True), _voce(5, 4, is_trio=True)]
        )


class TestPerForza:
    def test_le_attese_sono_quelle_del_motore_dell_elo(self):
        voci = [_voce(5, 5 - 2) for _ in range(5)]
        passi = _passi(*((v, 1200, 1300) for v in voci))

        sezione = per_forza(voci, passi, _giorno)

        assert sezione is not None
        deboli, pari, forti = sezione.fasce
        assert (deboli.esiti.giocate, pari.esiti.giocate) == (0, 0)
        assert (forti.vinti, forti.giocati, forti.quota) == (25, 40, 62)
        assert forti.attesi == pytest.approx(40 * probabilita_rack(1200, 1300))
        assert forti.quota_attesa == 33

    def test_cinquanta_punti_sono_ancora_alla_pari(self):
        voci = [_voce() for _ in range(5)]
        passi = _passi(*((v, 1200, 1250) for v in voci))
        sezione = per_forza(voci, passi, _giorno)
        assert sezione is not None
        assert sezione.fasce[1].esiti.giocate == 5

    def test_sotto_cinque_partite_non_si_dice(self):
        voci = [_voce() for _ in range(4)]
        passi = _passi(*((v, 1200, 1300) for v in voci))
        assert per_forza(voci, passi, _giorno) is None

    def test_restano_fuori_le_partite_senza_elo_e_quelle_a_tre(self):
        con_elo = [_voce() for _ in range(5)]
        a_tre, forfait = _voce(is_trio=True), _voce()
        passi = _passi(*((v, 1200, 1300) for v in con_elo), (a_tre, 1200, None))
        sezione = per_forza([*con_elo, a_tre, forfait], passi, _giorno)
        assert sezione is not None
        assert len(sezione.sciame.bilie) == 5


class TestAvversari:
    def test_dal_piu_affrontato_col_filo_dal_piu_vecchio(self):
        ada, bea = (3, "Ada"), (2, "Bea")
        voci = [  # dalla più recente
            _voce(1, 5, avversario=bea),
            _voce(5, 1, avversario=ada),
            _voce(5, 1, avversario=bea),
            _voce(5, 1, avversario=bea),
        ]
        primo, secondo = avversari(voci, _giorno)
        assert (primo.nome, primo.esiti.vinte, primo.esiti.perse) == ("Bea", 2, 1)
        assert primo.filo.saldo == 1
        assert secondo.nome == "Ada"

    def test_una_partita_a_tre_non_e_un_testa_a_testa(self):
        a_tre = _voce(opponents=["Ada", "Bea"], opponent_ids=(3, 2), is_trio=True)
        assert avversari([a_tre], _giorno) == []


def test_le_discipline_nell_ordine_dell_enum_e_le_ignote_in_fondo(app):
    with app.test_request_context():
        righe = per_disciplina(
            [
                _voce(discipline=None),
                _voce(discipline=Discipline.TEN_BALL.value),
                _voce(discipline="palla_8"),
            ]
        )
    assert [r.disciplina for r in righe] == [
        Discipline.EIGHT_BALL,
        Discipline.TEN_BALL,
        None,
    ]


def test_le_ultime_dieci_vanno_dalla_piu_vecchia(app):
    voci = [_voce(5, n % 5, giorni_fa=n) for n in range(12)]
    with app.test_request_context():
        partite = sezione_partite(voci, {}, _giorno)
    assert partite.ultime == list(reversed(voci[:10]))
    assert (partite.in_gara, partite.sfide) == (0, 12)


class TestFatti:
    def test_chi_ha_poche_partite_non_legge_percentuali(self, app):
        with app.test_request_context():
            assert fatti([_voce(5, 4) for _ in range(4)], {}, _giorno) == []

    def test_sono_al_piu_tre_dal_piu_marcato(self, app):
        voci = [_voce(5, 4, discipline=Discipline.EIGHT_BALL.value) for _ in range(5)]
        voci += [
            _voce(1, 5, source="tournament", discipline=Discipline.NINE_BALL.value)
            for _ in range(5)
        ]
        with app.test_request_context():
            trovati = fatti(voci, _passi((voci[0], 1200, 1290)), _giorno)
        assert len(trovati) == 3
        scarti = [f.scarto for f in trovati]
        assert scarti == sorted(scarti, reverse=True)

    def test_battere_uno_piu_debole_non_e_una_notizia(self, app):
        voce = _voce()
        with app.test_request_context():
            assert fatti([voce], _passi((voce, 1200, 1100)), _giorno) == []
            (fatto,) = fatti([voce], _passi((voce, 1200, 1300)), _giorno)
        assert fatto.cifra == "1300"
        assert "Bea" in fatto.frase


class TestCurvaElo:
    @staticmethod
    def _passo(giorno: date, prima: float, dopo: float) -> Passo:
        quando = datetime(giorno.year, giorno.month, giorno.day, 12)
        return Passo(("individual", next(_id)), quando, prima, dopo, 1200)

    def test_parte_dal_valore_di_inizio_periodo_e_ha_un_punto_al_giorno(self, app):
        storia = [
            self._passo(date(2025, 6, 1), 1200, 1230),
            self._passo(date(2026, 3, 1), 1230, 1240),
            self._passo(date(2026, 3, 1), 1240, 1250),
            self._passo(date(2026, 9, 1), 1250, 1244.4),
        ]
        with app.test_request_context():
            curva = curva_elo(_domanda(), storia)
        assert curva is not None and curva.linea is not None
        assert (curva.adesso, curva.variazione) == (1244, 14)
        valori = [p.campione.valore for p in curva.linea.punti]
        assert valori == [1230, 1250, 1244.4]

    def test_fermo_nel_periodo_mostra_solo_il_numero(self):
        curva = curva_elo(
            _domanda(Periodo.TRE_MESI), [self._passo(date(2026, 1, 1), 1200, 1230)]
        )
        assert curva is not None
        assert (curva.adesso, curva.variazione, curva.linea) == (1230, None, None)

    def test_una_partita_entrata_tardi_non_riporta_la_linea_indietro(self, app):
        """La gara che attendeva la garanzia entra dopo (ADR-093)."""
        storia = [
            self._passo(date(2026, 3, 1), 1200, 1210),
            self._passo(date(2026, 3, 9), 1210, 1220),
            self._passo(date(2026, 3, 2), 1220, 1230),
            self._passo(date(2026, 4, 1), 1230, 1240),
        ]
        with app.test_request_context():
            curva = curva_elo(_domanda(Periodo.SEMPRE), storia)
        assert curva is not None and curva.linea is not None
        punti = [(p.campione.giorno, p.campione.valore) for p in curva.linea.punti]
        assert punti == [
            (date(2026, 3, 1), 1210),
            (date(2026, 3, 9), 1230),
            (date(2026, 4, 1), 1240),
        ]

    def test_senza_storia_non_c_e_un_elo(self):
        assert curva_elo(_domanda(), []) is None


def _di_gara(gara_id: int, *, giorni_fa=0, **campi) -> MatchEntry:
    return _voce(
        source="tournament",
        gara_id=gara_id,
        competition=f"Gara {gara_id}",
        giorni_fa=giorni_fa,
        **campi,
    )


def _ordine(*giocatori: int) -> Dict[int, int]:
    """Una classifica senza pari merito, dal primo all'ultimo."""
    return {giocatore: posto for posto, giocatore in enumerate(giocatori, 1)}


class TestPiazzamenti:
    def _arrivi(self, voci, classifiche):
        return piazzamenti(voci, classifiche, 1, _giorno)

    def test_una_gara_e_un_arrivo_quante_che_siano_le_partite(self):
        voci = [_di_gara(7), _di_gara(7), _voce()]
        (arrivo,) = self._arrivi(voci, {7: _ordine(2, 1, 3, 4, 5)})
        assert (arrivo.posto, arrivo.giocatori, arrivo.dietro) == (2, 5, 3)
        assert arrivo.quota == 0.75
        assert arrivo.medaglia == 2

    def test_dalla_piu_vecchia(self):
        voci = [_di_gara(9), _di_gara(8, giorni_fa=30)]
        arrivi = self._arrivi(voci, {9: _ordine(1, 2), 8: _ordine(2, 1)})
        assert [a.gara_id for a in arrivi] == [8, 9]

    def test_chi_e_a_pari_merito_non_e_dietro(self):
        """Quattro quinti a pari merito, in fondo: dietro non c'è nessuno."""
        classifica = {**_ordine(2, 3, 4, 5), 1: 5, 6: 5, 7: 5, 8: 5}
        (arrivo,) = self._arrivi([_di_gara(7)], {7: classifica})
        assert (arrivo.pari_merito, arrivo.quota) == (True, 0)

    @pytest.mark.parametrize("classifiche", [{}, {7: {2: 1, 3: 2}}, {7: {1: 1}}])
    def test_senza_un_posto_fra_gli_altri_non_c_e_arrivo(self, classifiche):
        """Gara non conclusa, fuori classifica, o unico classificato."""
        assert self._arrivi([_di_gara(7)], classifiche) == []


class TestSezioneGare:
    def _sezione(self, app, *classifiche, voci=()):
        numerate = dict(enumerate(classifiche, 1))
        di_gara = [_di_gara(n, giorni_fa=100 - n) for n in numerate]
        with app.test_request_context():
            return sezione_gare([*di_gara, *voci], numerate, 1, _giorno)

    def test_la_media_si_dice_da_cinque_gare(self, app):
        primo = _ordine(1, 2, 3)
        assert self._sezione(app, *[primo] * (MIN_GARE - 1)).davanti_a is None
        ultimo = _ordine(2, 3, 1)
        sezione = self._sezione(app, *[primo] * (MIN_GARE - 1), ultimo)
        assert sezione.davanti_a == 80

    def test_podi_e_ultime_gare(self, app):
        sezione = self._sezione(
            app, *[_ordine(1, 2, 3)] * 5, _ordine(2, 3, 4, 1), _ordine(2, 1)
        )
        assert sezione.podi == {1: 5, 2: 1, 3: 0}
        assert [p.gara_id for p in sezione.ultime] == [7, 6, 5, 4, 3, 2]

    def test_a_pari_quota_la_migliore_e_quella_con_piu_giocatori(self, app):
        sezione = self._sezione(app, _ordine(1, 2, 3, 4), _ordine(1, 2))
        assert sezione.migliore is not None
        assert sezione.migliore.giocatori == 4

    def test_gare_e_sfide_si_contano_separate(self, app):
        sezione = self._sezione(app, _ordine(1, 2), voci=[_voce(2, 5), _voce()])
        assert (sezione.in_gara.vinte, sezione.in_gara.perse) == (1, 0)
        assert (sezione.nelle_sfide.vinte, sezione.nelle_sfide.perse) == (1, 1)

    def test_senza_gare_non_c_e_niente_da_disegnare(self, app):
        sezione = self._sezione(app)
        assert sezione.scala is None and sezione.migliore is None
