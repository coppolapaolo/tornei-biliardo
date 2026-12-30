"""«Direzioni»: le regole sulle gare dirette, senza database."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from models.statistiche.direzioni import (
    GIUDIZI_PER_PUNTO,
    Durata,
    GaraDiretta,
    alla_prima_gara,
    andamento_del_voto,
    assenti,
    ritorno,
    serate,
    sezione_direzioni,
)

pytestmark = pytest.mark.unit

INIZIO = date(2026, 1, 7)
IO = 99


def _gare(*chi, **campi):
    """Una gara alla settimana, con questi iscritti."""
    return [
        GaraDiretta(
            gara_id=n,
            nome=f"Gara {n}",
            giorno=INIZIO + timedelta(weeks=n),
            finale=False,
            iscritti=frozenset(iscritti),
            **campi,
        )
        for n, iscritti in enumerate(chi)
    ]


def _finale(gara_id: int, *iscritti: int, **campi) -> GaraDiretta:
    return GaraDiretta(
        gara_id=gara_id,
        nome="Finale",
        giorno=INIZIO + timedelta(weeks=gara_id),
        finale=True,
        iscritti=frozenset(iscritti),
        **campi,
    )


class TestChiViene:
    def test_nuovo_e_chi_non_era_mai_venuto_a_una_gara_tua(self):
        nuovi = alla_prima_gara(_gare({1, 2, IO}, {2, 3}, {1, 3, 4}), IO)
        assert nuovi == {0: {1, 2}, 1: {3}, 2: {4}}

    def test_in_un_periodo_breve_contano_anche_le_gare_di_prima(self, app):
        tutte = _gare({1, 2}, {2, 3})
        with app.test_request_context():
            sezione = sezione_direzioni(tutte, IO, tutte[1].giorno)
        assert (sezione.gare, sezione.iscrizioni) == (1, 2)
        assert sezione.colonne is not None
        (colonna,) = sezione.colonne.colonne
        assert (colonna.pila.gia_viste, colonna.pila.nuove) == (1, 1)


class TestChiTorna:
    def test_si_guarda_la_gara_dopo_e_l_ultima_non_conta(self):
        gare = _gare({1, 2, 3, 4}, {1, 2}, {2, 5})
        esito = ritorno(gare, gare, IO)
        assert (esito.tornati, esito.iscritti) == (3, 6)
        assert esito.percentuale == 50

    def test_chi_dirige_e_gioca_non_si_conta(self):
        gare = _gare({1, IO}, {2, IO})
        assert ritorno(gare, gare, IO).iscritti == 1

    def test_con_meno_di_cinque_iscritti_niente_percentuale(self):
        gare = _gare({1, 2, 3, 4}, {1})
        assert ritorno(gare, gare, IO).percentuale is None

    def test_la_finale_a_inviti_non_e_la_gara_dopo(self):
        prima, dopo = _gare({1, 2}, {1, 2})
        dopo = GaraDiretta(2, "", INIZIO + timedelta(weeks=2), False, dopo.iscritti)
        gare = [prima, _finale(1, 1), dopo]
        assert ritorno(gare, gare, IO).tornati == 2

    def test_la_gara_dopo_puo_stare_fuori_dalle_scelte(self):
        gare = _gare({1}, {1}, {1})
        assert ritorno(gare, gare[1:], IO).iscritti == 1


class TestChiManca:
    def test_almeno_tre_gare_e_assente_alle_ultime_due(self):
        gare = _gare({1, 2, 3}, {1, 2, 3}, {1, 2}, {1, 4}, {4}, {4, 5})
        # 1 è venuto quattro volte, 2 tre, 3 solo due.
        assert assenti(gare, IO) == [1, 2]

    def test_chi_c_era_alla_penultima_non_manca(self):
        assert assenti(_gare({1}, {1}, {1}, {2}), IO) == []

    def test_mancare_alla_finale_non_conta(self):
        gare = [*_gare({1}, {1}, {1}, {2}), _finale(4, 2)]
        assert assenti(gare, IO) == []


class TestSerate:
    @staticmethod
    def _serata(inizio: int, fine: int, partite=(30, 40, 50)):
        return _gare({1}, orario=(inizio, fine), partite=partite)[0]

    def test_durata_e_partita_tipica(self):
        esito = serate([self._serata(1230, 1475)])
        assert esito is not None
        (serata,) = esito.ultime
        assert serata.durata.testo == "4 h 05"
        assert serata.partita == 40
        assert esito.di_solito is None

    def test_di_solito_e_la_mediana_da_tre_serate(self):
        esito = serate([self._serata(1200, 1200 + m) for m in (120, 180, 600)])
        assert esito is not None
        assert esito.di_solito == Durata(180)

    @pytest.mark.parametrize("minuti", [0, 59, 12 * 60 + 1])
    def test_una_durata_non_credibile_non_entra(self, minuti):
        assert serate([self._serata(1200, 1200 + minuti)]) is None

    def test_le_partite_scritte_a_cose_fatte_non_fanno_media(self):
        esito = serate([self._serata(1200, 1400, partite=(0, 1, 2, 44))])
        assert esito is not None
        assert esito.ultime[0].partita == 44

    def test_chi_comincia_dopo_mezzanotte_e_ancora_la_sera_prima(self):
        esito = serate([self._serata(15, 135)])
        assert esito is not None
        assert esito.ultime[0].inizio == 24 * 60 + 15

    def test_una_gara_giocata_in_un_altro_giorno_tiene_la_sua_ora(self):
        esito = serate([self._serata(3 * 1440 + 1230, 3 * 1440 + 1400)])
        assert esito is not None
        assert esito.ultime[0].inizio == 1230


class TestQuandoSiIscrivono:
    def test_la_meta_e_le_iscrizioni_dell_ultimo_minuto(self, app):
        gare = _gare({1}, anticipi=(9, 5, 2, 0, -1), ritirati=1, in_attesa=2)
        with app.test_request_context():
            quando = sezione_direzioni(gare, IO, None).quando
        assert quando.meta_entro == 2
        assert (quando.ritirati, quando.in_attesa) == (1, 2)
        assert quando.disegno is not None
        # Iscritto a gara cominciata: è il giorno stesso.
        assert quando.disegno.posti[-1].quanti == 2

    def test_gli_invitati_alla_finale_non_si_iscrivono(self, app):
        with app.test_request_context():
            quando = sezione_direzioni([_finale(0, 1, anticipi=(3,) * 9)], IO, None)
        assert quando.quando.disegno is None


class TestVoto:
    def test_un_punto_ogni_tre_giudizi_nuovi(self, app):
        voti = [(5, 5), (2,), (1,), (4, 4, 4), (3, 3, 3)]
        gare = [
            GaraDiretta(n, "", INIZIO + timedelta(weeks=n), False, frozenset(), voti=v)
            for n, v in enumerate(voti)
        ]
        with app.test_request_context():
            curva = andamento_del_voto(gare, None)
        assert curva is not None
        assert GIUDIZI_PER_PUNTO == 3
        assert [round(p.campione.valore, 2) for p in curva.punti] == [4, 3.57, 3.4]
