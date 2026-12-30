"""«Andamento» e «Funzioni»: i numeri, i nomi dietro e il CSV (ADR-125)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from models import db
from models.challenge.models import Challenge, ChallengeAttempt
from models.individual_match.match_models import IndividualMatch
from models.kpi.andamento import Misura, pagina_andamento
from models.kpi.attivita import Funzione
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.funzioni import pagina_funzioni
from models.kpi.periodo import Periodo
from models.status_enum import MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

OGGI = date(2026, 12, 2)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _alle_dodici(giorno: date) -> datetime:
    return datetime.combine(giorno, time(12))


def _utente(ruolo=UserRole.PLAYER, iscritto=date(2020, 1, 10), **campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    valori = {"username": f"a{sigla}", **campi}
    user = User(
        email=f"{sigla}@test.com",
        role=ruolo.value,
        created_at=_alle_dodici(iscritto),
        onboarding_completed=True,
        **valori,
    )
    user.set_password("pw123456")
    return _salva(user)


def _sfida(uno, due, giorni_fa=0, oggi=OGGI) -> IndividualMatch:
    quando = _alle_dodici(oggi - timedelta(days=giorni_fa))
    return _salva(
        IndividualMatch(
            player1_id=uno.id,
            player2_id=due.id,
            scheduled_at=quando,
            ended_at=quando,
            status=MatchStatus.CONFIRMED_BY_BOTH,
        )
    )


def _prova(user, giorni_fa=0) -> None:
    esercizio = _salva(
        Challenge(description="x", image_path="/x.png", created_at=datetime(2020, 1, 1))
    )
    _salva(
        ChallengeAttempt(
            user_id=user.id,
            challenge_id=esercizio.id,
            attempted_at=_alle_dodici(OGGI - timedelta(days=giorni_fa)),
        )
    )


def _pagina(misura, periodo=Periodo.MESE):
    return pagina_andamento(misura, periodo, OGGI)


class TestAndamento:
    def test_una_partita_conta_una_volta_e_ha_due_nomi(self, db_session):
        a, b = _utente(), _utente()
        _sfida(a, b)
        _sfida(a, b, 3)
        pagina = _pagina(Misura.PARTITE)
        assert pagina.totale == 2
        assert {(r.user.id, r.volte) for r in pagina.persone} == {(a.id, 2), (b.id, 2)}

    def test_chi_e_attivo_due_giorni_e_una_persona(self, db_session):
        a = _utente()
        _prova(a)
        _prova(a, 5)
        pagina = _pagina(Misura.ATTIVI)
        assert (pagina.totale, pagina.persone[0].volte) == (1, 2)
        assert sum(p.valore for p in pagina.linee.passi) == 2

    def test_trenta_prove_in_un_giorno_sono_una_giornata(self, db_session):
        a = _utente()
        for _n in range(3):
            _prova(a)
        assert _pagina(Misura.ALLENAMENTI).totale == 1

    def test_il_confine_fra_i_due_periodi(self, db_session):
        a, b = _utente(), _utente()
        _sfida(a, b, 29)
        _sfida(a, b, 30)
        _sfida(a, b, 59)
        _sfida(a, b, 60)
        pagina = _pagina(Misura.PARTITE)
        assert (pagina.totale, pagina.prima) == (1, 2)
        assert pagina.linee.passi[0].valore == 1
        assert pagina.linee.passi[-1].prima == 1

    def test_senza_storia_non_si_confronta(self, db_session):
        nuovi = [_utente(iscritto=OGGI - timedelta(days=n)) for n in (1, 40)]
        _sfida(*nuovi)
        pagina = _pagina(Misura.NUOVI)
        assert (pagina.totale, pagina.prima) == (1, None)
        assert [r.user for r in pagina.persone] == [nuovi[0]]

    def test_settimane_che_finiscono_oggi(self, db_session):
        a, b = _utente(), _utente()
        _sfida(a, b, 6)
        _sfida(a, b, 7)
        passi = _pagina(Misura.PARTITE, Periodo.TRE_MESI).linee.passi
        assert len(passi) == 13
        assert [p.valore for p in passi[-2:]] == [1, 1]
        assert passi[-1].dal == OGGI - timedelta(days=6)

    @pytest.mark.parametrize("misura", list(Misura))
    def test_ogni_misura_su_un_database_vuoto(self, db_session, misura):
        pagina = _pagina(misura)
        assert (pagina.totale, pagina.prima, pagina.persone) == (0, None, [])


class TestFunzioni:
    def test_provata_riusata_e_nomi(self, db_session):
        a, b = _utente(), _utente()
        _prova(a)
        _prova(a, 1)
        _prova(b)
        _sfida(a, b, 40)
        pagina = pagina_funzioni(Periodo.MESE, oggi=OGGI)
        assert pagina.scelta.funzione is Funzione.ALLENAMENTO
        assert (pagina.scelta.provata, pagina.scelta.riusata) == (2, 1)
        assert [(r.user.id, r.volte) for r in pagina.persone] == [(a.id, 2), (b.id, 1)]
        assert pagina.prima is not None and pagina.prima[Funzione.SFIDA] == 2
        assert pagina.iscritti == 2

    def test_si_sceglie_anche_una_mai_usata(self, db_session):
        pagina = pagina_funzioni(Periodo.MESE, Funzione.TPA, OGGI)
        assert (pagina.scelta.funzione, pagina.persone) == (Funzione.TPA, [])
        assert len(pagina.fiore.petali) == len(Funzione)


class TestPagine:
    def _apri(self, app, ruolo, indirizzo):
        utente = _utente(ruolo)
        db.session.commit()
        client = app.test_client()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client.get(indirizzo)

    @pytest.mark.parametrize(
        "indirizzo",
        [
            "/admin/kpi/andamento",
            "/admin/kpi/andamento?misura=partite&giorni=30",
            "/admin/kpi/andamento?misura=nuovi&giorni=364",
            "/admin/kpi/andamento?misura=boh&giorni=12",
            "/admin/kpi/funzioni",
            "/admin/kpi/funzioni?funzione=sfida&giorni=182",
        ],
    )
    def test_si_aprono_con_i_nomi(self, app, db_session, indirizzo):
        a = _utente(iscritto=oggi_in_italia())
        _sfida(a, _utente(), oggi=oggi_in_italia())
        risposta = self._apri(app, UserRole.ADMIN, indirizzo)
        assert risposta.status_code == 200
        assert a.username in risposta.get_data(as_text=True)

    @pytest.mark.parametrize("pagina", ["andamento", "funzioni"])
    @pytest.mark.parametrize("ruolo", [UserRole.PLAYER, UserRole.DIRECTOR])
    def test_solo_l_amministratore(self, app, db_session, pagina, ruolo):
        for indirizzo in (pagina, f"{pagina}.csv"):
            risposta = self._apri(app, ruolo, f"/admin/kpi/{indirizzo}")
            assert risposta.status_code != 200

    @pytest.mark.parametrize(
        "indirizzo", ["andamento.csv?misura=partite", "funzioni.csv?funzione=sfida"]
    )
    def test_il_csv_ha_tutti_e_non_scrive_formule(self, app, db_session, indirizzo):
        furbo = _utente(username="=1+1")
        _sfida(furbo, _utente(), oggi=oggi_in_italia())
        risposta = self._apri(app, UserRole.ADMIN, f"/admin/kpi/{indirizzo}")
        assert risposta.mimetype == "text/csv"
        testo = risposta.get_data(as_text=True).lstrip("\ufeff")
        _testata, *righe = csv.reader(io.StringIO(testo))
        assert len(righe) == 2
        assert ["'=1+1", "", "1", oggi_in_italia().isoformat()] in righe
