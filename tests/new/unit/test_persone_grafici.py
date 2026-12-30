"""Il cielo, l'imbuto e le file di punti della pagina «Persone» (ADR-125)."""

import math
from datetime import date, timedelta
from itertools import combinations

from models.grafici.cielo import LARGHEZZA, Stella, cielo
from models.grafici.file_di_punti import file_di_punti
from models.grafici.imbuto import imbuto

OGGI = date(2026, 12, 30)


def _stella(giorni_fa, quota=0.5, user_id=1):
    return Stella(user_id, "a", "attivi", giorni_fa, quota)


class TestCielo:
    def test_chi_si_e_visto_da_poco_sta_a_destra_e_chi_c_e_spesso_in_alto(self):
        ieri, mesi_fa, assiduo = cielo([_stella(1), _stella(90), _stella(1, 1.0)]).punti
        assert ieri.x > mesi_fa.x
        assert assiduo.y < ieri.y

    def test_quaranta_persone_uguali_si_vedono_tutte(self):
        punti = cielo([_stella(0, 0.0, n) for n in range(40)]).punti
        vicini = min(
            math.hypot(a.x - b.x, a.y - b.y) for a, b in combinations(punti, 2)
        )
        assert vicini >= 9
        assert all(0 < p.x < LARGHEZZA for p in punti)

    def test_oltre_i_quattro_mesi_si_sta_sul_bordo(self):
        uno, due = cielo([_stella(120, 0.1), _stella(900, 0.9)]).punti
        assert uno.x == due.x


class TestImbuto:
    def test_il_salto_piu_grande(self):
        forma = imbuto([20, 18, 9, 8, 8])
        assert (forma.salto, forma.persi_al_salto) == (2, 9)

    def test_nessuno_si_perde(self):
        assert imbuto([3, 3, 3]).salto is None

    def test_senza_iscritti_non_si_disegna(self):
        forma = imbuto([0, 0, 0])
        assert (forma.tracciato, forma.persi_al_salto) == ("", 0)


class TestFileDiPunti:
    def test_i_giorni_della_stessa_settimana_sono_un_punto_piu_grande(self):
        giorni = [OGGI, OGGI - timedelta(days=6), OGGI - timedelta(days=7)]
        [fila] = file_di_punti([("gara", giorni)], OGGI).file
        prima, ultima = fila.punti
        assert (prima.giorni, ultima.giorni) == (1, 2)
        assert ultima.raggio > prima.raggio
        assert ultima.dal == OGGI - timedelta(days=6)

    def test_piu_di_un_anno_fa_resta_fuori(self):
        vecchi = [OGGI - timedelta(days=364), OGGI + timedelta(days=1)]
        [fila] = file_di_punti([("gara", vecchi)], OGGI).file
        assert fila.punti == []
