"""Integration tests for the geo-proximity discovery model (ADR-034).

Covers: the city centroid and the persistence of home_city / venue coordinates.
Who shows up in «Trova un avversario», and in which order, is in
``test_trova_un_avversario.py``.

Entities are created inside a nested app context kept open for the whole test
(the ``_ctx`` autouse fixture) — this gives a fresh scoped session per test and
avoids the Flask-Login DetachedInstanceError seen under parallel execution.
"""

import uuid

import pytest

from models import db, User
from models.user.role_enum import UserRole
from models.location.models import BilliardHall
from models.individual_match.availability_service import AvailabilityService


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    """Keep a fresh app context open for the whole test (db_session resets schema)."""
    with app.app_context():
        yield


def _make_user(role=UserRole.PLAYER, home_city=None):
    uid = str(uuid.uuid4())[:8]
    user = User(
        username=f"u_{uid}",
        email=f"u_{uid}@test.com",
        role=role.value,
        home_city=home_city,
    )
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    return user


def _make_venue(lat=None, lng=None, city=None):
    uid = str(uuid.uuid4())[:8]
    hall = BilliardHall(
        name=f"Sala_{uid}",
        city=city or f"City_{uid}",
        number_of_tables=4,
        is_active=True,
        latitude=lat,
        longitude=lng,
    )
    db.session.add(hall)
    db.session.commit()
    return hall


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True


@pytest.mark.integration
class TestGeoProximity:

    # ---- service: city_centroid_for ----

    def test_city_centroid_for_averages_coords(self):
        city = f"Centro_{uuid.uuid4().hex[:6]}"
        _make_venue(lat=45.0, lng=9.0, city=city)
        _make_venue(lat=47.0, lng=11.0, city=city)
        centroid = AvailabilityService.city_centroid_for(city)
        assert centroid == pytest.approx((46.0, 10.0))

    def test_city_centroid_none_when_no_coords(self):
        city = f"NoCoord_{uuid.uuid4().hex[:6]}"
        _make_venue(lat=None, lng=None, city=city)
        assert AvailabilityService.city_centroid_for(city) is None

    # ---- persistence: home_city + venue coords ----

    def test_profile_edit_saves_home_city(self, client):
        user = _make_user()
        user_id = user.id
        _login(client, user)
        resp = client.post(
            "/player/profile/edit",
            data={
                "username": user.username,
                "email": user.email,
                "phone": "",
                "home_city": "Udine",
            },
        )
        assert resp.status_code in (200, 302)
        assert db.session.get(User, user_id).home_city == "Udine"

    def test_venue_edit_saves_coordinates(self, client):
        admin = _make_user(role=UserRole.ADMIN)
        venue = _make_venue()
        venue_id = venue.id
        _login(client, admin)
        resp = client.post(
            f"/admin/venues/{venue_id}/edit",
            data={
                "name": venue.name,
                "number_of_tables": "4",
                "latitude": "46.0711",
                "longitude": "13.2346",
            },
        )
        assert resp.status_code in (200, 302)
        refreshed = db.session.get(BilliardHall, venue_id)
        assert refreshed.latitude == pytest.approx(46.0711)
        assert refreshed.longitude == pytest.approx(13.2346)
