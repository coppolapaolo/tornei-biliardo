"""«Trova un avversario»: chi compare, in che ordine, e con quale proposta."""

import json
import uuid
from datetime import datetime, time, timedelta

import pytest
from flask import g

from models.base import db, utc_now
from models.individual_match.models import IndividualMatch
from models.location.models import BilliardHall, UserLocationAvailability
from models.location.vicino import luoghi_delle_sale
from models.location.zona import Zona
from models.sfide.trovare import Mostra, _candidato, _presenza, trova
from models.statistiche.domanda import Domanda
from models.status_enum import MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

LUNEDI, MARTEDI, GIOVEDI = 1, 2, 4
#: Un grado di latitudine è circa 111 km.
UDINE = Zona(nome="Udine", raggio_km=30, latitude=46.0, longitude=13.0)


def _giocatore(**altro):
    nome = f"trova{uuid.uuid4().hex[:8]}"
    altro = {"username": nome, "role": UserRole.PLAYER.value, **altro}
    giocatore = User(email=f"{nome}@test.local", **altro)
    giocatore.set_password("test123")
    db.session.add(giocatore)
    db.session.commit()
    return giocatore


def _sala(km=0.0, senza_posizione=False):
    sala = BilliardHall(
        name=f"Sala {uuid.uuid4().hex[:6]}",
        city="Udine",
        latitude=None if senza_posizione else 46.0 + km / 111,
        longitude=None if senza_posizione else 13.0,
    )
    db.session.add(sala)
    db.session.commit()
    return sala


def _gioca(giocatore, sala, giorni=(), dalle=None, alle=None):
    voce = UserLocationAvailability(
        user_id=giocatore.id,
        billiard_hall_id=sala.id,
        available_days=json.dumps(list(giorni)) if giorni else None,
        preferred_time_start=dalle,
        preferred_time_end=alle,
    )
    db.session.add(voce)
    db.session.commit()
    return voce


def _giocata(io, altro, vince, giorni_fa):
    db.session.add(
        IndividualMatch(
            player1_id=io.id,
            player2_id=altro.id,
            scheduled_at=utc_now() - timedelta(days=giorni_fa),
            started_at=utc_now() - timedelta(days=giorni_fa),
            status=MatchStatus.CONFIRMED_BY_BOTH,
            player1_score=5 if vince is io else 2,
            player2_score=5 if vince is altro else 2,
            winner_id=vince.id,
        )
    )
    db.session.commit()


def _trovati(io, zona=UDINE, **come):
    return [c.giocatore for c in trova(Domanda.di(io.id), zona, **come).candidati]


class TestChiCompare:
    def test_dal_piu_vicino_e_solo_nella_zona(self, app, db_session):
        io, lontano, vicino, fuori = [_giocatore() for _ in range(4)]
        _gioca(lontano, _sala(km=20))
        _gioca(vicino, _sala(km=5))
        _gioca(fuori, _sala(km=60))

        assert _trovati(io) == [vicino, lontano]

    def test_una_sala_senza_posizione_resta_in_fondo(self, app, db_session):
        """Non si sa quanto è lontana: nasconderla sarebbe dire che lo è."""
        io, altrove, vicino = [_giocatore() for _ in range(3)]
        _gioca(altrove, _sala(senza_posizione=True))
        _gioca(vicino, _sala(km=5))

        assert _trovati(io) == [vicino, altrove]

    def test_chi_gioca_in_due_sale_compare_una_volta(self, app, db_session):
        io, altro = _giocatore(), _giocatore()
        vicina, lontana = _sala(km=3), _sala(km=25)
        _gioca(altro, lontana, [LUNEDI])
        _gioca(altro, vicina, [MARTEDI])

        (candidato,) = trova(Domanda.di(io.id), UDINE).candidati

        assert [p.sala for p in candidato.presenze] == [vicina.name, lontana.name]
        assert candidato.giorni == {LUNEDI, MARTEDI}

    def test_senza_zona_compaiono_tutti(self, app, db_session):
        io, altro = _giocatore(), _giocatore()
        _gioca(altro, _sala(km=500))

        assert _trovati(io, zona=None) == [altro]

    def test_non_compaio_io_ne_chi_non_e_registrato(self, app, db_session):
        io, non_registrato = _giocatore(), _giocatore(is_placeholder=True)
        sala = _sala()
        _gioca(io, sala)
        _gioca(non_registrato, sala)

        assert _trovati(io, zona=None) == []


class TestCosaSiGuarda:
    def test_prima_chi_c_e_negli_stessi_giorni(self, app, db_session):
        io, uno, due, mai = [_giocatore() for _ in range(4)]
        _gioca(io, _sala(), [MARTEDI, GIOVEDI])
        _gioca(uno, _sala(km=1), [MARTEDI])
        _gioca(due, _sala(km=20), [MARTEDI, GIOVEDI])
        _gioca(mai, _sala(km=0), [LUNEDI])

        ricerca = trova(Domanda.di(io.id), UDINE)

        assert ricerca.mostra == Mostra.INSIEME
        assert [c.giocatore for c in ricerca.candidati] == [due, uno]
        assert ricerca.candidati[0].comuni_scritti == "martedì e giovedì"

    def test_se_non_c_e_nessuno_si_mostrano_i_piu_vicini(self, app, db_session):
        io, altro = _giocatore(), _giocatore()
        _gioca(altro, _sala(), [LUNEDI])

        assert trova(Domanda.di(io.id), UDINE).mostra == Mostra.VICINI
        assert _trovati(io) == [altro]
        assert _trovati(io, mostra=Mostra.INSIEME) == []

    def test_mai_sfidati_toglie_chi_ho_gia_incontrato(self, app, db_session):
        io, noto, nuovo = [_giocatore() for _ in range(3)]
        sala = _sala()
        _gioca(noto, sala)
        _gioca(nuovo, sala)
        _giocata(io, noto, vince=io, giorni_fa=3)

        assert _trovati(io, mostra=Mostra.NUOVI) == [nuovo]

    def test_le_ultime_dalla_piu_vecchia(self, app, db_session):
        io, altro = _giocatore(), _giocatore()
        _gioca(altro, _sala())
        _giocata(io, altro, vince=altro, giorni_fa=9)
        _giocata(io, altro, vince=io, giorni_fa=2)

        (candidato,) = trova(Domanda.di(io.id), UDINE).candidati

        assert candidato.ultime == ["lost", "won"]


class TestCercare:
    def test_per_nome_trova_anche_chi_non_ha_detto_dove_gioca(self, app, db_session):
        io, altro = _giocatore(), _giocatore(username="Zaccaria Bilia")
        _gioca(_giocatore(), _sala())

        assert _trovati(io, testo="  bilia ") == [altro]

    def test_per_sala_anche_fuori_zona(self, app, db_session):
        io, altro = _giocatore(), _giocatore()
        sala = _sala(km=300)
        _gioca(altro, sala)

        assert _trovati(io, testo=sala.name.upper()) == [altro]

    def test_i_caratteri_jolly_sono_caratteri(self, app, db_session):
        io = _giocatore()
        _giocatore()

        assert _trovati(io, testo="%") == []


class TestDaDoveParteLaProposta:
    """La sala e l'ora con cui si apre «Fissa una sfida»."""

    LUNEDI_POMERIGGIO = datetime(2027, 1, 4, 18, 0)

    def _quando(self, *voci, miei=frozenset(), adesso=LUNEDI_POMERIGGIO):
        altro = _giocatore()
        presenze = []
        for giorni, dalle in voci:
            sala = _sala()
            voce = _gioca(altro, sala, giorni, dalle, time(23) if dalle else None)
            presenze.append(
                _presenza(voce, luoghi_delle_sale(solo_vicine=False)[sala.id], None)
            )
        candidato = _candidato(altro, presenze, frozenset(miei), [], adesso)
        return candidato, presenze

    def test_il_primo_giorno_in_comune_all_ora_sua(self, app, db_session):
        candidato, (_, seconda) = self._quando(
            ([MARTEDI], time(21)), ([GIOVEDI], time(19)), miei={GIOVEDI}
        )
        assert candidato.quando == datetime(2027, 1, 7, 19, 0)
        assert candidato.sala == seconda.sala

    def test_senza_giorni_in_comune_il_primo_dei_suoi(self, app, db_session):
        candidato, _ = self._quando(([MARTEDI], None), miei={GIOVEDI})
        assert candidato.quando == datetime(2027, 1, 5, 20, 30)

    def test_se_oggi_e_tardi_vale_fra_una_settimana(self, app, db_session):
        candidato, _ = self._quando(([LUNEDI], time(19)))
        assert candidato.quando == datetime(2027, 1, 11, 19, 0)

    def test_chi_non_ha_detto_niente_non_ha_una_data(self, app, db_session):
        candidato, _ = self._quando()
        assert candidato.sala is None and candidato.quando is None


class TestLaPagina:
    @staticmethod
    def _apri(app, utente, **query):
        g.pop("_login_user", None)
        client = app.test_client()
        with client.session_transaction() as sessione:
            sessione["_user_id"] = utente.get_id()
            sessione["_fresh"] = True
        risposta = client.get("/match/availability/discover", query_string=query)
        assert risposta.status_code == 200
        return risposta.get_data(as_text=True)

    def test_la_zona_e_quella_del_profilo(self, app, db_session):
        """Una città fuori elenco ha per centro le sue sale (ADR-088)."""
        io, altro = _giocatore(home_city="Udine"), _giocatore()
        sala = _sala()
        _gioca(altro, sala)

        pagina = self._apri(app, io)

        assert "Entro 30 km da Udine" in pagina
        assert altro.username in pagina and sala.name in pagina

    def test_i_giorni_in_comune_sono_scritti(self, app, db_session):
        io, altro = _giocatore(), _giocatore()
        sala = _sala()
        _gioca(io, sala, [MARTEDI, GIOVEDI])
        _gioca(altro, sala, [MARTEDI])

        pagina = self._apri(app, io)

        assert "Tu ci sei martedì e giovedì" in pagina
        assert "Ci siete tutti e due: martedì" in pagina

    def test_un_filtro_inventato_non_rompe_la_pagina(self, app, db_session):
        self._apri(app, _giocatore(), mostra="tutti", q="")
