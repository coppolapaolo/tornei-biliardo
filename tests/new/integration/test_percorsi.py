"""I percorsi di scoperta (ADR-107): ogni tappa dal suo fatto, home e pagina."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta

import pytest

from models.base import db, utc_now
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.models import Gara, Inscription
from models.giudizio.models import GiudizioGara
from models.individual_match.match_models import IndividualMatch
from models.location.models import BilliardHall
from models.match.models import Match
from models.percorsi.registro import PER_CODICE, PERCORSI
from models.percorsi.service import avanzamenti, percorsi_nascosti
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.tpa.models import TpaReferto
from models.training_sheet.models import TrainingSession, TrainingSheet
from models.user.models import User
from models.user.role_enum import GrantableRole
from models.user.role_grant import RoleGrant

QUANDO = datetime(2026, 12, 1, 12, 0)
GIORNO = date(2026, 12, 1)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _utente(**campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=sigla, email=f"{sigla}@test.com", role="player", **campi)
    user.set_password("x")
    return _salva(user)


def _gara(**campi) -> Gara:
    base = dict(
        name="Gara",
        number=1,
        date=GIORNO,
        discipline=Discipline.NINE_BALL.value,
        status=GaraStatus.COMPLETED.value,
        distance=5,
        created_at=QUANDO,
    )
    return _salva(Gara(**{**base, **campi}))


def _sfida(uno, due, status=MatchStatus.CONFIRMED_BY_BOTH, **campi) -> IndividualMatch:
    base = dict(
        player1_id=uno.id,
        player2_id=due.id,
        scheduled_at=QUANDO,
        ended_at=QUANDO,
        status=status,
    )
    return _salva(IndividualMatch(**{**base, **campi}))


def _esercizio(autore=None) -> Challenge:
    return _salva(
        Challenge(
            title="Fila",
            description="x",
            image_path="x.png",
            created_by_id=autore.id if autore else None,
            created_at=QUANDO,
        )
    )


def _prova(chi, esercizio, quando=QUANDO) -> ChallengeAttempt:
    return _salva(
        ChallengeAttempt(challenge_id=esercizio.id, user_id=chi.id, attempted_at=quando)
    )


def _gara_senza_date(uno, due) -> None:
    """Una gara giocata, con iscrizione e partita senza alcun orario."""
    gara = _gara()
    iscrizione = _salva(Inscription(gara_id=gara.id, user_id=uno.id))
    partita = _salva(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=uno.id,
            player2_id=due.id,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
        )
    )
    # Dopo l'inserimento: alla nascita il default metterebbe l'ora di adesso.
    iscrizione.created_at = None
    partita.created_at = partita.ended_at = None
    db.session.flush()


def _tappe(user) -> set:
    return {codice for a in avanzamenti(user.id) for codice in a.raggiunte}


class TestTappe:
    def test_chi_arriva_non_ha_fatto_niente(self, db_session):
        assert _tappe(_utente()) == set()

    def test_la_citta(self, db_session):
        assert _tappe(_utente(home_city="Udine")) == {"citta"}
        assert _tappe(_utente(home_city=" ")) == set()

    def test_iscritto_e_poi_giocatore_di_una_gara(self, db_session):
        io, altro = _utente(), _utente()
        gara = _gara()
        _salva(Inscription(gara_id=gara.id, user_id=io.id))
        assert _tappe(io) == {"iscrizione"}
        _salva(
            Match(
                gara_id=gara.id,
                round_number=1,
                player1_id=altro.id,
                player2_id=io.id,
                status=MatchStatus.CLOSED_UNILATERALLY.value,
                ended_at=QUANDO,
            )
        )
        assert _tappe(io) == {"iscrizione", "gara_giocata"}

    def test_senza_data_vale_il_giorno_della_gara(self, db_session):
        """Le righe più vecchie non dicono quando sono nate."""
        io, altro = _utente(), _utente()
        _gara_senza_date(io, altro)
        (gioca,) = [a for a in avanzamenti(io.id) if a.percorso.codice == "gioca"]
        assert gioca.raggiunte == {"iscrizione": GIORNO, "gara_giocata": GIORNO}

    def test_una_gara_di_prova_non_conta(self, db_session):
        io = _utente()
        gara = _gara(is_prova=True, director_id=io.id)
        _salva(Inscription(gara_id=gara.id, user_id=io.id))
        assert _tappe(io) == set()

    def test_la_sfida_conta_prima_della_conferma(self, db_session):
        io, altro = _utente(), _utente()
        sfida = _sfida(io, altro, MatchStatus.CONFIRMED_BY_BOTH)
        assert _tappe(io) == {"sfida", "sfida_confermata"}
        assert _tappe(altro) == {"sfida", "sfida_confermata"}
        _salva(
            TpaReferto(
                individual_match_id=sfida.id,
                compiler_id=io.id,
                game_type=9,
                closed_at=QUANDO,
            )
        )
        assert "referto" in _tappe(io)
        assert "referto" not in _tappe(altro)

    def test_rifare_vale_per_lo_stesso_esercizio_in_un_altro_giorno(self, db_session):
        io = _utente()
        uno, due = _esercizio(), _esercizio()
        _prova(io, uno)
        _prova(io, uno, QUANDO + timedelta(hours=1))
        _prova(io, due, QUANDO + timedelta(days=1))
        assert _tappe(io) == {"esercizio"}
        _prova(io, uno, QUANDO + timedelta(days=2))
        (allenati,) = [a for a in avanzamenti(io.id) if a.percorso.codice == "allenati"]
        assert allenati.raggiunte["esercizio_rifatto"] == GIORNO + timedelta(days=2)

    def test_la_scheda(self, db_session):
        io = _utente()
        scheda = _salva(TrainingSheet(name="Base", owner_id=io.id))
        _salva(TrainingSession(sheet_id=scheda.id, user_id=io.id, started_at=QUANDO))
        assert _tappe(io) == {"scheda"}

    def test_organizzare(self, db_session):
        io = _utente()
        aperta = _gara(director_id=io.id, status=GaraStatus.INSCRIPTION.value)
        assert _tappe(io) == {"gara_creata"}
        # Senza `completed_at`, come le gare di prima del 2026-12-20.
        aperta.status = GaraStatus.COMPLETED.value
        for _n in range(4):
            _salva(GiudizioGara(gara_id=aperta.id, user_id=_utente().id, voto=5))
        assert _tappe(io) == {"gara_creata", "gara_conclusa"}
        _salva(GiudizioGara(gara_id=aperta.id, user_id=_utente().id, voto=4))
        assert _tappe(io) == {"gara_creata", "gara_conclusa", "giudizi"}

    def test_insegnare(self, db_session):
        io, allievo, admin = _utente(), _utente(), _utente()
        mio = _esercizio(io)
        _prova(io, mio)
        assert _tappe(io) == {"esercizio", "esercizio_creato"}
        _prova(allievo, mio)
        _salva(
            RoleGrant(
                user_id=io.id,
                role=GrantableRole.INSTRUCTOR.value,
                granted_by_id=admin.id,
            )
        )
        assert _tappe(io) >= {"esercizio_creato", "provato_da_altri", "istruttore"}

    def test_di_tutti_e_di_uno_e_la_stessa_risposta(self, db_session):
        """I KPI chiedono di tutti: ogni tappa deve saper rispondere."""
        io, altro = _utente(home_city="Udine"), _utente()
        _sfida(io, altro)
        _prova(io, _esercizio(altro))
        _gara(director_id=io.id)
        from models.percorsi.fatti import prime_volte

        for percorso in PERCORSI:
            for tappa in percorso.tappe:
                di_tutti = prime_volte(tappa.raggiunta)
                for chi in (io, altro):
                    da_solo = prime_volte(tappa.raggiunta, chi.id)
                    assert da_solo.get(chi.id) == di_tutti.get(chi.id), tappa.codice


class TestPagine:
    @pytest.fixture
    def entrato(self, logged_in_client):
        return logged_in_client(role="player")

    def test_non_mi_interessa_toglie_il_percorso_e_si_rimette(self, entrato):
        client, user = entrato
        assert "/percorsi/gioca/nascondi" in client.get("/dashboard").text
        client.post("/player/percorsi/gioca/nascondi")
        db.session.expire_all()
        assert percorsi_nascosti(db.session.get(User, user.id)) == {"gioca"}
        assert "/percorsi/gioca/nascondi" not in client.get("/dashboard").text

        pagina = client.get("/player/percorsi").text
        assert pagina.count("data-percorso=") == len(PERCORSI)
        assert "/percorsi/gioca/riprendi" in pagina
        client.post("/player/percorsi/gioca/riprendi")
        db.session.expire_all()
        assert percorsi_nascosti(db.session.get(User, user.id)) == set()

    def test_un_percorso_inventato_non_si_salva(self, entrato):
        client, user = entrato
        client.post("/player/percorsi/boh/nascondi")
        db.session.expire_all()
        assert db.session.get(User, user.id).percorsi_nascosti is None

    def test_la_home_dice_che_cosa_e_appena_stato_fatto(self, entrato):
        client, user = entrato
        _prova(user, _esercizio(), utc_now())
        db.session.commit()
        html = client.get("/dashboard").text
        assert "Fatto: il tuo primo esercizio" in html
        assert "Rifai un esercizio in un altro giorno" in html

    @pytest.mark.parametrize(
        "ruolo, indirizzo",
        [
            ("player", "/dashboard"),
            ("player", "/player/percorsi"),
            ("admin", "/admin/kpi/"),
        ],
    )
    def test_si_apre_anche_con_righe_senza_data(
        self, logged_in_client, ruolo, indirizzo
    ):
        client, user = logged_in_client(role=ruolo)
        _gara_senza_date(user, _utente())
        db.session.commit()
        assert client.get(indirizzo).status_code == 200

    def test_ogni_comando_porta_a_una_pagina_che_si_apre(self, entrato):
        client, user = entrato
        user.onboarding_completed = True
        db.session.commit()
        from flask import url_for

        with client.application.test_request_context():
            indirizzi = {
                url_for(t.endpoint) for p in PER_CODICE.values() for t in p.tappe
            }
        for indirizzo in indirizzi:
            assert client.get(indirizzo).status_code == 200, indirizzo


def test_la_gara_si_propone_solo_se_e_in_zona_e_con_le_iscrizioni_aperte(db_session):
    from models.location.vicino import iscrizioni_aperte_in_zona
    from models.location.zona import Zona

    zona = Zona(nome="Udine", raggio_km=30, latitude=46.06, longitude=13.24)
    sala = _salva(
        BilliardHall(name="Sala", city="Udine", latitude=46.07, longitude=13.23)
    )
    assert not iscrizioni_aperte_in_zona(zona)
    ora = utc_now()
    gara = _gara(
        billiard_hall_id=sala.id,
        date=ora.date() + timedelta(days=5),
        status=GaraStatus.INSCRIPTION.value,
        inscription_start=ora - timedelta(days=1),
        inscription_end=ora + timedelta(days=1),
    )
    assert iscrizioni_aperte_in_zona(zona)
    gara.inscription_start = ora + timedelta(hours=1)
    db.session.flush()
    assert not iscrizioni_aperte_in_zona(zona)
