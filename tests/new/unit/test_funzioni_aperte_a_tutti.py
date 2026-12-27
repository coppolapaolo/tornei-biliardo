"""Le funzioni sono aperte a chi è registrato (ADR-105).

Prima chi arrivava non vedeva sfide, esercizi, esami né referto TPA finché non
aveva giocato abbastanza, e in produzione niente gli diceva che c'erano.
"""

import importlib.util
import sqlite3
import uuid
from pathlib import Path

import pytest

from models.challenge.models import Challenge
from models.user.models import User
from models.user.role_enum import UserRole

MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "migrations"
    / "20261229_funzioni_aperte_a_tutti.py"
)


def _utente(db_session, role=UserRole.PLAYER.value) -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(
        username=f"nuovo_{sigla}",
        email=f"nuovo_{sigla}@example.com",
        role=role,
        onboarding_completed=True,
    )
    user.set_password("prova123")
    db_session.add(user)
    db_session.commit()
    return user


def _client(app, user):
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return client


@pytest.mark.parametrize(
    "url",
    [
        "/challenges/",
        "/challenges/catalog",
        "/challenges/create",
        "/challenges/builder",
        "/exam/",
        "/match/",
        "/roles/request/instructor",
        "/roles/request/examiner",
    ],
)
def test_chi_si_e_appena_registrato_entra(app, db_session, url):
    assert _client(app, _utente(db_session)).get(url).status_code == 200


def test_il_menu_gli_mostra_sfide_esercizi_schede_ed_esami(app, db_session):
    pagina = _client(app, _utente(db_session)).get("/challenges/").get_data(True)
    barra = pagina[pagina.index('class="c7-side"') :]
    for href in ('href="/match/', 'href="/challenges/', 'href="/exam/'):
        assert href in barra


def test_un_esercizio_lo_cambia_chi_l_ha_creato_e_l_admin(db_session):
    autore, altro = _utente(db_session), _utente(db_session)
    direttore = _utente(db_session, UserRole.DIRECTOR.value)
    admin = _utente(db_session, UserRole.ADMIN.value)
    esercizio = Challenge(created_by_id=autore.id)

    assert esercizio.modificabile_da(autore)
    assert esercizio.modificabile_da(admin)
    assert not esercizio.modificabile_da(altro)
    assert not esercizio.modificabile_da(direttore)


def test_la_migration_toglie_la_deroga_e_si_puo_rifare(tmp_path):
    db_path = str(tmp_path / "app.db")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "CREATE TABLE user (id INTEGER PRIMARY KEY, username TEXT, "
            "gamification_override BOOLEAN DEFAULT 0 NOT NULL)"
        )
        conn.execute("INSERT INTO user (username) VALUES ('luca')")

    spec = importlib.util.spec_from_file_location("migration", MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.upgrade_sqlite(db_path)
    module.upgrade_sqlite(db_path)

    with sqlite3.connect(db_path) as conn:
        colonne = [riga[1] for riga in conn.execute("PRAGMA table_info(user)")]
        assert colonne == ["id", "username"]
        assert conn.execute("SELECT username FROM user").fetchall() == [("luca",)]
