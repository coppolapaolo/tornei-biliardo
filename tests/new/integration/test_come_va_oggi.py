"""«Oggi», la home dell'amministratore: cronaca, code e confronti (ADR-125)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta

import pytest

from models import Gara, Match, db
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.models import Inscription
from models.feedback.models import FeedbackReport
from models.giudizio.models import GiudizioGara
from models.individual_match.match_models import IndividualMatch
from models.istruttore.models import TrainingAssignment
from models.kpi.attivita import Funzione, leggi_attivita, leggi_fatti
from models.kpi.cronaca import ARGOMENTI, Argomento, cronaca
from models.kpi.in_attesa import Coda, in_attesa
from models.kpi.oggi import Confronto, pagina_oggi
from models.obiettivo.models import TrainingGoal
from models.status_enum import (
    DirectorRequestStatus,
    Discipline,
    GaraStatus,
    MatchStatus,
)
from models.tpa.models import TpaReferto
from models.training_sheet.models import TrainingSheet
from models.user.amicizia import Amicizia
from models.user.models import DirectorRequest, User
from models.user.role_enum import UserRole
from models.user.session_models import UserSession

pytestmark = pytest.mark.integration

#: Un mercoledì, le 18 in Italia.
ADESSO = datetime(2026, 12, 2, 17, 0)
STAMATTINA = datetime(2026, 12, 2, 8, 0)
IERI = datetime(2026, 12, 1, 20, 0)
UNA_SETTIMANA_FA = timedelta(days=7)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _utente(ruolo=UserRole.PLAYER, **campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    valori = {
        "created_at": datetime(2026, 1, 10, 12),
        "is_verified": True,
        "onboarding_completed": True,
        **campi,
    }
    user = User(
        username=f"o{sigla}", email=f"{sigla}@test.com", role=ruolo.value, **valori
    )
    user.set_password("pw123456")
    return _salva(user)


def _gara(**campi) -> Gara:
    return _salva(
        Gara(
            name="Gara del mercoledì",
            number=1,
            date=date(2026, 12, 2),
            discipline=Discipline.NINE_BALL.value,
            status=GaraStatus.COMPLETED.value,
            distance=5,
            **campi,
        )
    )


def _partita(gara, uno, due, quando=STAMATTINA) -> Match:
    return _salva(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=uno.id,
            player2_id=due.id,
            player1_score=5,
            player2_score=3,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
            ended_at=quando,
        )
    )


def _sfida(uno, due, quando=STAMATTINA) -> IndividualMatch:
    return _salva(
        IndividualMatch(
            player1_id=uno.id,
            player2_id=due.id,
            scheduled_at=quando,
            ended_at=quando,
            status=MatchStatus.CONFIRMED_BY_BOTH,
        )
    )


def _prove(user, quante, quando=STAMATTINA) -> None:
    esercizio = _salva(
        Challenge(description="x", image_path="/x.png", created_at=datetime(2026, 1, 1))
    )
    for n in range(quante):
        _salva(
            ChallengeAttempt(
                user_id=user.id,
                challenge_id=esercizio.id,
                attempted_at=quando + timedelta(minutes=n),
            )
        )


def _voci(argomento=None, dal=datetime(2026, 12, 1)):
    return cronaca(leggi_fatti(dal), dal, argomento)


class TestRegistro:
    """Le funzioni che prima i KPI non vedevano."""

    def _funzioni_di(self, user) -> set:
        return {a.funzione for a in leggi_attivita() if a.user_id == user.id}

    def test_ogni_funzione_ha_un_nome_e_un_argomento(self, app):
        with app.test_request_context():
            assert all(f.nome for f in Funzione)
            assert all(a.nome for a in Argomento)
        assert set(ARGOMENTI) == set(Funzione)

    def test_le_funzioni_nuove(self, db_session):
        a, b = _utente(), _utente()
        sfida = _sfida(b, _utente())
        scheda = _salva(TrainingSheet(owner_id=a.id, name="Base"))
        righe = {
            Funzione.TPA: TpaReferto(
                individual_match_id=sfida.id, compiler_id=a.id, game_type=9
            ),
            Funzione.OBIETTIVO: TrainingGoal(
                user_id=a.id, kind="abilita", target=70, deadline_kind="nessuna"
            ),
            Funzione.ESERCIZIO_CREATO: Challenge(
                description="x", image_path="/x.png", created_by_id=a.id
            ),
            Funzione.SCHEDA_PROPOSTA: TrainingAssignment(
                instructor_id=a.id, user_id=b.id, source_sheet_id=scheda.id
            ),
            Funzione.GIUDIZIO: GiudizioGara(gara_id=_gara().id, user_id=a.id, voto=4),
            Funzione.AMICIZIA: Amicizia(richiedente_id=a.id, destinatario_id=b.id),
            Funzione.SEGNALAZIONE: FeedbackReport(
                user_id=a.id, tipo="bug", titolo="t", corpo="c"
            ),
        }
        for riga in righe.values():
            _salva(riga)

        assert self._funzioni_di(a) == set(righe)

    def test_un_fatto_dice_quando_e_su_che_cosa(self, db_session):
        a, b = _utente(), _utente()
        partita = _partita(_gara(), a, b)
        fatti = leggi_fatti()
        assert {f.user_id for f in fatti} == {a.id, b.id}
        assert {(f.quando, f.oggetto_id) for f in fatti} == {(STAMATTINA, partita.id)}


class TestCronaca:
    def test_una_partita_e_una_voce_con_i_suoi_giocatori(self, db_session):
        a, b = _utente(), _utente()
        gara = _gara()
        _partita(gara, a, b)
        [voce] = _voci()
        assert {p.id for p in voce.persone} == {a.id, b.id}
        assert (voce.argomento, voce.gara, voce.volte) == (Argomento.PARTITE, gara, 1)

    def test_trenta_prove_nello_stesso_giorno_sono_una_voce(self, db_session):
        a = _utente()
        _prove(a, 30)
        _prove(a, 2, IERI)
        oggi, ieri = _voci()
        assert (oggi.volte, ieri.volte) == (30, 2)
        assert oggi.quando == STAMATTINA + timedelta(minutes=29)

    def test_dalla_piu_recente(self, db_session):
        _sfida(_utente(), _utente(), IERI)
        _prove(_utente(), 1)
        assert [v.argomento for v in _voci()] == [
            Argomento.ALLENAMENTO,
            Argomento.PARTITE,
        ]

    def test_il_filtro_tiene_un_argomento_solo(self, db_session):
        nuovo = _utente(created_at=STAMATTINA)
        _sfida(_utente(), _utente())
        _prove(_utente(), 1)
        assert len(_voci()) == 3
        [voce] = _voci(Argomento.PERSONE)
        assert voce.persone == [nuovo]
        assert len(_voci(Argomento.PARTITE)) == 1

    def test_l_iscrizione_porta_alla_sua_gara(self, db_session):
        gara = _gara()
        _salva(
            Inscription(gara_id=gara.id, user_id=_utente().id, created_at=STAMATTINA)
        )
        [voce] = _voci(Argomento.GARE)
        assert voce.gara == gara

    def test_iscriversi_a_due_gare_e_una_voce_senza_gara(self, db_session):
        a = _utente()
        for _n in range(2):
            _salva(Inscription(gara_id=_gara().id, user_id=a.id, created_at=STAMATTINA))
        [voce] = _voci(Argomento.GARE)
        assert (voce.volte, voce.gara) == (2, None)


class TestInAttesa:
    def test_senza_niente_da_decidere_e_vuota(self, db_session):
        assert in_attesa(_utente(UserRole.ADMIN), []) == []

    def test_conta_e_dice_da_quando(self, db_session):
        admin = _utente(UserRole.ADMIN)
        for giorni in (1, 5):
            _salva(
                DirectorRequest(
                    user_id=_utente().id,
                    status=DirectorRequestStatus.PENDING.value,
                    requested_at=ADESSO - timedelta(days=giorni),
                )
            )
        _utente(is_verified=False)
        code = {c.coda: c for c in in_attesa(admin, [])}
        assert set(code) == {Coda.DIRETTORI, Coda.EMAIL}
        assert code[Coda.DIRETTORI].quante == 2
        assert code[Coda.DIRETTORI].dal == ADESSO - timedelta(days=5)
        assert code[Coda.EMAIL].quante == 1


class TestConfronti:
    def _pagina(self, **campi):
        return pagina_oggi(_utente(UserRole.ADMIN), adesso=ADESSO, **campi)

    def test_su_un_database_vuoto(self, db_session):
        pagina = self._pagina()
        assert pagina.partite == pagina.attive == Confronto(0, 0)
        assert (pagina.voci, pagina.collegati) == ([], 0)

    def test_una_settimana_fa_si_ferma_alla_stessa_ora(self, db_session):
        """Alle 18 non si confronta mezza giornata con una intera."""
        a, b = _utente(), _utente()
        _sfida(a, b)
        _sfida(a, b, STAMATTINA - UNA_SETTIMANA_FA)
        _sfida(a, b, ADESSO - UNA_SETTIMANA_FA + timedelta(hours=3))
        pagina = self._pagina()
        assert pagina.partite == Confronto(1, 1)
        assert pagina.attive == Confronto(2, 2)

    def test_a_cavallo_dell_ora_legale_conta_l_orologio(self, db_session):
        """Il 25 ottobre 2026 si torna all'ora solare."""
        a, b = _utente(), _utente()
        # Le 18:30 del 21 ottobre, in Italia: dopo le 18, quindi fuori.
        _sfida(a, b, datetime(2026, 10, 21, 16, 30))
        # Le 17:30: dentro.
        _sfida(a, b, datetime(2026, 10, 21, 15, 30))
        pagina = pagina_oggi(
            _utente(UserRole.ADMIN), adesso=datetime(2026, 10, 28, 17, 0)
        )
        assert pagina.partite == Confronto(0, 1)

    def test_chi_e_collegato_adesso(self, db_session):
        for minuti, chiusa in ((2, False), (2, True), (300, False)):
            visto = ADESSO - timedelta(minutes=minuti)
            _salva(
                UserSession(
                    user_id=_utente().id,
                    started_at=visto,
                    last_seen_at=visto,
                    ended_at=visto if chiusa else None,
                )
            )
        pagina = self._pagina()
        assert (pagina.collegati, pagina.entrate) == (1, Confronto(3, 0))

    def test_l_amministratore_non_si_conta(self, db_session):
        admin = _utente(UserRole.ADMIN, created_at=STAMATTINA)
        _salva(UserSession(user_id=admin.id, started_at=ADESSO, last_seen_at=ADESSO))
        pagina = pagina_oggi(admin, adesso=ADESSO)
        assert pagina.entrate == pagina.nuovi_account == Confronto(0, 0)

    def test_la_giornata_conta_le_persone_non_le_azioni(self, db_session):
        _prove(_utente(), 20)
        _prove(_utente(), 1)
        # Le 8 UTC sono le 9 in Italia.
        assert self._pagina().giornata.ore[9].oggi == 2

    def test_il_solito_e_la_media_su_ventotto_giorni(self, db_session):
        a = _utente()
        for giorni in (7, 14):
            _prove(a, 1, STAMATTINA - timedelta(days=giorni))
        assert self._pagina().giornata.ore[9].solito == pytest.approx(2 / 28)

    def test_si_puo_tornare_indietro_nei_giorni(self, db_session):
        _prove(_utente(), 1, ADESSO - timedelta(days=6))
        assert self._pagina().voci == []
        assert len(self._pagina(giorni=10).voci) == 1


class TestPagine:
    def _apri(self, app, ruolo, indirizzo):
        utente = _utente(ruolo)
        db.session.commit()
        client = app.test_client()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client.get(indirizzo)

    def test_l_amministratore_apre_su_oggi(self, app, db_session):
        a, b = _utente(), _utente()
        gara = _gara()
        _partita(gara, a, b, datetime.now() - timedelta(minutes=1))
        _utente(is_verified=False)
        testo = self._apri(app, UserRole.ADMIN, "/dashboard").get_data(as_text=True)
        assert a.username in testo and b.username in testo
        assert gara.name in testo
        assert "Email mai confermate" in testo

    def test_su_un_database_vuoto(self, app, db_session):
        risposta = self._apri(app, UserRole.ADMIN, "/dashboard")
        assert risposta.status_code == 200
        assert "Niente da decidere." in risposta.get_data(as_text=True)

    @pytest.mark.parametrize(
        "indirizzo",
        [
            "/dashboard?argomento=allenamento&giorni=10",
            "/dashboard?argomento=boh&giorni=x",
        ],
    )
    def test_i_filtri_anche_scritti_male(self, app, db_session, indirizzo):
        assert self._apri(app, UserRole.ADMIN, indirizzo).status_code == 200

    def test_della_scheda_di_un_altro_non_c_e_il_contenuto(self, app, db_session):
        """Chi si allena e quando, non che cosa ha scritto né quanto ha fatto."""
        a = _utente()
        _salva(TrainingSheet(owner_id=a.id, name="Scheda segreta"))
        _prove(a, 1, datetime.now() - timedelta(minutes=1))
        testo = self._apri(app, UserRole.ADMIN, "/dashboard").get_data(as_text=True)
        assert a.username in testo
        assert "Scheda segreta" not in testo

    def test_le_gare_hanno_la_loro_pagina(self, app, db_session):
        gara = _gara()
        testo = self._apri(app, UserRole.ADMIN, "/dashboard/gare").get_data(
            as_text=True
        )
        assert gara.name in testo

    @pytest.mark.parametrize("ruolo", [UserRole.PLAYER, UserRole.DIRECTOR])
    def test_gli_altri_restano_dov_erano(self, app, db_session, ruolo):
        assert self._apri(app, ruolo, "/dashboard/gare").status_code != 200
        testo = self._apri(app, ruolo, "/dashboard").get_data(as_text=True)
        assert "Aspettano te" not in testo
