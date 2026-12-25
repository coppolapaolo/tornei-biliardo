"""La scheda utente dell'admin regge le partite rimaste senza gara.

Incidente GlitchTip TORNEI-BILIARDO-5G (2026-07-04, `GET /admin/user/46`): la
tabella leggeva `match.gara.campionato.name`, e `match.gara` è `None` quando la
gara è stata cancellata (soft delete, o `gara_id` a NULL per l'ON DELETE).

Fino al 2026-12-25 quelle partite si nascondevano. Ora la tabella riceve le
voci di `models/partite` (ADR-096), che una partita sciolta la sanno dire: resta
giocata, e la scheda la mostra come lo storico.
"""

from datetime import date

import pytest

from models.base import utc_now
from models.campionato.models import Campionato
from models.competition.models import Gara
from models.match.models import Match
from models.status_enum import GaraStatus, MatchStatus
from models.player.stats_service import PlayerStatsService


def _make_gara(db_session, director_id, campionato_id=None, number=1):
    gara = Gara(
        name=f"Gara orfana {number}",
        number=number,
        date=date.today(),
        distance=5,
        discipline="9_ball",
        matchmaking_strategy="random",
        status=GaraStatus.PLAYING.value,
        is_race_to=True,
        director_id=director_id,
        campionato_id=campionato_id,
    )
    db_session.add(gara)
    db_session.flush()
    return gara


def _make_completed_match(db_session, gara_id, p1, p2):
    match = Match(
        gara_id=gara_id,
        round_number=1,
        player1_id=p1,
        player2_id=p2,
        player1_score=5,
        player2_score=3,
        winner_id=p1,
        status=MatchStatus.CLOSED_UNILATERALLY.value,
        updated_at=utc_now(),
    )
    db_session.add(match)
    db_session.flush()
    return match


def _pagina(client, user):
    risposta = client.get(f"/admin/user/{user.id}")
    assert risposta.status_code == 200
    return risposta.get_data(as_text=True)


@pytest.mark.parametrize("come", ["cancellata", "staccata"])
def test_la_partita_senza_gara_resta_nella_scheda(
    logged_in_client, db_session, isolated_director_user, isolated_players, come
):
    client, _admin = logged_in_client(role="admin", username_prefix="capo")
    p1, p2 = isolated_players[:2]
    gara = _make_gara(db_session, isolated_director_user.id)
    match = _make_completed_match(db_session, gara.id, p1.id, p2.id)
    if come == "cancellata":
        gara.deleted_at = utc_now()
    else:
        match.gara_id = None
    db_session.commit()

    (voce,) = PlayerStatsService.get_user_matches(p1.id)
    assert voce.competition is None
    pagina = _pagina(client, p1)
    assert "fa-trophy" in pagina
    assert p2.username in pagina


def test_la_scheda_nomina_il_campionato(
    logged_in_client, db_session, isolated_director_user, isolated_players
):
    client, _admin = logged_in_client(role="admin", username_prefix="capo")
    p1, p2 = isolated_players[:2]
    campionato = Campionato(name="Campionato Regge", planned_gare_count=1)
    db_session.add(campionato)
    db_session.flush()
    gara = _make_gara(
        db_session, isolated_director_user.id, campionato_id=campionato.id
    )
    _make_completed_match(db_session, gara.id, p1.id, p2.id)
    db_session.commit()

    assert "Campionato Regge" in _pagina(client, p1)
