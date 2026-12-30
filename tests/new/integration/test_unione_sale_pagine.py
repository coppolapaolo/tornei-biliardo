"""Dalle pagine dell'amministratore: unire due sale, cancellarne una (ADR-130)."""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from models import BilliardHall, User
from models.base import db
from models.competition.models import Gara
from models.status_enum import Discipline, GaraStatus
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


@pytest.fixture
def entra(client, db_session):
    def _entra(ruolo: str):
        sigla = uuid.uuid4().hex[:8]
        u = User(username=f"u_{sigla}", email=f"u_{sigla}@test.com", role=ruolo)
        u.set_password("pw123456")
        db.session.add(u)
        db.session.commit()
        client.post(
            "/auth/login", data={"username": u.username, "password": "pw123456"}
        )
        return client

    return _entra


@pytest.fixture
def sale(db_session):
    sigla = uuid.uuid4().hex[:6]
    vera = BilliardHall(name=f"stella {sigla}", city="Udine")
    doppia = BilliardHall(name=f"Stella {sigla}", is_active=False)
    db.session.add_all([vera, doppia])
    db.session.commit()
    return vera, doppia


def _gara_in(sala: BilliardHall) -> Gara:
    gara = Gara(
        number=1,
        name="G",
        date=date(2026, 3, 1),
        status=GaraStatus.COMPLETED.value,
        distance=5,
        discipline=Discipline.EIGHT_BALL.value,
        rounds_count=3,
        billiard_hall_id=sala.id,
        location=sala.name,
    )
    db.session.add(gara)
    db.session.commit()
    return gara


def test_si_sceglie_si_legge_si_conferma(entra, sale):
    vera, doppia = sale
    gara = _gara_in(doppia)
    c = entra(UserRole.ADMIN.value)
    pagina = f"/admin/venues/{doppia.id}/unisci"

    assert pagina in c.get("/admin/venues").get_data(as_text=True)
    scelta = c.get(pagina).get_data(as_text=True)
    assert f"{pagina}?in={vera.id}" in scelta
    assert f"/admin/venues/{doppia.id}/cancella" not in scelta

    riepilogo = c.get(f"{pagina}?in={vera.id}").get_data(as_text=True)
    assert "1 gara" in riepilogo and f"Unisci a {vera.name}" in riepilogo
    assert db.session.get(BilliardHall, doppia.id) is not None

    assert c.post(pagina).status_code == 400
    c.post(pagina, data={"resta_id": vera.id})
    assert db.session.get(Gara, gara.id).billiard_hall_id == vera.id
    assert c.get(pagina).status_code == 404
    storia = c.get(f"/admin/venues/{vera.id}").get_data(as_text=True)
    assert "Un doppione è stato unito a questa sala" in storia


def test_cancellare_una_sala_mai_usata(entra, sale):
    _vera, doppia = sale
    sala_id = doppia.id
    c = entra(UserRole.ADMIN.value)
    cancella = f"/admin/venues/{sala_id}/cancella"
    assert cancella in c.get(f"/admin/venues/{sala_id}/unisci").get_data(as_text=True)
    c.post(cancella)
    db.session.expire_all()
    assert db.session.get(BilliardHall, sala_id) is None


def test_un_direttore_non_puo(entra, sale):
    vera, doppia = sale
    c = entra(UserRole.DIRECTOR.value)
    c.get(f"/admin/venues/{doppia.id}/unisci")
    c.post(f"/admin/venues/{doppia.id}/unisci", data={"resta_id": vera.id})
    c.post(f"/admin/venues/{doppia.id}/cancella")
    assert db.session.get(BilliardHall, doppia.id) is not None
