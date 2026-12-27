"""Chi arriva dove, nelle route dell'esame (Fase 5).

Un esame lo sostiene chiunque sia registrato (ADR-105); **somministrarlo**
chiede il ruolo di esaminatore.

⚠️ Si autentica con una POST vera a ``/auth/login``, non falsificando la
sessione: dopo una fixture che passa da un servizio ``@transactional``, una
sessione scritta a mano non viene riconosciuta e la route risponde con un
redirect al login. È lo stesso approccio di ``test_role_request_flow.py``.
"""

from __future__ import annotations

import uuid

import pytest

from models.base import db
from models.exam.models import Exam
from models.user.models import User
from models.user.role_enum import GrantableRole, UserRole
from models.user.role_grant_service import RoleGrantService

PASSWORD = "prova123"


def _make_user(role: str = UserRole.PLAYER.value, **kwargs) -> User:
    user = User(
        username=f"u_{uuid.uuid4().hex[:8]}",
        email=f"{uuid.uuid4().hex[:8]}@example.com",
        role=role,
        onboarding_completed=True,
        **kwargs,
    )
    user.set_password(PASSWORD)
    db.session.add(user)
    db.session.commit()
    return user


def _client_for(app, username: str):
    """Un client fresco, autenticato con una POST vera al login."""
    db.session.commit()

    client = app.test_client()
    client.post(
        "/auth/login",
        data={"username": username, "password": PASSWORD},
        follow_redirects=True,
    )
    return client


@pytest.fixture
def examiner(db_session) -> User:
    """Ha il ruolo."""
    admin = _make_user(role=UserRole.ADMIN.value)
    user = _make_user()
    RoleGrantService.grant(user.id, GrantableRole.EXAMINER, granted_by=admin)
    db.session.commit()
    return user


@pytest.fixture
def exam(db_session, examiner) -> Exam:
    exam = Exam(
        name=f"Esame {uuid.uuid4().hex[:6]}",
        description="",
        examiner_id=examiner.id,
        is_active=True,
    )
    db.session.add(exam)
    db.session.commit()
    return exam


class TestChiArrivaDove:
    def test_chi_si_e_appena_registrato_vede_il_catalogo(self, app, db_session):
        """Nessuna soglia di esercizi da raggiungere prima (ADR-105)."""
        client = _client_for(app, _make_user().username)
        assert client.get("/exam/").status_code == 200

    def test_e_sostiene_un_esame(self, app, db_session, exam):
        client = _client_for(app, _make_user().username)
        assert client.post(f"/exam/{exam.id}/practice").status_code != 403

    def test_un_esaminatore_raggiunge_la_sua_gestione(self, app, db_session, examiner):
        client = _client_for(app, examiner.username)
        assert client.get("/exam/manage").status_code == 200

    def test_senza_il_ruolo_gli_esami_non_si_gestiscono(self, app, db_session):
        client = _client_for(app, _make_user().username)
        assert client.get("/exam/manage").status_code == 403


class TestTheDebugSelfGrant:
    def test_it_grants_the_role_in_debug_mode(self, app, db_session):
        """US-D1: lo sviluppatore si concede il ruolo senza costruire una catena."""
        user = _make_user()
        user_id = user.id
        client = _client_for(app, user.username)

        app.config["DEBUG_MODE"] = True
        try:
            response = client.post("/roles/debug/self-grant/examiner")
        finally:
            app.config["DEBUG_MODE"] = False

        assert response.status_code in (302, 200)
        assert db.session.get(User, user_id).is_examiner is True

    def test_it_does_not_exist_outside_debug_mode(self, app, db_session):
        """404, non 403: in produzione l'endpoint non deve nemmeno esistere."""
        user = _make_user()
        user_id = user.id
        client = _client_for(app, user.username)

        app.config["DEBUG_MODE"] = False
        response = client.post("/roles/debug/self-grant/examiner")

        assert response.status_code == 404
        assert db.session.get(User, user_id).is_examiner is False

    def test_the_grant_is_a_normal_one(self, app, db_session):
        """Revocabile e visibile nell'audit: una scorciatoia, non un privilegio."""
        from models.user.role_grant import RoleGrant

        user = _make_user()
        user_id = user.id
        client = _client_for(app, user.username)

        app.config["DEBUG_MODE"] = True
        try:
            client.post("/roles/debug/self-grant/examiner")
        finally:
            app.config["DEBUG_MODE"] = False

        grant = RoleGrant.query.filter_by(user_id=user_id).first()
        assert grant is not None
        assert grant.revoked_at is None
        assert "debug" in (grant.notes or "")


class TestTheDebugRedirectIsNotAnOpenDoor:
    def test_an_external_next_is_refused(self, app, db_session):
        """``next`` arriva da un form: grezzo sarebbe un open redirect."""
        user = _make_user()
        client = _client_for(app, user.username)

        app.config["DEBUG_MODE"] = True
        try:
            response = client.post(
                "/roles/debug/self-grant/examiner",
                data={"next": "https://evil.example.com/phish"},
            )
        finally:
            app.config["DEBUG_MODE"] = False

        assert "evil.example.com" not in response.headers.get("Location", "")

    def test_an_internal_next_is_honoured(self, app, db_session):
        user = _make_user()
        client = _client_for(app, user.username)

        app.config["DEBUG_MODE"] = True
        try:
            response = client.post(
                "/roles/debug/self-grant/examiner",
                data={"next": "/exam/"},
            )
        finally:
            app.config["DEBUG_MODE"] = False

        assert response.headers.get("Location", "").endswith("/exam/")


class TestTheRoleRedirectsAreNotOpenDoors:
    """``next`` da form, passato a ``redirect()``: va sanificato ovunque.

    Il self-grant di debug è stato corretto durante la review della Fase 5;
    ``grant_role`` e ``revoke_role`` avevano lo stesso schema dalla Fase 1.
    """

    def _admin_client(self, app):
        admin = _make_user(role=UserRole.ADMIN.value)
        target = _make_user()
        return _client_for(app, admin.username), target.id

    def test_granting_refuses_an_external_next(self, app, db_session):
        client, target_id = self._admin_client(app)
        response = client.post(
            f"/roles/grant/examiner/{target_id}",
            data={"next": "https://evil.example.com/phish"},
        )
        assert "evil.example.com" not in response.headers.get("Location", "")

    def test_revoking_refuses_an_external_next(self, app, db_session):
        client, target_id = self._admin_client(app)
        client.post(f"/roles/grant/examiner/{target_id}")
        response = client.post(
            f"/roles/revoke/examiner/{target_id}",
            data={"next": "//evil.example.com/phish"},
        )
        assert "evil.example.com" not in response.headers.get("Location", "")

    def test_an_internal_next_is_still_honoured(self, app, db_session):
        client, target_id = self._admin_client(app)
        response = client.post(
            f"/roles/grant/examiner/{target_id}", data={"next": "/exam/"}
        )
        assert response.headers.get("Location", "").endswith("/exam/")
