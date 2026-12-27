"""Settimane attive, «Per la community» e saluto al login (ADR-108)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta

from models.base import db, utc_now
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.models import Gara, Inscription
from models.dashboard.activity_feedback import _expanded_rows
from models.individual_match.match_models import IndividualMatch
from models.kpi.calendario import SETTIMANA, lunedi, oggi
from models.location.models import BilliardHall
from models.match.models import Match
from models.percorsi.comunita import per_la_community
from models.percorsi.settimane import SETTIMANE_GUARDATE, settimane_attive
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _utente(**campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=sigla, email=f"{sigla}@test.com", role="player", **campi)
    user.set_password("pw123456")
    return _salva(user)


def _gara(chi_dirige=None, quando=date(2026, 12, 1), **campi) -> Gara:
    base = dict(
        name="Gara",
        number=1,
        date=quando,
        discipline=Discipline.NINE_BALL.value,
        status=GaraStatus.COMPLETED.value,
        distance=5,
        director_id=chi_dirige.id if chi_dirige else None,
    )
    return _salva(Gara(**{**base, **campi}))


def _iscrivi(gara, *giocatori, **campi):
    for chi in giocatori:
        _salva(Inscription(gara_id=gara.id, user_id=chi.id, **campi))


def _esercizio(autore) -> Challenge:
    return _salva(
        Challenge(
            title="Fila",
            description="x",
            image_path="x.png",
            created_by_id=autore.id,
        )
    )


def _prova(chi, esercizio, quando: datetime):
    _salva(
        ChallengeAttempt(challenge_id=esercizio.id, user_id=chi.id, attempted_at=quando)
    )


def _meta_settimana() -> datetime:
    """Mercoledì a mezzogiorno: lontano dal lunedì, che si sposta con l'ora legale."""
    return datetime.combine(lunedi(oggi()) + timedelta(days=2), time(12))


class TestSettimaneAttive:
    def test_chi_non_ha_fatto_niente(self, db_session):
        assert settimane_attive(_utente().id) == 0

    def test_due_volte_nella_stessa_settimana_contano_una(self, db_session):
        io, ora = _utente(), utc_now()
        esercizio = _esercizio(io)
        _prova(io, esercizio, ora)
        _prova(io, esercizio, ora)
        assert settimane_attive(io.id) == 1

    def test_una_settimana_saltata_non_azzera(self, db_session):
        io, ora = _utente(), _meta_settimana()
        esercizio = _esercizio(io)
        for indietro in (0, 1, 3):
            _prova(io, esercizio, ora - SETTIMANA * indietro)
        assert settimane_attive(io.id) == 3

    def test_oltre_le_settimane_guardate_non_conta(self, db_session):
        io, ora = _utente(), _meta_settimana()
        esercizio = _esercizio(io)
        _prova(io, esercizio, ora - SETTIMANA * (SETTIMANE_GUARDATE - 1))
        assert settimane_attive(io.id) == 1
        _prova(io, esercizio, ora - SETTIMANA * SETTIMANE_GUARDATE)
        assert settimane_attive(io.id) == 1

    def test_gara_sfida_ed_esercizio_si_sommano(self, db_session):
        io, altro, ora = _utente(), _utente(), utc_now()
        gara = _gara()
        _salva(
            Match(
                gara_id=gara.id,
                round_number=1,
                player1_id=io.id,
                player2_id=altro.id,
                status=MatchStatus.CLOSED_UNILATERALLY.value,
                ended_at=ora,
            )
        )
        _salva(
            IndividualMatch(
                player1_id=altro.id,
                player2_id=io.id,
                scheduled_at=ora - SETTIMANA,
                ended_at=ora - SETTIMANA,
                status=MatchStatus.CONFIRMED_BY_BOTH,
            )
        )
        _prova(io, _esercizio(altro), ora - SETTIMANA * 2)
        assert settimane_attive(io.id) == 3
        assert settimane_attive(altro.id) == 2

    def test_la_home_lo_dice_solo_a_chi_ne_ha(self, db_session):
        io = _utente()
        icone = {r["icon"] for r in _expanded_rows(io.id)}
        assert "fa-calendar-check" not in icone
        _prova(io, _esercizio(io), utc_now())
        titoli = [str(r["title"]) for r in _expanded_rows(io.id)]
        assert "1 delle ultime 12 settimane" in titoli


class TestPerLaCommunity:
    def test_chi_non_ha_fatto_niente_non_ha_la_sezione(self, db_session):
        assert not per_la_community(_utente().id)

    def test_conta_chi_ha_esordito_in_una_sua_gara(self, db_session):
        io, nuovo, esperto = _utente(), _utente(), _utente()
        prima = _gara(quando=date(2026, 11, 1))
        _iscrivi(prima, esperto)
        for giorno in (1, 8):
            _iscrivi(_gara(io, date(2026, 12, giorno)), io, nuovo, esperto)
        assert per_la_community(io.id).esordienti == 1

    def test_non_contano_prove_ritiri_e_gare_ancora_aperte(self, db_session):
        io = _utente()
        _iscrivi(_gara(io, is_prova=True), _utente())
        _iscrivi(_gara(io, status=GaraStatus.PLAYING.value), _utente())
        _iscrivi(_gara(io), _utente(), is_withdrawn=True)
        assert per_la_community(io.id).esordienti == 0

    def test_conta_le_altre_persone_che_provano_i_suoi_esercizi(self, db_session):
        io, altro = _utente(), _utente()
        uno, due = _esercizio(io), _esercizio(io)
        _prova(io, uno, utc_now())
        _prova(altro, uno, utc_now())
        _prova(altro, due, utc_now() - timedelta(days=1))
        assert per_la_community(io.id).allenati == 1

    def test_una_sala_conta_quando_ci_si_e_giocato(self, db_session):
        io = _utente()
        sala = _salva(BilliardHall(name="Nuova", city="Udine", added_by_id=io.id))
        assert per_la_community(io.id).sale == 0
        _gara(billiard_hall_id=sala.id)
        assert per_la_community(io.id).sale == 1


class TestPagine:
    def _entra(self, client, utente):
        db.session.commit()
        return client.post(
            "/auth/login",
            data={"username": utente.username, "password": "pw123456"},
            follow_redirects=True,
        ).get_data(as_text=True)

    def test_la_mascotte_saluta_una_volta_al_login(self, client, db_session):
        pagina = self._entra(client, _utente(is_verified=True))
        assert 'id="saluto-mascotte"' in pagina
        assert pagina.count("Che piacere rivederti!") == 1
        assert 'id="saluto-mascotte"' not in client.get("/").get_data(as_text=True)

    def test_il_profilo_mostra_i_fatti(self, client, db_session):
        io, altro = _utente(is_verified=True), _utente()
        self._entra(client, io)
        assert "data-community" not in client.get("/player/profile").get_data(
            as_text=True
        )
        _prova(altro, _esercizio(io), utc_now())
        db.session.commit()
        pagina = client.get("/player/profile").get_data(as_text=True)
        assert "1 persona ha provato i suoi esercizi" in pagina
