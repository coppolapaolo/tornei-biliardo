"""La geometria dei grafici (ADR-111): numeri dentro, coordinate fuori."""

from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from models.grafici.anticipo import GIORNI, anticipo
from models.grafici.anno import MAX_TACCHE, SETTIMANE, quadrante
from models.grafici.colonne import ALTEZZA_PIENA, RAGGIO_MASSIMO, Pila, colonne
from models.grafici.filo import filo
from models.grafici.linea import Campione, linea
from models.grafici.scala import MEDIA_DI, Segno, scala
from models.grafici.tempo import PASSO_ETICHETTE
from models.grafici.polare import GIRO, punto
from models.grafici.pendenza import pendenza
from models.grafici.radar import Voce, radar
from models.grafici.rosa import rosa
from models.grafici.sciame import COLONNE, Fatto, sciame
from models.grafici.serate import quadrante_serate
from models.grafici.ventaglio import RAGGIO, ventaglio

pytestmark = pytest.mark.unit

INIZIO = date(2026, 1, 1)


def _campioni(*valori: float, ogni: int = 10):
    return [
        Campione(INIZIO + timedelta(days=ogni * n), valore)
        for n, valore in enumerate(valori)
    ]


def test_l_angolo_zero_sta_in_alto_e_si_gira_in_senso_orario():
    assert punto(100, 50, 0) == pytest.approx((100, 50))
    assert punto(100, 50, GIRO / 4) == pytest.approx((150, 100))


class TestLinea:
    def test_con_due_punti_non_si_disegna(self):
        assert linea(_campioni(1, 2)) is None

    def test_tutto_in_un_giorno_non_e_una_linea_nel_tempo(self):
        assert linea(_campioni(1, 2, 3, ogni=0)) is None

    def test_va_da_un_bordo_all_altro_e_il_valore_alto_sta_in_alto(self):
        disegno = linea(_campioni(1200, 1250, 1210))
        assert disegno is not None
        assert [p.x for p in disegno.punti] == [0, 50, 100]
        assert disegno.massimo.campione.valore == 1250
        assert disegno.massimo.y == min(p.y for p in disegno.punti)

    def test_a_pari_valore_il_massimo_e_il_piu_recente(self):
        disegno = linea(_campioni(10, 5, 10))
        assert disegno is not None
        assert disegno.massimo is disegno.ultimo

    def test_valori_tutti_uguali_stanno_a_meta(self):
        disegno = linea(_campioni(7, 7, 7))
        assert disegno is not None
        assert {p.y for p in disegno.punti} == {50.0}

    def test_le_strisce_da_toccare_coprono_tutto_senza_sovrapporsi(self):
        disegno = linea(_campioni(3, 1, 2, 5, 4))
        assert disegno is not None
        fine = 0.0
        for p in disegno.punti:
            assert p.inizio == pytest.approx(fine)
            fine = p.inizio + p.larghezza
        assert fine == pytest.approx(100)

    def test_i_mesi_non_si_toccano_nemmeno_su_tre_anni(self):
        disegno = linea(_campioni(1, 2, 3, ogni=550))
        assert disegno is not None
        xs = [mese.x for mese in disegno.mesi]
        assert len(xs) > 2
        assert all(b - a >= PASSO_ETICHETTE for a, b in zip(xs, xs[1:]))
        assert all(mese.primo.day == 1 for mese in disegno.mesi)


def _segni(*quote: float, ogni: int = 30, medaglia=None):
    return [
        Segno(INIZIO + timedelta(days=ogni * n), quota, "", medaglia)
        for n, quota in enumerate(quote)
    ]


class TestScala:
    def test_senza_segni_non_c_e(self):
        assert scala([]) is None

    def test_il_primo_sta_in_cima_e_l_ultimo_in_fondo(self):
        disegno = scala(_segni(1, 0.5, 0))
        assert disegno is not None
        assert [p.y for p in disegno.punti] == [
            disegno.cima,
            disegno.meta,
            disegno.fondo,
        ]

    def test_un_segno_solo_sta_al_centro_e_si_tocca_ovunque(self):
        disegno = scala(_segni(1))
        assert disegno is not None
        (punto_solo,) = disegno.punti
        assert (punto_solo.x, punto_solo.inizio, punto_solo.larghezza) == (50, 0, 100)
        assert disegno.mesi == []

    def test_la_media_parte_quando_i_segni_bastano(self):
        pochi, abbastanza = _segni(*[1] * MEDIA_DI), _segni(0, *[1] * MEDIA_DI)
        senza, con = scala(pochi), scala(abbastanza)
        assert senza is not None and con is not None
        assert senza.media == ""
        assert len(con.media.split()) == 2

    def test_la_media_e_degli_ultimi_non_di_tutti(self):
        disegno = scala(_segni(0, 0, *[1] * MEDIA_DI))
        assert disegno is not None
        assert disegno.media.split()[-1] == f"100.00,{disegno.cima:.2f}"

    def test_in_fila_i_segni_dello_stesso_giorno_restano_distinti(self):
        oggi = [Segno(INIZIO, quota, "") for quota in (0.2, 0.5, 0.9)]
        disegno = scala(oggi, in_fila=True)
        assert disegno is not None
        assert [p.x for p in disegno.punti] == [0, 50, 100]
        assert disegno.estremi == (INIZIO, INIZIO)
        assert disegno.mesi == []

    def test_due_medaglie_vicine_scrivono_un_numero_solo(self):
        disegno = scala(_segni(*[1] * 60, ogni=7, medaglia=1))
        assert disegno is not None
        con_numero = [p.x for p in disegno.punti if p.con_numero]
        assert 1 < len(con_numero) < 60
        assert all(b - a > 6 for a, b in zip(con_numero, con_numero[1:]))

    def test_chi_non_ha_medaglia_non_ha_numero(self):
        disegno = scala(_segni(0.2, 0.9))
        assert disegno is not None
        assert not any(p.con_numero for p in disegno.punti)


class TestQuadrante:
    def test_una_tacca_per_giorno_e_un_tratto_per_le_settimane_vuote(self):
        lunedi, martedi = date(2026, 3, 2), date(2026, 3, 3)
        disegno = quadrante(fuori={lunedi, martedi}, dentro={martedi})

        (settimana,) = disegno.settimane
        assert (len(settimana.fuori), len(settimana.dentro)) == (2, 1)
        assert len(disegno.vuote) == SETTIMANE - 1
        # Martedì ha giocato e si è allenato: è un giorno solo.
        assert disegno.giorni == 2

    def test_piu_di_quattro_giorni_si_contano_ma_non_escono_dal_disegno(self):
        giorni = {INIZIO + timedelta(days=n) for n in range(7)}
        (settimana,) = quadrante(fuori=giorni, dentro=set()).settimane
        assert settimana.giorni_fuori == 7
        assert len(settimana.fuori) == MAX_TACCHE

    def test_il_31_dicembre_sta_nell_ultima_settimana(self):
        (settimana,) = quadrante({date(2026, 12, 31)}, set()).settimane
        assert settimana.primo == date(2026, 12, 24)

    def test_senza_giorni_resta_il_cerchio(self):
        disegno = quadrante(set(), set())
        assert (disegno.giorni, len(disegno.vuote)) == (0, SETTIMANE)


class TestSciame:
    def test_sopra_la_linea_chi_vince_sotto_chi_perde(self):
        disegno = sciame([Fatto(0, True), Fatto(0, False)], estremo=100, soglia=50)
        sopra, sotto = disegno.bilie
        assert sopra.y < disegno.linea < sotto.y
        assert sopra.x == sotto.x

    def test_oltre_l_estremo_si_resta_nel_disegno(self):
        disegno = sciame([Fatto(-900, True), Fatto(900, True)], 100, 50)
        assert all(0 < b.x < disegno.larghezza for b in disegno.bilie)
        assert disegno.bilie[0].x < disegno.bilie[1].x

    def test_due_bilie_non_stanno_mai_nello_stesso_posto(self):
        disegno = sciame([Fatto(n % 7, n % 2 == 0) for n in range(60)], 100, 50)
        assert len({(b.x, b.y) for b in disegno.bilie}) == 60

    def test_con_tante_partite_le_bilie_rimpiccioliscono(self):
        poche = sciame([Fatto(0, True)] * 3, 100, 50)
        tante = sciame([Fatto(n % 40, True) for n in range(400)], 100, 50)
        assert tante.raggio < poche.raggio
        assert poche.raggio == pytest.approx(poche.larghezza / COLONNE[0] / 2 - 0.6)

    def test_bilie_dentro_l_altezza(self):
        disegno = sciame([Fatto(0, n % 3 == 0) for n in range(90)], 100, 50)
        assert all(0 < b.y < disegno.altezza for b in disegno.bilie)


class TestRosa:
    def test_l_area_del_petalo_e_la_quota(self):
        disegno = rosa([("a", 25), ("b", 100)])
        assert disegno is not None
        grande, piccolo = disegno.petali
        assert (grande.nome, grande.percento, piccolo.percento) == ("b", 80, 20)
        # Un quarto del valore, metà del raggio: l'etichetta segue la punta.
        raggio_grande = math.hypot(grande.x, grande.y) - 18
        raggio_piccolo = math.hypot(piccolo.x, piccolo.y) - 18
        assert raggio_piccolo == pytest.approx(raggio_grande / 2, abs=0.2)

    def test_gli_zeri_non_hanno_petalo(self):
        disegno = rosa([("a", 3), ("b", 0)])
        assert disegno is not None
        assert [p.nome for p in disegno.petali] == ["a"]
        assert rosa([("a", 0)]) is None


class TestFilo:
    def test_sale_vincendo_e_scende_perdendo(self):
        disegno = filo([1, 1, -1])
        assert disegno.saldo == 1
        assert disegno.fine[1] < disegno.altezza / 2
        assert filo([-1]).fine[1] > disegno.altezza / 2

    def test_una_vittoria_sola_non_arriva_in_cima(self):
        assert filo([1]).fine[1] > filo([1, 1, 1]).fine[1]


def _voci(*coppie):
    return [Voce(str(i), adesso, prima) for i, (adesso, prima) in enumerate(coppie)]


class TestRadar:
    def test_sotto_tre_voci_non_c_e_una_figura(self):
        assert radar(_voci((50, None), (60, None))) is None

    def test_la_prima_voce_sta_in_cima(self):
        disegno = radar(_voci(*[(100, None)] * 4))
        assert disegno is not None
        prima = disegno.vertici[0]
        assert prima.x == pytest.approx(disegno.centro[0])
        assert prima.y < disegno.centro[1]

    def test_una_voce_senza_prima_lascia_un_buco_e_non_vale_zero(self):
        """Su quattro lati ne restano due: quelli che non toccano la voce."""
        disegno = radar(_voci((50, 40), (60, None), (70, 60), (80, 70)))
        assert disegno is not None
        assert disegno.prima.count("M") == 2

    def test_senza_nessun_prima_non_c_e_il_secondo_contorno(self):
        disegno = radar(_voci(*[(50, None)] * 3))
        assert disegno is not None and disegno.prima == ""

    def test_oltre_cento_non_esce_dall_anello(self):
        disegno = radar(_voci((140, None), (50, None), (50, None)))
        assert disegno is not None
        assert (disegno.vertici[0].x, disegno.vertici[0].y) == disegno.raggi[0]


class TestPendenza:
    def test_chi_sale_finisce_piu_in_alto(self):
        p = pendenza(20, 80)
        assert p.a < p.da

    def test_resta_nel_riquadro(self):
        p = pendenza(0, 100)
        assert 0 < p.a < p.da < p.altezza


class TestVentaglio:
    def test_l_area_e_la_quota_non_il_raggio(self):
        disegno = ventaglio(("sinistra", 25), ("destra", 100))
        assert f"A{RAGGIO / 2:.1f} " in disegno.sinistra.pieno
        assert disegno.destra.pieno == disegno.destra.contorno

    def test_si_accende_solo_il_lato_piu_basso(self):
        disegno = ventaglio(("sinistra", 47), ("destra", 68))
        assert (disegno.sinistra.debole, disegno.destra.debole) == (True, False)
        pari = ventaglio(("A", 50), ("B", 50))
        assert not any(lato.debole for lato in pari.lati)

    def test_la_cifra_esce_dallo_spicchio_che_non_la_contiene(self):
        disegno = ventaglio(("sinistra", 0), ("destra", 90))
        assert not disegno.sinistra.cifra_dentro
        assert disegno.destra.cifra_dentro
        assert disegno.sinistra.x < 0 < disegno.destra.x


class TestColonne:
    @staticmethod
    def _pile(*persone: int):
        return [
            Pila(INIZIO + timedelta(days=20 * n), tutte - 1, 1, "")
            for n, tutte in enumerate(persone)
        ]

    def test_senza_gare_non_c_e_un_disegno(self):
        assert colonne([]) is None

    def test_una_bilia_per_persona_dal_basso(self):
        disegno = colonne(self._pile(3, 8))
        assert disegno is not None
        prima, seconda = disegno.colonne
        assert (len(prima.bilie), len(seconda.bilie)) == (3, 8)
        assert prima.bilie[0][1] == seconda.bilie[0][1]
        assert prima.bilie[0][1] > prima.bilie[-1][1]
        assert disegno.raggio == RAGGIO_MASSIMO

    @pytest.mark.parametrize("persone, gare", [(16, 12), (64, 12), (128, 12), (64, 1)])
    def test_con_molte_persone_si_affiancano_e_non_si_toccano(self, persone, gare):
        disegno = colonne(self._pile(*[persone] * gare))
        assert disegno is not None
        bilie = [b for colonna in disegno.colonne for b in colonna.bilie]
        assert len(bilie) == persone * gare
        assert all(0 <= y - disegno.raggio for _x, y in bilie)
        assert max(y for _x, y in bilie) <= ALTEZZA_PIENA
        prima, *altre = disegno.colonne[0].bilie
        assert all(math.dist(prima, b) > 2 * disegno.raggio for b in altre)
        if gare > 1:
            seconda = disegno.colonne[1].bilie
            destra = max(x for x, _y in disegno.colonne[0].bilie)
            assert destra + 2 * disegno.raggio < min(x for x, _y in seconda)

    def test_il_mese_si_scrive_solo_quando_cambia(self):
        disegno = colonne(self._pile(2, 2, 2))
        assert disegno is not None
        assert [c.mese is not None for c in disegno.colonne] == [True, False, True]


class TestSerate:
    def test_senza_orari_non_c_e_un_quadrante(self):
        assert quadrante_serate([]) is None

    def test_copre_dalla_prima_ora_all_ultima_oltre_la_mezzanotte(self):
        disegno = quadrante_serate([(20 * 60 + 30, 24 * 60 + 40), (21 * 60, 23 * 60)])
        assert disegno is not None
        assert [ora for _segno, _x, _y, ora in disegno.ore] == [20, 21, 22, 23, 0, 1, 2]

    def test_la_piu_recente_sta_all_esterno_e_le_corsie_non_si_toccano(self):
        disegno = quadrante_serate([(1200, 1400)] * 8)
        assert disegno is not None
        raggi = [arco.raggio for arco in disegno.archi]
        assert raggi == sorted(raggi)
        assert raggi[1] - raggi[0] == pytest.approx(disegno.corsia)

    def test_una_giornata_intera_non_scrive_tutte_le_ore(self):
        disegno = quadrante_serate([(9 * 60, 20 * 60), (21 * 60, 26 * 60)])
        assert disegno is not None
        assert len(disegno.ore) <= 9


class TestAnticipo:
    def test_senza_iscrizioni_non_si_disegna(self):
        assert anticipo({}) is None

    def test_il_giorno_stesso_sta_a_destra_e_l_area_dice_il_numero(self):
        disegno = anticipo({0: 4, 3: 1})
        assert disegno is not None
        per_giorno = {p.giorni: p for p in disegno.posti}
        assert per_giorno[0].x > per_giorno[3].x > per_giorno[GIORNI].x
        assert per_giorno[0].raggio == pytest.approx(2 * per_giorno[3].raggio)
        assert per_giorno[1].raggio == 0

    def test_chi_si_iscrive_molto_prima_sta_nell_ultimo_posto(self):
        disegno = anticipo({GIORNI: 1, 40: 2})
        assert disegno is not None
        assert disegno.posti[0].quanti == 3
