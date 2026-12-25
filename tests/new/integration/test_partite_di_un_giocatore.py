"""Storico, CSV e archivio danno la stessa risposta: quante partite ho giocato.

Fino al 2026-12-24 ogni lettore interrogava le tabelle per conto suo, e lo
stesso giocatore risultava aver giocato 8 partite nello storico e 5 nei due
export (ADR-096). Il giocatore di questi test ha una partita di ogni specie:
quelle che un lettore scritto a mano dimentica sono a set, a tre, il pareggio,
la sfida e il turno di riposo.
"""

from __future__ import annotations

import csv
import io
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import event

from models import db, Gara, Match
from models.base import utc_now
from models.certificazione import Vista
from models.individual_match.match_models import IndividualMatch, IndividualSet
from models.match.models import TrioMatch, TrioRack
from models.match.set_models import Set
from models.partite.conteggio import Esiti, serie_di_vittorie, statistiche
from models.partite.filtri import HistoryFilters
from models.partite.lettura import (
    avversari_di,
    esiti_delle_sfide_di,
    esiti_di,
    partite_di,
    ultime_partite_di,
)
from models.player.history_service import PlayerHistoryService
from models.status_enum import Discipline, MatchStatus
from models.user.models import User

pytestmark = pytest.mark.integration

CHIUSA = MatchStatus.CLOSED_UNILATERALLY
CONFERMATA = MatchStatus.CONFIRMED_BY_BOTH


def _utente(nome: str) -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=f"{nome}_{sigla}", email=f"{sigla}@test.com", role="player")
    user.set_password("x")
    db.session.add(user)
    db.session.flush()
    return user


def _di_gara(gara, uno, due, punti, vincitore, status=CHIUSA, **campi) -> Match:
    match = Match(
        gara_id=gara.id if gara else None,
        round_number=1,
        player1_id=uno.id,
        player2_id=due.id if due else None,
        player1_score=punti[0],
        player2_score=punti[1],
        winner_id=vincitore.id if vincitore else None,
        status=status.value,
        ended_at=utc_now(),
        **campi,
    )
    db.session.add(match)
    db.session.flush()
    return match


def _sfida(
    uno,
    due,
    punti,
    vincitore,
    status=CONFERMATA,
    location="Sala delle sfide",
    **campi,
) -> IndividualMatch:
    sfida = IndividualMatch(
        player1_id=uno.id,
        player2_id=due.id,
        location=location,
        scheduled_at=utc_now(),
        ended_at=utc_now() if MatchStatus.is_finished(status.value) else None,
        distance=5,
        is_race_to=True,
        player1_score=punti[0],
        player2_score=punti[1],
        winner_id=vincitore.id if vincitore else None,
        status=status,
        **campi,
    )
    db.session.add(sfida)
    db.session.flush()
    return sfida


def _trio_perso_dal_terzo(gara, uno, due, terzo) -> None:
    """Finisce 2-1-1. Il terzo non compare su ``match``, solo su ``trio_match``."""
    match = _di_gara(gara, uno, due, (0, 0), uno, is_trio=True)
    trio = TrioMatch(
        match_id=match.id, player1_id=uno.id, player2_id=due.id, player3_id=terzo.id
    )
    db.session.add(trio)
    db.session.flush()
    incontri = [(uno, due, terzo), (uno, terzo, due), (due, terzo, uno)]
    incontri.append((terzo, uno, due))
    for numero, (vince, perde, aspetta) in enumerate(incontri, start=1):
        db.session.add(
            TrioRack(
                trio_match_id=trio.id,
                rack_number=numero,
                winner_id=vince.id,
                player1_id=vince.id,
                player2_id=perde.id,
                waiting_player_id=aspetta.id,
            )
        )


@pytest.fixture
def scenario(logged_in_client):
    """8 partite giocate (5 di gara, 3 sfide), una X e una sfida in attesa."""
    client, io_ = logged_in_client(role="player", username_prefix="io")
    anna, bruno, carla = _utente("anna"), _utente("bruno"), _utente("carla")
    gara = Gara(
        name="Tappa",
        number=1,
        date=date(2026, 3, 10),
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
        location="Sala della gara",
    )
    db.session.add(gara)
    db.session.flush()

    _di_gara(gara, io_, anna, (5, 2), io_)
    _di_gara(gara, bruno, io_, (3, 5), io_, CONFERMATA)
    a_set = _di_gara(gara, io_, anna, (2, 0), io_, is_multi_set=True, match_distance=2)
    for numero in (1, 2):
        db.session.add(
            Set(
                match_id=a_set.id,
                set_number=numero,
                distance=5,
                player1_racks=5,
                player2_racks=4,
                status=CHIUSA.value,
            )
        )
    _di_gara(gara, io_, anna, (3, 3), None)
    _trio_perso_dal_terzo(gara, anna, bruno, io_)
    _di_gara(gara, io_, None, (5, 0), io_, is_bye=True)

    _sfida(io_, carla, (5, 1), io_)
    _sfida(carla, io_, (5, 1), carla)
    _sfida(io_, carla, (3, 3), None)
    _sfida(io_, carla, (5, 0), None, MatchStatus.IN_PROGRESS, player1_confirmed=True)
    db.session.commit()
    return client, io_, (anna, bruno, carla)


def _csv(client, user) -> list:
    response = client.get(f"/player/profile/{user.id}/export/csv")
    assert response.status_code == 200
    return list(csv.DictReader(io.StringIO(response.get_data(as_text=True))))


def test_lo_storico_conta_ogni_partita_e_i_triangoli_veri(scenario):
    _client, io_, _altri = scenario

    _pagina, stats = PlayerHistoryService.get_unified_match_history(
        io_.id, HistoryFilters()
    )

    assert stats.total_matches == 8
    assert (stats.won_matches, stats.lost_matches, stats.tied_matches) == (4, 2, 2)
    # 5+5+10+3+1 in gara, 5+1+3 nelle sfide: la partita a set vale 10-8, non
    # 2-0, e nel trio a distanza 5 si giocano 4 triangoli a testa.
    assert (stats.total_racks_won, stats.total_racks_lost) == (33, 28)


def test_anche_una_sfida_a_set_conta_i_triangoli(db_session):
    uno, due = _utente("uno"), _utente("due")
    sfida = _sfida(uno, due, (1, 0), uno, is_multi_set=True, match_distance=1)
    db_session.add(
        IndividualSet(
            match_id=sfida.id,
            set_number=1,
            distance=5,
            player1_racks=5,
            player2_racks=4,
        )
    )
    db_session.commit()

    stats = statistiche(partite_di(due.id))

    assert (stats.total_racks_won, stats.total_racks_lost) == (4, 5)


@pytest.mark.parametrize(
    "punti, triangoli",
    [
        pytest.param((4, 3), (2, 3), id="giocata"),
        # Persa a tavolino prima di cominciare: il vantaggio non è entrato.
        pytest.param((5, 0), (5, 0), id="a-tavolino"),
    ],
)
def test_il_vantaggio_di_partenza_non_e_un_triangolo_vinto(
    db_session, punti, triangoli
):
    """Chi parte da +2 vince 4-3 avendo vinto due triangoli su cinque (ADR-095)."""
    uno, due = _utente("uno"), _utente("due")
    regole = {"match_distance": 5, "is_race_to": False, "player1_handicap": 2}
    _di_gara(None, uno, due, punti, uno, **regole)
    db_session.commit()

    (di_uno,), (di_due,) = partite_di(uno.id), partite_di(due.id)

    assert (di_uno.my_score, di_uno.opponent_score) == punti
    assert (di_uno.racks_won, di_uno.racks_lost) == triangoli
    assert (di_due.racks_lost, di_due.racks_won) == triangoli


def test_il_csv_ha_le_partite_dello_storico_piu_quelle_in_attesa(scenario):
    client, io_, _altri = scenario

    righe = _csv(client, io_)

    assert len(righe) == len(partite_di(io_.id, vista=Vista.TUTTE)) == 9
    per_livello = [r["certificazione"] for r in righe]
    assert per_livello.count("torneo") == 5
    assert per_livello.count("confermata") == 3
    assert per_livello.count("in_attesa") == 1
    # Il pareggio non è una sconfitta.
    assert [r["risultato"] for r in righe if r["punteggio"] == "3-3"] == ["Tie", "Tie"]


def test_il_csv_si_scarica_anche_se_una_partita_ha_perso_la_gara(logged_in_client):
    client, io_ = logged_in_client(role="player", username_prefix="orfano")
    _di_gara(None, io_, _utente("avv"), (5, 2), io_)
    db.session.commit()

    (riga,) = _csv(client, io_)

    assert (riga["competizione"], riga["risultato"]) == ("", "Win")


def test_l_archivio_contiene_ogni_riga_anche_non_conclusa(scenario):
    from routes.player.exports import _collect_user_data

    _client, io_, (_anna, _bruno, carla) = scenario
    _sfida(io_, carla, (0, 0), None, MatchStatus.SCHEDULED)
    db.session.commit()

    dati = _collect_user_data(io_.id)

    assert len(dati["matches"]) == 6  # anche la X e la partita a tre
    assert [m["result"] for m in dati["matches"]].count("tie") == 1
    sfide = dati["individual_matches"]
    assert sorted(s["result"] for s in sfide) == [
        "loss",
        "pending",
        "pending",
        "tie",
        "win",
    ]
    assert {s["opponent"] for s in sfide} == {carla.username}


def test_i_filtri_offrono_avversari_e_sale_delle_sfide(scenario):
    _client, io_, altri = scenario

    opzioni = PlayerHistoryService.get_filter_options(io_.id)

    assert {u.id for u in opzioni["opponents"]} == {u.id for u in altri}
    assert opzioni["venues"] == ["Sala della gara", "Sala delle sfide"]


def test_gli_avversari_offerti_sono_quelli_delle_partite(scenario):
    """Due letture diverse, una sola regola: id in SQL e voci in memoria."""
    _client, io_, _altri = scenario

    for vista in Vista:
        dalle_voci = {
            i for v in partite_di(io_.id, vista=vista) for i in v.opponent_ids
        }
        assert avversari_di(io_.id, vista) == dalle_voci


def test_il_conto_del_database_e_quello_delle_voci(scenario):
    """`esiti_di` conta senza leggere le partite: la regola resta una sola."""
    _client, io_, (_anna, _bruno, carla) = scenario

    for giocatore in (io_, carla):
        for vista in Vista:
            stats = statistiche(partite_di(giocatore.id, vista=vista))
            assert esiti_di(giocatore.id, vista) == Esiti(
                stats.won_matches, stats.lost_matches, stats.tied_matches
            )
    assert esiti_delle_sfide_di(io_.id) == Esiti(vinte=1, perse=1, pari=1)


def test_sblocchi_e_badge_contano_le_partite_dello_storico(scenario):
    """Partite di gara e sfide confermate, mai la X (SPECIFICHE.md)."""
    from models.gamification.achievement_metrics import AchievementMetrics
    from models.kpi.user_metrics import UserMetricService

    _client, io_, _altri = scenario

    def _sblocco(metrica):
        return UserMetricService.get_metric(io_.id, metrica)

    assert _sblocco("total_matches") == 8
    assert _sblocco("individual_matches_played") == 3
    assert _sblocco("distinct_opponents") == 3
    assert AchievementMetrics.current_value(io_.id, "match_wins", {}) == 4
    assert AchievementMetrics.current_value(io_.id, "unique_opponents", {}) == 3


def test_missioni_ricalcolate_come_dal_vivo(scenario):
    """Sei partite con un vincitore: le due pari non registrano attività."""
    from models.gamification.recalc_service import (
        GamificationRecalcService as Ricalcolo,
    )

    _client, io_, _altri = scenario
    ieri, domani = utc_now() - timedelta(days=1), utc_now() + timedelta(days=1)

    def _conta(attivita, inizio, fine):
        return Ricalcolo._count_activity(io_.id, attivita, inizio, fine)

    assert _conta("matches_played", ieri, domani) == 6
    assert _conta("matches_won", ieri, domani) == 4
    assert _conta("matches_played", domani, domani + timedelta(days=7)) == 0
    assert len(Ricalcolo._match_activity_dates(io_.id)) == 6


def test_la_serie_di_vittorie_segue_l_ordine_di_fine(db_session):
    """Tre vittorie di fila fra gara e sfide; il pareggio interrompe."""
    uno, due = _utente("uno"), _utente("due")
    inizio = utc_now()
    esiti = [("gara", uno), ("sfida", uno), ("gara", None), ("sfida", uno)]
    esiti += [("gara", uno), ("sfida", uno), ("gara", due)]
    # Scritte al contrario: a contare è quando sono finite, non l'id.
    for minuti, (dove, vincitore) in reversed(list(enumerate(esiti))):
        punti = {uno: (5, 2), due: (2, 5), None: (3, 3)}[vincitore]
        crea = _di_gara if dove == "gara" else _sfida
        partita = crea(*((None,) if dove == "gara" else ()), uno, due, punti, vincitore)
        partita.ended_at = inizio + timedelta(minutes=minuti)
    db_session.commit()

    assert serie_di_vittorie(partite_di(uno.id)) == 3


def test_il_ricalcolo_non_toglie_un_badge_gia_preso(scenario):
    """Con la regola nuova chi aveva un badge lo tiene, anche sotto soglia."""
    from models.gamification.achievement_seeds import seed_achievements
    from models.gamification.models import Achievement, UserAchievement
    from models.gamification.recalc_service import GamificationRecalcService

    _client, io_, _altri = scenario
    seed_achievements(db.session)
    veterano = Achievement.query.filter_by(slug="veteran_player").one()
    db.session.add(
        UserAchievement(
            user_id=io_.id,
            achievement_id=veterano.id,
            is_unlocked=True,
            unlocked_at=utc_now(),
        )
    )
    db.session.commit()

    GamificationRecalcService.rebuild_for_user(io_.id)

    preso = UserAchievement.query.filter_by(
        user_id=io_.id, achievement_id=veterano.id
    ).one()
    assert preso.is_unlocked


def test_le_query_non_crescono_con_le_partite(db_session):
    uno, due = _utente("uno"), _utente("due")

    def _query_per_leggere() -> int:
        db_session.commit()
        db_session.expunge_all()
        contate = []

        def _conta(*_args):
            contate.append(1)

        event.listen(db.engine, "before_cursor_execute", _conta)
        try:
            partite_di(id_uno)
        finally:
            event.remove(db.engine, "before_cursor_execute", _conta)
        return len(contate)

    id_uno = uno.id
    _di_gara(None, uno, due, (5, 2), uno)
    _sfida(uno, due, (5, 2), uno)
    con_due = _query_per_leggere()

    uno, due = db_session.get(User, id_uno), _utente("tre")
    for _ in range(10):
        _di_gara(None, uno, due, (5, 2), uno)
        _sfida(uno, due, (5, 2), uno)

    assert _query_per_leggere() == con_due


def test_l_elenco_dell_admin_conta_come_il_lettore(scenario):
    """Una query per tutti, gli stessi numeri: anche nei casi per giocatore."""
    from models.giudizio.models import GiudizioGara
    from models.player.stats_service import PlayerStatsService

    _client, io_, altri = scenario
    anna, bruno, _carla = altri
    # Anna dice «non ho giocato» su una gara che attende la garanzia: la
    # partita sparisce dai suoi conti e resta in quelli di Bruno (ADR-093).
    contestata = Gara(
        name="Contestata",
        number=1,
        date=date(2026, 4, 1),
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
        attende_garanzia=True,
    )
    db.session.add(contestata)
    db.session.flush()
    _di_gara(contestata, anna, bruno, (5, 1), anna)
    db.session.add(
        GiudizioGara(gara_id=contestata.id, user_id=anna.id, non_giocata=True)
    )
    db.session.commit()

    elenco = {
        riga[0].id: (riga.total_matches, riga.won_matches)
        for riga in PlayerStatsService.get_users_with_stats()
    }

    for giocatore in (io_, *altri):
        esiti = esiti_di(giocatore.id)
        assert elenco[giocatore.id] == (esiti.giocate, esiti.vinte)
    assert elenco[io_.id] == (8, 4)


def test_la_scheda_dell_admin_mostra_sfide_e_pareggi(scenario, logged_in_client):
    _client, io_, (_anna, _bruno, carla) = scenario
    client, _admin = logged_in_client(role="admin", username_prefix="capo")

    risposta = client.get(f"/admin/user/{io_.id}")

    assert risposta.status_code == 200
    pagina = risposta.get_data(as_text=True)
    assert carla.username in pagina
    assert pagina.count("fa-equals") == 2
    assert "X a tavolino" not in pagina


def test_la_sala_conta_solo_le_sfide_confermate(db_session):
    """Trovate dal collegamento o, se manca, dal nome: mai due volte."""
    from models.location.models import BilliardHall
    from models.location.services import LocationService

    uno, due = _utente("uno"), _utente("due")
    sala, altra = (
        BilliardHall(name=nome, address="Via 1", city="Udine")
        for nome in ("Sala Uno", "Sala Due")
    )
    db_session.add_all([sala, altra])
    db_session.flush()
    _sfida(uno, due, (5, 1), uno, location="Sala Uno")
    _sfida(uno, due, (5, 1), uno, location="Sala Uno", billiard_hall_id=sala.id)
    _sfida(uno, due, (5, 1), uno, location="Sala Uno", billiard_hall_id=altra.id)
    _sfida(uno, due, (0, 0), None, MatchStatus.CANCELLED, location="Sala Uno")
    db_session.commit()

    conti = LocationService.get_location_statistics([sala, altra])

    assert conti[sala.id]["total_matches_played"] == 2
    assert conti[altra.id]["total_matches_played"] == 1


def test_la_home_conta_ogni_partita_anche_a_tre(scenario):
    from models.dashboard.activity_feedback import _match_activities, activities_since

    _client, io_, _altri = scenario
    tessere = _match_activities(io_.id)

    assert len(tessere) == 8
    esiti = [t.outcome for t in tessere]
    assert (esiti.count("win"), esiti.count("loss"), esiti.count("draw")) == (4, 2, 2)
    # Nella partita a tre non c'è un avversario solo: si scrivono i suoi
    # triangoli, che sono uno.
    assert [t.text for t in tessere if "–" not in t.text] == ["1"]
    assert activities_since(io_.id, utc_now() - timedelta(days=1)) == 8
    assert activities_since(io_.id, utc_now() + timedelta(days=1)) == 0


def test_chi_ha_giocato_solo_a_tre_non_e_appena_iscritto(scenario):
    from models.dashboard.activity_feedback import has_any_activity

    _client, _io, (anna, bruno, _carla) = scenario
    terzo = _utente("terzo")
    db.session.commit()
    assert not has_any_activity(terzo.id)

    _trio_perso_dal_terzo(Gara.query.filter_by(name="Tappa").one(), anna, bruno, terzo)
    db.session.commit()

    assert has_any_activity(terzo.id)


def test_le_ultime_partite_sono_le_prime_dello_storico_per_ora_di_fine(scenario):
    _client, io_, _altri = scenario
    tutte = sorted(partite_di(io_.id), key=lambda v: v.ended_at, reverse=True)

    ultime = ultime_partite_di(io_.id, 3)

    assert [v.ended_at for v in ultime] == [v.ended_at for v in tutte[:3]]
    assert len(ultime_partite_di(io_.id, 50)) == 8


def test_le_ultime_partite_non_costano_di_piu_a_chi_ha_giocato_molto(scenario):
    _client, io_, (anna, *_resto) = scenario

    def _query():
        db.session.expire_all()
        utente = io_.id
        quante = []
        evento = (db.engine, "before_cursor_execute", lambda *a: quante.append(1))
        event.listen(*evento)
        try:
            ultime_partite_di(utente, 5)
        finally:
            event.remove(*evento)
        return len(quante)

    prima = _query()
    for _ in range(12):
        _sfida(io_, anna, (5, 2), io_)
    db.session.commit()

    assert _query() <= prima


def test_le_statistiche_delle_sfide_contano_triangoli_e_non_set(db_session):
    from models.individual_match.statistics_service import (
        IndividualMatchStatisticsService as Servizio,
    )

    uno, due = _utente("uno"), _utente("due")
    inizio = utc_now() - timedelta(hours=5)
    sfide = [
        _sfida(uno, due, (3, 3), None),
        _sfida(uno, due, (5, 1), uno),
        _sfida(uno, due, (1, 0), uno, is_multi_set=True, match_distance=1),
    ]
    for ora, sfida in enumerate(sfide):
        sfida.ended_at = inizio + timedelta(hours=ora)
    db_session.add(
        IndividualSet(
            match_id=sfide[-1].id,
            set_number=1,
            distance=5,
            player1_racks=5,
            player2_racks=4,
        )
    )
    db_session.commit()

    stats = Servizio.get_user_statistics(uno.id)

    assert (stats["won_matches"], stats["tied_matches"]) == (2, 1)
    assert stats["total_racks_won"] == 13
    assert stats["rack_win_percentage"] == pytest.approx(13 / 21 * 100)
    assert stats["recent_matches"] == ["tie", "won", "won"]
    assert (stats["current_streak"], stats["current_streak_type"]) == (2, "win")
    assert Servizio.get_frequent_opponents(uno.id) == [due]


def test_l_avversario_non_registrato_resta_fra_i_suggeriti(db_session):
    """La sfida registrata da uno solo è in attesa, ma si rigioca con lui."""
    from models.individual_match.statistics_service import (
        IndividualMatchStatisticsService as Servizio,
    )

    uno, ospite = _utente("uno"), _utente("ospite")
    _sfida(uno, ospite, (5, 1), uno, CHIUSA, recorded_by_id=uno.id)
    db_session.commit()

    assert Servizio.get_user_statistics(uno.id)["total_matches"] == 0
    assert Servizio.get_frequent_opponents(uno.id) == [ospite]
