"""La pagina dei KPI, dai fatti del database fino all'HTML (ADR-100)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta

import pytest

from models import db
from models.individual_match.match_models import IndividualMatch
from models.kpi.misure import Quota
from models.kpi.pagina import SETTIMANE_MOSTRATE, pagina_kpi
from models.location.models import BilliardHall
from models.status_enum import MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole
from models.user.session_models import UserSession

pytestmark = pytest.mark.integration

#: Un mercoledì: l'ultima settimana completa è quella di lunedì 23 novembre.
OGGI = date(2026, 12, 2)
ULTIMA = date(2026, 11, 23)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _utente(ruolo=UserRole.PLAYER, iscritto=date(2026, 1, 10)) -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(
        username=f"k{sigla}",
        email=f"{sigla}@test.com",
        role=ruolo.value,
        created_at=_mezzogiorno(iscritto),
        onboarding_completed=True,
    )
    user.set_password("pw123456")
    return _salva(user)


def _mezzogiorno(giorno: date) -> datetime:
    return datetime.combine(giorno, time(12))


def _sfida(uno, due, giorno, sala=None) -> IndividualMatch:
    return _salva(
        IndividualMatch(
            player1_id=uno.id,
            player2_id=due.id,
            billiard_hall_id=sala.id if sala else None,
            scheduled_at=_mezzogiorno(giorno),
            ended_at=_mezzogiorno(giorno),
            status=MatchStatus.CONFIRMED_BY_BOTH,
        )
    )


def test_la_zona_diventa_viva_alla_terza_settimana_buona(db_session):
    sala = _salva(BilliardHall(name="Sala", city="Udine"))
    giocatori = [_utente() for _ in range(6)]
    for indietro in range(3):
        giorno = ULTIMA - timedelta(weeks=indietro)
        for uno, due in zip(giocatori[::2], giocatori[1::2]):
            _sfida(uno, due, giorno, sala)

    pagina = pagina_kpi(OGGI)

    assert pagina.settimane[-1] == ULTIMA
    assert pagina.zone_vive == [0] * (SETTIMANE_MOSTRATE - 1) + [1]
    [udine] = pagina.zone
    assert (udine.nome, udine.persone, udine.viva) == ("Udine", [0, 6, 6, 6], True)


def test_la_settimana_in_corso_non_entra_nei_conti(db_session):
    _sfida(_utente(), _utente(), OGGI)
    pagina = pagina_kpi(OGGI)
    assert sum(pagina.attivi) == 0
    assert pagina.senza_sala == Quota(0, 0)


def test_chi_entra_e_non_fa_niente_e_presente_ma_non_attivo(db_session):
    _salva(UserSession(user_id=_utente().id, started_at=_mezzogiorno(ULTIMA)))
    _sfida(_utente(), _utente(), ULTIMA)
    pagina = pagina_kpi(OGGI)
    assert (pagina.attivi[-1], pagina.presenti[-1]) == (2, 3)


def test_un_nuovo_iscritto_comincia(db_session):
    iscritto = ULTIMA - timedelta(weeks=1)
    _sfida(_utente(iscritto=iscritto), _utente(), iscritto + timedelta(days=2))
    pagina = pagina_kpi(OGGI)
    assert pagina.settimane_di_inizio[-1] == iscritto
    assert pagina.comincia[-1] == Quota(1, 1)


class TestPagina:
    def _apri(self, app, ruolo, indirizzo):
        utente = _utente(ruolo)
        db.session.commit()
        client = app.test_client()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client.get(indirizzo)

    def test_si_apre_su_un_database_vuoto(self, app, db_session):
        risposta = self._apri(app, UserRole.ADMIN, "/admin/kpi/")
        assert risposta.status_code == 200
        assert "Quante zone vivono da sole?" in risposta.get_data(as_text=True)

    def test_si_apre_con_i_dati(self, app, db_session):
        oggi = date.today()
        sala = _salva(BilliardHall(name="Sala", city="Udine"))
        uno, due = _utente(iscritto=oggi - timedelta(days=60)), _utente()
        for n in range(12):
            _sfida(uno, due, oggi - timedelta(days=10 + n), sala)
        testo = self._apri(app, UserRole.ADMIN, "/admin/kpi/").get_data(as_text=True)
        assert "Udine" in testo
        assert uno.username in testo and due.username in testo

    @pytest.mark.parametrize("indirizzo", ["/admin/kpi/", "/admin/kpi/performance"])
    def test_solo_l_amministratore(self, app, db_session, indirizzo):
        risposta = self._apri(app, UserRole.DIRECTOR, indirizzo)
        assert risposta.status_code != 200


def test_le_tappe_dei_percorsi_per_mese_di_iscrizione(db_session):
    """ADR-107: i nuovi di ottobre, e chi ha giocato una sfida entro 30 giorni."""
    presto, tardi = (_utente(iscritto=date(2026, 10, 5)) for _n in range(2))
    amico = _utente()
    _sfida(presto, amico, date(2026, 10, 20))
    _sfida(tardi, amico, date(2026, 11, 20))

    righe = {r.tappa.codice: r.per_mese for r in pagina_kpi(OGGI).tappe}

    assert righe["sfida"] == {date(2026, 10, 1): Quota(1, 2)}
    assert righe["esercizio"] == {date(2026, 10, 1): Quota(0, 2)}
