"""Gli interventi dell'amministratore si registrano da soli (ADR-100)."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import date, datetime

import pytest

from models import db
from models.kpi.interventi import (
    INTERVENTI,
    Ambito,
    InterventoAdmin,
    leggi_interventi,
)
from models.location.models import BilliardHall
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


def _client(app, ruolo):
    sigla = uuid.uuid4().hex[:8]
    user = User(
        username=f"i{sigla}",
        email=f"{sigla}@test.com",
        role=ruolo.value,
        onboarding_completed=True,
    )
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    client = app.test_client()
    client.post("/auth/login", data={"username": user.username, "password": "pw123456"})
    return client, user.id


def _sala() -> int:
    sala = BilliardHall(name="Sala", city="Udine")
    db.session.add(sala)
    db.session.commit()
    return sala.id


def _registrati():
    return [(r.endpoint, r.admin_id) for r in InterventoAdmin.query.all()]


def test_un_azione_riuscita_si_registra(app, db_session):
    sala_id = _sala()
    client, admin_id = _client(app, UserRole.ADMIN)
    indirizzo = f"/admin/venues/{sala_id}/toggle"
    assert client.post(indirizzo, json={"field": "sbagliato"}).status_code == 400
    assert _registrati() == []
    client.post(indirizzo, json={"field": "verified", "value": True})
    assert _registrati() == [("admin.venue.toggle_venue_status", admin_id)]


def test_aprire_un_modulo_non_e_un_intervento(app, db_session):
    client, _ = _client(app, UserRole.ADMIN)
    assert client.get("/admin/venues/new").status_code == 200
    assert _registrati() == []


def test_un_azione_rifiutata_non_si_registra(app, db_session):
    sala_id = _sala()
    client, _ = _client(app, UserRole.DIRECTOR)
    assert client.post(f"/admin/venues/{sala_id}/toggle").status_code == 403
    assert _registrati() == []


def test_si_contano_per_settimana_e_per_ambito(app, db_session):
    _, admin_id = _client(app, UserRole.ADMIN)
    for endpoint, giorno in (
        ("admin.venue.create_venue", 17),
        ("admin.venue.create_venue", 24),
        ("admin.user.merge_users", 24),
        ("endpoint.che.non.esiste.piu", 24),
    ):
        db.session.add(
            InterventoAdmin(
                endpoint=endpoint,
                admin_id=admin_id,
                created_at=datetime(2026, 11, giorno, 12),
            )
        )
    db.session.commit()

    letti = leggi_interventi([date(2026, 11, 16), date(2026, 11, 23)])

    assert letti.dal == date(2026, 11, 17)
    assert letti.per_ambito[Ambito.SALE] == [1, 1]
    assert letti.per_ambito[Ambito.ACCOUNT] == [0, 1]
    assert letti.per_settimana == [1, 2]


def test_ogni_azione_riservata_all_amministratore_ha_il_suo_ambito(app):
    """Un'azione nuova va in `INTERVENTI`, o il conto resta basso in silenzio."""
    azioni = {
        regola.endpoint
        for regola in app.url_map.iter_rules()
        if regola.methods - {"GET", "HEAD", "OPTIONS"}
        and getattr(app.view_functions[regola.endpoint], "_richiede_admin", False)
        and not regola.endpoint.startswith("gamification.")
    }
    # Le fa di norma il gestore della sala: contano quando deve farle l'admin.
    anche_del_gestore = {
        "admin.venue.process_venue_manager_request",
        "admin.venue.revoke_venue_manager",
    }
    assert azioni == set(INTERVENTI) - anche_del_gestore


def test_la_migration_si_puo_ripetere(tmp_path):
    from importlib import import_module

    migration = import_module("migrations.20261227_intervento_admin")
    percorso = str(tmp_path / "prova.db")
    migration.upgrade_sqlite(percorso)
    migration.upgrade_sqlite(percorso)
    with sqlite3.connect(percorso) as conn:
        colonne = {r[1] for r in conn.execute("PRAGMA table_info(intervento_admin)")}
    assert colonne == {c.name for c in InterventoAdmin.__table__.columns}
