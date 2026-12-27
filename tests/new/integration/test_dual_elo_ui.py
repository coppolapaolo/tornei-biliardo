"""Workstream B (UI) — supporto dati del dual ELO.

- `User.elo_global_rating` legge il pool ELO_GLOBAL;
- la classifica ELO globale è ordinata sul pool globale (display-only).
"""

from datetime import timedelta

from models.individual_match.models import IndividualMatch
from models.rating.models import PlayerRating, RatingSystem
from models.status_enum import MatchStatus
from models.base import utc_now


def test_user_elo_global_rating_property(app, db_session, isolated_players):
    user = isolated_players[0]
    assert user.elo_global_rating is None  # nessun match ancora

    db_session.add(
        PlayerRating(
            user_id=user.id,
            rating_system=RatingSystem.ELO_GLOBAL,
            rating_value=1333,
            robustness=1,
        )
    )
    db_session.commit()
    db_session.refresh(user)
    assert user.elo_global_rating == 1333


def test_global_leaderboard_ranks_by_global_pool(app, db_session, isolated_players):
    a, b = isolated_players[:2]
    # casual: a batte b → a sale, b scende nel pool globale
    m = IndividualMatch(
        player1_id=a.id,
        player2_id=b.id,
        location="Hall",
        scheduled_at=utc_now() + timedelta(hours=1),
        status=MatchStatus.IN_PROGRESS,
        distance=5,
        is_race_to=True,
        player1_score=5,
        player2_score=2,
    )
    db_session.add(m)
    db_session.commit()
    m.confirm_result(a.id)
    m.confirm_result(b.id)
    db_session.commit()

    globali = PlayerRating.query.filter_by(rating_system=RatingSystem.ELO_GLOBAL)
    valori = {r.user_id: r.rating_value for r in globali}
    assert set(valori) == {a.id, b.id}
    assert valori[a.id] > valori[b.id]

    # Il pool competitivo NON ha entry (il casual non lo alimenta)
    assert PlayerRating.query.filter_by(rating_system=RatingSystem.ELO).count() == 0
