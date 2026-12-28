"""«Le tue statistiche» dal database alla pagina (ADR-111)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from models.base import db, utc_now
from models.certificazione import Vista
from models.individual_match.match_models import IndividualMatch
from models.match.models import Match
from models.rating.models import MatchRatingHistory, RatingSystem
from models.rating.storia import storia_di
from models.statistiche.domanda import Domanda, Periodo
from models.statistiche.pagina import pagina_panoramica, pagina_partite
from models.status_enum import MatchStatus
from models.training_sheet.models import TrainingSession, TrainingSheet
from models.user.models import User

pytestmark = pytest.mark.integration


def _utente() -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=f"g_{sigla}", email=f"{sigla}@test.com", role="player")
    user.set_password("x")
    db.session.add(user)
    db.session.flush()
    return user


def _sfida(uno, due, punti=(5, 3), *, giorni_fa=0, **campi) -> IndividualMatch:
    quando = utc_now() - timedelta(days=giorni_fa)
    base = dict(
        player1_id=uno.id,
        player2_id=due.id,
        location="Sala",
        scheduled_at=quando,
        ended_at=quando,
        distance=5,
        is_race_to=True,
        player1_score=punti[0],
        player2_score=punti[1],
        winner_id=uno.id if punti[0] > punti[1] else due.id,
        status=MatchStatus.CONFIRMED_BY_BOTH,
        discipline="8_ball",
    )
    base.update(campi)
    sfida = IndividualMatch(**base)
    db.session.add(sfida)
    db.session.flush()
    return sfida


def _elo(partita, *righe, sistema=RatingSystem.ELO_GLOBAL) -> None:
    """Una riga del registro per ogni (giocatore, prima, dopo)."""
    chiave = "match_id" if isinstance(partita, Match) else "individual_match_id"
    for user, prima, dopo in righe:
        db.session.add(
            MatchRatingHistory(
                user_id=user.id,
                rating_system=sistema,
                old_rating=prima,
                new_rating=dopo,
                delta=dopo - prima,
                **{chiave: partita.id},
            )
        )
        db.session.flush()


class TestStoriaDellElo:
    def test_ogni_passo_porta_l_elo_dell_avversario(self, db_session):
        uno, due = _utente(), _utente()
        sfida = _sfida(uno, due)
        _elo(sfida, (uno, 1200, 1210), (due, 1250, 1240))

        (passo,) = storia_di(uno.id, RatingSystem.ELO_GLOBAL)

        assert passo.partita == ("individual", sfida.id)
        assert (passo.prima, passo.dopo, passo.avversario) == (1200, 1210, 1250)
        assert passo.quando == sfida.ended_at

    def test_a_tre_non_c_e_un_avversario_solo(self, db_session):
        uno, due, tre = _utente(), _utente(), _utente()
        partita = Match(
            round_number=1,
            player1_id=uno.id,
            player2_id=due.id,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
            ended_at=utc_now(),
        )
        db.session.add(partita)
        db.session.flush()
        _elo(partita, (uno, 1200, 1210), (due, 1250, 1245), (tre, 1300, 1295))

        (passo,) = storia_di(uno.id, RatingSystem.ELO_GLOBAL)

        assert passo.partita == ("tournament", partita.id)
        assert passo.avversario is None

    def test_partita_e_sfida_con_lo_stesso_id_non_si_mescolano(self, db_session):
        uno, due, tre = _utente(), _utente(), _utente()
        sfida = _sfida(uno, due)
        partita = Match(id=sfida.id, round_number=1, player1_id=uno.id)
        db.session.merge(partita)
        db.session.flush()
        _elo(sfida, (uno, 1200, 1210), (due, 1250, 1240))
        _elo(db.session.get(Match, sfida.id), (uno, 1210, 1220), (tre, 1300, 1290))

        passi = storia_di(uno.id, RatingSystem.ELO_GLOBAL)

        assert [p.avversario for p in passi] == [1250, 1300]

    def test_ogni_pool_ha_la_sua_storia(self, db_session):
        uno, due = _utente(), _utente()
        _elo(_sfida(uno, due), (uno, 1200, 1210), sistema=RatingSystem.ELO_ALL)
        assert storia_di(uno.id, RatingSystem.ELO_GLOBAL) == []


class TestPagina:
    @pytest.fixture
    def giocatori(self, db_session):
        return _utente(), _utente()

    def test_il_periodo_taglia_partite_e_allenamenti(self, app, giocatori):
        uno, due = giocatori
        _sfida(uno, due, giorni_fa=2)
        _sfida(uno, due, giorni_fa=200)
        scheda = TrainingSheet(name="Scheda", owner_id=uno.id)
        db.session.add(scheda)
        db.session.flush()
        for giorni in (1, 100):
            db.session.add(
                TrainingSession(
                    user_id=uno.id,
                    sheet_id=scheda.id,
                    started_at=utc_now() - timedelta(days=giorni),
                )
            )
        db.session.flush()

        with app.test_request_context():
            pagine = {
                periodo: pagina_panoramica(
                    Domanda.di(uno.id, periodo, Vista.CONFERMATE)
                )
                for periodo in Periodo
            }

        def conti(periodo):
            pagina = pagine[periodo]
            return pagina.esiti.giocate, pagina.giorni_di_allenamento

        assert conti(Periodo.TRE_MESI) == (1, 1)
        assert conti(Periodo.DODICI_MESI) == (2, 2)
        assert conti(Periodo.SEMPRE) == (2, 2)
        assert pagine[Periodo.TRE_MESI].anno.giorni == 2

    def test_la_vista_sceglie_le_partite_e_il_pool_dell_elo(self, app, giocatori):
        uno, due = giocatori
        firmata = _sfida(uno, due)
        in_attesa = _sfida(
            uno, due, status=MatchStatus.CLOSED_UNILATERALLY, recorded_by_id=uno.id
        )
        _elo(firmata, (uno, 1200, 1210))
        for sfida, prima, dopo in ((firmata, 1200, 1210), (in_attesa, 1210, 1222)):
            _elo(sfida, (uno, prima, dopo), sistema=RatingSystem.ELO_ALL)

        with app.test_request_context():
            pagine = {
                vista: pagina_panoramica(Domanda.di(uno.id, Periodo.SEMPRE, vista))
                for vista in Vista
            }

        assert pagine[Vista.TORNEI].vuota
        confermate, tutte = pagine[Vista.CONFERMATE], pagine[Vista.TUTTE]
        assert confermate.elo is not None and tutte.elo is not None
        assert (confermate.esiti.giocate, confermate.elo.adesso) == (1, 1210)
        assert (tutte.esiti.giocate, tutte.elo.adesso) == (2, 1222)

    def test_contro_chi_vinci_usa_l_elo_di_quel_giorno(self, app, giocatori):
        uno, due = giocatori
        for n in range(5):
            sfida = _sfida(uno, due, giorni_fa=n)
            _elo(sfida, (uno, 1200, 1200), (due, 1300, 1300))

        with app.test_request_context():
            pagina = pagina_partite(
                Domanda.di(uno.id, Periodo.SEMPRE, Vista.CONFERMATE)
            )

        assert pagina.partite.per_forza is not None
        assert pagina.partite.per_forza.fasce[2].esiti.vinte == 5


class TestRotta:
    @pytest.mark.parametrize("sezione", ["panoramica", "partite", "inventata"])
    def test_senza_partite_si_apre_e_dice_cosa_fare(self, logged_in_client, sezione):
        client, _user = logged_in_client()
        risposta = client.get(f"/player/statistiche?sezione={sezione}")
        assert risposta.status_code == 200
        assert "Ancora niente da raccontare" in risposta.get_data(as_text=True)

    def test_parametri_sconosciuti_valgono_i_predefiniti(self, logged_in_client):
        client, _user = logged_in_client()
        risposta = client.get("/player/statistiche?periodo=boh&vista=boh")
        assert risposta.status_code == 200

    @pytest.mark.parametrize("sezione", ["panoramica", "partite"])
    def test_con_le_partite_mostra_i_grafici(self, logged_in_client, sezione):
        client, user = logged_in_client()
        altro = _utente()
        for n in range(6):
            sfida = _sfida(
                user, altro, (5, 4) if n % 2 else (2, 5), giorni_fa=(5 - n) * 20
            )
            _elo(sfida, (user, 1200 + n, 1201 + n), (altro, 1260, 1259))
        db.session.commit()

        pagina = client.get(f"/player/statistiche?sezione={sezione}").get_data(
            as_text=True
        )

        attesi = {
            "panoramica": ["c7-linea__tratto", "c7-anno", "Cosa dicono i numeri"],
            "partite": ["c7-sciame", "c7-filo", "c7-bilia--8", 'data-esiti="3 3 0"'],
        }
        for pezzo in attesi[sezione]:
            assert pezzo in pagina, pezzo

    def test_chi_non_e_entrato_va_al_login(self, app):
        risposta = app.test_client().get("/player/statistiche")
        assert risposta.status_code == 302
        assert "login" in risposta.location

    def test_il_profilo_porta_alle_statistiche(self, logged_in_client):
        client, _user = logged_in_client()
        pagina = client.get("/player/profile").get_data(as_text=True)
        assert 'href="/player/statistiche"' in pagina
