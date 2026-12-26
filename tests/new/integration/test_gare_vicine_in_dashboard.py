"""Le gare vicine della dashboard, dalla route (`player.api_nearby_gare`).

Fino al 2026-12-26 la risposta leggeva `gara.nome`, che non esiste: con almeno
una gara aperta in zona la richiesta andava in 500 e la sezione restava
nascosta. Senza gare rispondeva bene, quindi il guasto non si vedeva.
"""

import uuid
from datetime import timedelta

import pytest

from models import Gara, User
from models.base import db, utc_now
from models.location.models import BilliardHall, UserLocationAvailability
from models.status_enum import Discipline, GaraStatus
from models.user.role_enum import UserRole


@pytest.fixture
def giocatore(db_session):
    """Chi gioca in una sala della provincia di prova."""
    uid = uuid.uuid4().hex[:8]
    sala = BilliardHall(
        name=f"Sala {uid}", city="Udine", province="UD", number_of_tables=4
    )
    utente = User(
        username=f"gv_{uid}",
        email=f"gv_{uid}@test.com",
        role=UserRole.PLAYER.value,
        onboarding_completed=True,
    )
    utente.set_password("test123")
    db.session.add_all([sala, utente])
    db.session.flush()
    db.session.add(
        UserLocationAvailability(
            user_id=utente.id, billiard_hall_id=sala.id, is_available=True
        )
    )
    db.session.commit()
    return utente, sala


def _gara_aperta(sala, name):
    adesso = utc_now()
    gara = Gara(
        name=name,
        number=3,
        date=(adesso + timedelta(days=5)).date(),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        status=GaraStatus.INSCRIPTION.value,
        inscription_start=adesso - timedelta(days=1),
        inscription_end=adesso + timedelta(days=4),
        billiard_hall_id=sala.id,
    )
    db.session.add(gara)
    db.session.commit()


@pytest.mark.parametrize(
    "name, mostrato", [("Torneo d'inverno", "Torneo d'inverno"), (None, "Gara #3")]
)
def test_una_gara_aperta_in_zona_si_legge(app, giocatore, name, mostrato):
    utente, sala = giocatore
    _gara_aperta(sala, name)
    client = app.test_client()
    client.post(
        "/auth/login", data={"username": utente.username, "password": "test123"}
    )

    risposta = client.get("/player/api/nearby-gare")

    assert risposta.status_code == 200
    (gara,) = risposta.get_json()["gare"]
    assert gara["name"] == mostrato
    assert gara["venue_name"] == sala.name
