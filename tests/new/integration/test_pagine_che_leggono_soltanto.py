"""Aprire una pagina non occupa la scrittura del database, se non c'è da scrivere.

SQLite ha un solo scrittore per volta. La pagina della gara del direttore
rifaceva **e salvava** la classifica degli esercizi a ogni apertura, e la sera
di gara si ricarica a ogni triangolo segnato: ogni volta metteva in fila i
punteggi degli altri tavoli. Le altre cercavano ciò che c'era da timbrare o da
cancellare dentro un `@transactional`.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from werkzeug.security import generate_password_hash

from models.base import db, utc_now
from models.challenge.models import Challenge
from models.competition.gara_challenge import (
    GaraChallenge,
    GaraChallengeAttempt,
    GaraChallengeClassification,
)
from models.competition.models import Gara, Inscription
from models.notification.models import (
    Notification,
    NotificationStatus,
    NotificationType,
)
from models.status_enum import Discipline, GaraStatus
from models.transaction.manager import TransactionManager
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


@pytest.fixture
def transazioni_aperte(monkeypatch):
    aperte = []
    originale = TransactionManager.transaction

    def contata(self, *args, **kwargs):
        aperte.append(kwargs)
        return originale(self, *args, **kwargs)

    monkeypatch.setattr(TransactionManager, "transaction", contata)
    return aperte


def _persona(db_session, nome: str, ruolo: str = UserRole.PLAYER.value) -> User:
    persona = User(
        username=nome,
        email=f"{nome}@test.com",
        role=ruolo,
        onboarding_completed=True,
        password_hash=generate_password_hash("test1234"),
    )
    db_session.add(persona)
    db_session.commit()
    return persona


def _entra(client, persona: User) -> None:
    client.post(
        "/auth/login", data={"username": persona.username, "password": "test1234"}
    )


@pytest.fixture
def direttore(db_session):
    return _persona(db_session, "dirige", UserRole.DIRECTOR.value)


@pytest.fixture
def gara(db_session, direttore):
    """In corso, con due esercizi fra i turni.

    Ada: 7 e 9 al primo, 4 al secondo. Bice: 9 al primo, 4 al secondo, quindi
    gli stessi migliori con meno tentativi. Ciro: niente di concluso.
    """
    gara = Gara(
        number=1,
        name="Con esercizi",
        date=date.today(),
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
        matchmaking_strategy="amalfi",
        status=GaraStatus.PLAYING.value,
        current_round=1,
        rounds_count=3,
        min_participants=2,
        director_id=direttore.id,
    )
    db_session.add(gara)
    db_session.flush()
    esercizi = []
    for turno in (1, 2):
        esercizio = Challenge(
            description=f"Prova {turno}",
            image_path="/x.png",
            is_active=True,
            created_by_id=direttore.id,
        )
        db_session.add(esercizio)
        db_session.flush()
        della_gara = GaraChallenge(
            gara_id=gara.id,
            challenge_id=esercizio.id,
            round_number=turno,
            max_attempts=3,
            added_by_id=direttore.id,
        )
        db_session.add(della_gara)
        db_session.flush()
        esercizi.append(della_gara)

    punteggi = {"ada": [(0, 7), (0, 9), (1, 4)], "bice": [(0, 9), (1, 4)], "ciro": []}
    for nome, fatti in punteggi.items():
        giocatore = _persona(db_session, nome)
        db_session.add(Inscription(user_id=giocatore.id, gara_id=gara.id))
        for numero, (quale, punti) in enumerate(fatti, start=1):
            db_session.add(
                GaraChallengeAttempt(
                    gara_challenge_id=esercizi[quale].id,
                    user_id=giocatore.id,
                    attempt_number=numero,
                    score=punti,
                    completed=True,
                )
            )
    ciro = User.query.filter_by(username="ciro").one()
    db_session.add(
        GaraChallengeAttempt(
            gara_challenge_id=esercizi[0].id,
            user_id=ciro.id,
            attempt_number=1,
            completed=False,
        )
    )
    db_session.commit()
    return gara


def _in_breve(righe):
    return [
        (
            r.position,
            r.user.username,
            r.total_best_score,
            r.total_all_attempts,
            r.challenges_completed,
        )
        for r in righe
    ]


CLASSIFICA = [(1, "bice", 13, 13, 2), (2, "ada", 13, 20, 2), (3, "ciro", 0, 0, 0)]


class TestLaClassificaDegliEsercizi:
    def test_mostrarla_non_la_salva(self, db_session, gara):
        assert _in_breve(GaraChallengeClassification.calcola(gara.id)) == CLASSIFICA
        db_session.commit()
        assert GaraChallengeClassification.query.count() == 0

    def test_salvarla_due_volte_non_la_raddoppia(self, db_session, gara):
        GaraChallengeClassification.calculate_for_gara(gara.id)
        GaraChallengeClassification.calculate_for_gara(gara.id)
        salvate = GaraChallengeClassification.query.order_by(
            GaraChallengeClassification.position
        )
        assert _in_breve(salvate) == CLASSIFICA

    @pytest.mark.parametrize("coda", ["", "/challenge_classification"])
    def test_le_pagine_del_direttore_non_scrivono(
        self, client, direttore, gara, transazioni_aperte, coda
    ):
        _entra(client, direttore)
        transazioni_aperte.clear()
        risposta = client.get(f"/admin/gara/{gara.id}{coda}")
        assert risposta.status_code == 200
        assert "bice" in risposta.get_data(as_text=True)
        assert transazioni_aperte == []


class TestLeNotifiche:
    @staticmethod
    def _notifica(db_session, persona, stato, giorni_fa: int) -> int:
        notifica = Notification(
            user_id=persona.id,
            notification_type=NotificationType.MATCH_PROPOSAL,
            title="Titolo",
            message="Testo",
            status=stato,
            created_at=utc_now() - timedelta(days=giorni_fa),
        )
        db_session.add(notifica)
        db_session.commit()
        return notifica.id

    def test_se_sono_gia_a_posto_la_pagina_non_scrive(
        self, client, db_session, transazioni_aperte
    ):
        persona = _persona(db_session, "legge")
        self._notifica(db_session, persona, NotificationStatus.READ, 2)
        _entra(client, persona)
        transazioni_aperte.clear()
        assert client.get("/player/notifications").status_code == 200
        assert transazioni_aperte == []

    def test_segna_le_nuove_e_toglie_le_vecchie(self, client, db_session):
        persona = _persona(db_session, "legge")
        nuova = self._notifica(db_session, persona, NotificationStatus.PENDING, 0)
        vecchia = self._notifica(db_session, persona, NotificationStatus.READ, 90)
        _entra(client, persona)
        assert client.get("/player/notifications").status_code == 200
        db.session.expire_all()
        assert db_session.get(Notification, nuova).status == NotificationStatus.SENT
        assert db_session.get(Notification, vecchia) is None


@pytest.mark.parametrize(
    "indirizzo", ["/challenges/", "/player/statistiche?sezione=allenamento"]
)
def test_l_allenamento_senza_obiettivi_raggiunti_non_scrive(
    client, db_session, transazioni_aperte, indirizzo
):
    persona = _persona(db_session, "allena")
    _entra(client, persona)
    transazioni_aperte.clear()
    assert client.get(indirizzo).status_code == 200
    assert transazioni_aperte == []


class TestOgniQuantoSiGuardanoLeNotifiche:
    """Tre secondi dove si segue una gara, dieci altrove."""

    def test_nelle_pagine_di_una_gara(self, client, direttore, gara):
        _entra(client, direttore)
        for indirizzo in (f"/admin/gara/{gara.id}", "/dashboard"):
            assert "interval: 3000," in client.get(indirizzo).get_data(as_text=True)

    def test_altrove(self, client, direttore):
        _entra(client, direttore)
        pagina = client.get("/player/notifications").get_data(as_text=True)
        assert "interval: 10000," in pagina
