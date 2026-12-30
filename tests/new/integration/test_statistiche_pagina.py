"""«Le tue statistiche» dal database alla pagina (ADR-111)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta

import pytest

from models.base import db, utc_now
from models.certificazione import Vista
from models.challenge.models import Challenge, ChallengeAttempt
from models.challenge.profile_service import ChallengeProfileService
from models.challenge.vocabulary import Abilita, CategoryAxis
from models.classification.models import GaraClassification, RoundClassification
from models.competition.models import Gara, Inscription
from models.dashboard.gara_cards import is_conclusa
from models.giudizio.models import GiudizioGara
from models.individual_match.match_models import IndividualMatch
from models.match.models import Match
from models.rating.models import MatchRatingHistory, RatingSystem
from models.rating.storia import storia_di
from models.statistiche.domanda import Domanda, Periodo
from models.statistiche.gare_dirette import ha_diretto
from models.statistiche.pagina import (
    pagina_allenamento,
    pagina_direzioni,
    pagina_gare,
    pagina_panoramica,
    pagina_partite,
)
from models.status_enum import Discipline, GaraStatus, MatchStatus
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


def _gara(*ordine, stato=GaraStatus.COMPLETED, mostrate=None, **campi) -> Gara:
    """Una gara di un turno, con i primi due dell'ordine che l'hanno giocata."""
    base = dict(
        number=1,
        name=f"Gara {uuid.uuid4().hex[:6]}",
        date=date.today(),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        rounds_count=1,
        current_round=1,
        status=stato.value,
    )
    gara = Gara(**{**base, **campi})
    db.session.add(gara)
    db.session.flush()
    db.session.add(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=ordine[0].id,
            player2_id=ordine[1].id,
            player1_score=5,
            player2_score=2,
            winner_id=ordine[0].id,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
            ended_at=utc_now(),
        )
    )
    for posto, giocatore in enumerate(ordine, 1):
        db.session.add(
            RoundClassification(
                gara_id=gara.id, round_number=1, user_id=giocatore.id, position=posto
            )
        )
        if stato is GaraStatus.COMPLETED:
            db.session.add(
                GaraClassification(
                    gara_id=gara.id,
                    user_id=giocatore.id,
                    position=posto,
                    shown_position=(mostrate or {}).get(posto),
                )
            )
    db.session.flush()
    return gara


class TestGare:
    def _arrivi(self, app, user, vista=Vista.CONFERMATE):
        with app.test_request_context():
            pagina = pagina_gare(Domanda.di(user.id, Periodo.SEMPRE, vista))
        return pagina.gare.piazzamenti

    def test_il_posto_e_quello_mostrato_a_pari_merito(self, app, db_session):
        uno, due, tre = _utente(), _utente(), _utente()
        _gara(uno, due, tre, mostrate={1: 1, 2: 1, 3: 3})
        (arrivo,) = self._arrivi(app, due)
        assert (arrivo.posto, arrivo.pari_merito, arrivo.dietro) == (1, True, 1)

    def test_una_gara_in_corso_non_ha_ancora_un_piazzamento(self, app, db_session):
        uno, due = _utente(), _utente()
        _gara(uno, due, stato=GaraStatus.PLAYING, rounds_count=3)
        assert self._arrivi(app, uno) == []

    def test_finita_ma_non_ancora_chiusa_vale_l_ultimo_turno(self, app, db_session):
        """Come nello storico: i turni sono giocati, manca solo «Termina»."""
        uno, due, tre = _utente(), _utente(), _utente()
        gara = _gara(uno, due, tre, stato=GaraStatus.PLAYING)
        assert is_conclusa(gara)
        (arrivo,) = self._arrivi(app, due)
        assert (arrivo.posto, arrivo.giocatori) == (2, 3)

    def test_chi_ha_detto_di_non_aver_giocato_non_ha_un_piazzamento(
        self, app, db_session
    ):
        uno, due = _utente(), _utente()
        gara = _gara(uno, due, attende_garanzia=True)
        db.session.add(GiudizioGara(gara_id=gara.id, user_id=uno.id, non_giocata=True))
        db.session.flush()
        assert self._arrivi(app, uno) == []
        assert len(self._arrivi(app, due)) == 1


def _iscrivi(gara, *giocatori, **campi) -> None:
    for giocatore in giocatori:
        db.session.add(Inscription(gara_id=gara.id, user_id=giocatore.id, **campi))
    db.session.flush()


class TestDirezioni:
    @staticmethod
    def _pagina(app, user, periodo=Periodo.SEMPRE):
        with app.test_request_context():
            return pagina_direzioni(Domanda.di(user.id, periodo))

    def test_contano_le_gare_concluse_di_cui_si_e_titolari(self, app, db_session):
        io, altro, uno, due = (_utente() for _ in range(4))
        mia = _gara(uno, due, director_id=io.id)
        _iscrivi(mia, uno, due)
        _iscrivi(mia, altro, is_waitlist=True)
        for campi in (
            dict(director_id=altro.id),
            dict(director_id=io.id, stato=GaraStatus.PLAYING),
            dict(director_id=io.id, is_prova=True),
            dict(director_id=io.id, deleted_at=utc_now()),
        ):
            _iscrivi(_gara(uno, due, **campi), uno, due)

        pagina = self._pagina(app, io)

        assert (pagina.direzioni.gare, pagina.direzioni.iscrizioni) == (1, 2)
        assert pagina.direzioni.quando.in_attesa == 1
        assert ha_diretto(io.id) and ha_diretto(altro.id)
        assert not ha_diretto(uno.id)

    def test_la_serata_si_legge_nell_ora_di_chi_la_guarda(self, app, db_session):
        io, uno, due = _utente(), _utente(), _utente()
        gara = _gara(uno, due, director_id=io.id, date=date(2026, 7, 7))
        partita = Match.query.filter_by(gara_id=gara.id).one()
        partita.started_at = datetime(2026, 7, 7, 19, 0)
        partita.ended_at = datetime(2026, 7, 7, 22, 30)
        db.session.flush()

        serate = self._pagina(app, io).direzioni.serate

        assert serate is not None
        (serata,) = serate.ultime
        # Le 19 UTC di luglio sono le 21 in Italia.
        assert (serata.inizio, serata.durata.minuti) == (21 * 60, 210)

    def test_i_giorni_di_anticipo_si_contano_nel_fuso_di_chi_legge(
        self, app, db_session
    ):
        io, uno, due = _utente(), _utente(), _utente()
        gara = _gara(uno, due, director_id=io.id, date=date(2026, 7, 7))
        # Le 22:30 UTC del 6 luglio in Italia sono già il 7.
        _iscrivi(gara, uno, created_at=datetime(2026, 7, 6, 22, 30))

        disegno = self._pagina(app, io).direzioni.quando.disegno

        assert disegno is not None
        assert disegno.posti[-1].quanti == 1

    def test_chi_manca_ha_un_nome_e_l_account_eliminato_no(self, app, db_session):
        io, assiduo, eliminato, nuovo = (_utente() for _ in range(4))
        for giorni in (50, 40, 30, 20, 10):
            gara = _gara(
                assiduo,
                nuovo,
                director_id=io.id,
                date=date.today() - timedelta(days=giorni),
            )
            _iscrivi(gara, *((assiduo, eliminato) if giorni > 20 else (nuovo,)))
        eliminato.deleted_at = utc_now()
        db.session.flush()

        pagina = self._pagina(app, io)

        assert [u.id for u in pagina.assenti] == [assiduo.id]
        assert pagina.altri_assenti == 0


def _esercizio(titolo="Serie", massimo=10, abilita=(), **campi) -> Challenge:
    esercizio = Challenge(
        title=titolo,
        description="…",
        image_path="/static/challenges/x.png",
        max_score=massimo,
        **campi,
    )
    db.session.add(esercizio)
    db.session.flush()
    if abilita:
        ChallengeProfileService.set_profile(
            esercizio.id, abilita=[a.value for a in abilita], gesti=[]
        )
    return esercizio


def _prova(user, esercizio, giorni_fa, **esito) -> None:
    db.session.add(
        ChallengeAttempt(
            challenge_id=esercizio.id,
            user_id=user.id,
            completed=True,
            attempted_at=utc_now() - timedelta(days=giorni_fa),
            **esito,
        )
    )
    db.session.flush()


class TestAllenamento:
    @staticmethod
    def _sezione(app, user, periodo=Periodo.TRE_MESI):
        with app.test_request_context():
            domanda = Domanda.di(user.id, periodo, Vista.TUTTE)
            return pagina_allenamento(domanda, CategoryAxis.ABILITA).allenamento

    def test_un_record_batte_tutti_i_punteggi_di_prima(self, app, db_session):
        user = _utente()
        serie, prima_volta = _esercizio("Serie"), _esercizio("Mai fatto")
        for giorni_fa, punti in ((200, 7), (150, 5), (20, 6), (10, 8), (5, 8)):
            _prova(user, serie, giorni_fa, score=punti)
        _prova(user, prima_volta, 3, score=9)

        (record,) = self._sezione(app, user).record

        assert (record.nome, record.cifra, record.prima_era) == ("Serie", "8", 7)

    def test_un_record_di_prima_del_periodo_non_compare(self, app, db_session):
        user = _utente()
        serie = _esercizio()
        for giorni_fa, punti in ((300, 5), (200, 9), (10, 6)):
            _prova(user, serie, giorni_fa, score=punti)
        assert self._sezione(app, user).record == []

    def test_le_salite_parlano_nella_misura_dell_esercizio(self, app, db_session):
        user = _utente()
        punti = _esercizio("Punti", massimo=15)
        esito = _esercizio("Esito", massimo=None, pass_fail_only=True)
        _prova(user, punti, 100, score=6)
        _prova(user, punti, 10, score=9)
        _prova(user, esito, 100, passed=False)
        _prova(user, esito, 10, passed=True)

        salite = self._sezione(app, user).salite

        assert [s.frase for s in salite] == [
            "riesce il 100% delle volte, prima il 0%",
            "da 6 a 9 su 15",
        ]

    def test_le_ore_sono_delle_sedute_chiuse_e_non_dimenticate(self, app, db_session):
        user = _utente()
        scheda = TrainingSheet(name="S", owner_id=user.id)
        db.session.add(scheda)
        db.session.flush()
        inizio = utc_now() - timedelta(days=2)
        for durata in (timedelta(hours=2), timedelta(hours=20), None):
            db.session.add(
                TrainingSession(
                    user_id=user.id,
                    sheet_id=scheda.id,
                    started_at=inizio,
                    ended_at=inizio + durata if durata else None,
                )
            )
        db.session.flush()
        assert self._sezione(app, user).ore == 2


class TestRotta:
    @pytest.mark.parametrize(
        "sezione", ["panoramica", "partite", "gare", "allenamento", "inventata"]
    )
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

    def test_la_sezione_gare_mostra_scala_podi_e_anelli(self, logged_in_client):
        client, user = logged_in_client()
        altro, terzo = _utente(), _utente()
        gara = _gara(user, altro, terzo)
        _sfida(user, altro)
        db.session.commit()

        pagina = client.get("/player/statistiche?sezione=gare").get_data(as_text=True)

        for pezzo in ("c7-scala__punto--1", "c7-pos--1", "c7-anelli", gara.name):
            assert pezzo in pagina, pezzo
        assert "I tuoi piazzamenti" in pagina

    def test_la_sezione_direzioni_solo_a_chi_ha_diretto(self, logged_in_client):
        client, user = logged_in_client()
        indirizzo = "/player/statistiche?sezione=direzioni"
        pagina = client.get(indirizzo).get_data(as_text=True)
        assert ">Direzioni</a>" not in pagina
        assert 'aria-current="page">Panoramica' in pagina

        uno, due = _utente(), _utente()
        for settimane in range(3):
            quando = utc_now() - timedelta(weeks=settimane)
            gara = _gara(uno, due, director_id=user.id, date=quando.date())
            _iscrivi(gara, uno, due)
            Match.query.filter_by(gara_id=gara.id).update(
                {"started_at": quando - timedelta(hours=3), "ended_at": quando}
            )
            for voto, giocatore in ((5, uno), (4, due)):
                db.session.add(
                    GiudizioGara(gara_id=gara.id, user_id=giocatore.id, voto=voto)
                )
        db.session.commit()

        pagina = client.get(indirizzo).get_data(as_text=True)
        assert 'aria-current="page">Direzioni' in pagina
        assert "6 iscrizioni in 3 gare" in pagina
        assert "4 iscritti su 4" in pagina
        assert pagina.count('class="c7-serate__arco"') == 3
        assert "Di solito 3 h 00" in pagina
        assert "4,5 su 5, da 6 giudizi" in pagina
        assert "sezione=direzioni" in client.get("/player/profile").get_data(
            as_text=True
        )

    def test_la_sezione_allenamento_mostra_confronto_radar_e_obiettivi(
        self, logged_in_client
    ):
        client, user = logged_in_client()
        for abilita in (Abilita.TIRO, Abilita.DIFESA, Abilita.SPONDE):
            esercizio = _esercizio(abilita.value, abilita=[abilita])
            _prova(user, esercizio, 100, score=4)
            for _volta in range(5):
                _prova(user, esercizio, 10, score=7)
        db.session.commit()

        pagina = client.get(
            "/player/statistiche?sezione=allenamento&periodo=3m"
        ).get_data(as_text=True)

        for pezzo in (
            "+30",
            "c7-radar__adesso",
            "c7-radar__prima",
            "c7-pendenza",
            "I tuoi obiettivi",
        ):
            assert pezzo in pagina, pezzo

    def test_il_vecchio_indirizzo_dell_andamento_porta_qui(self, logged_in_client):
        client, _user = logged_in_client()
        risposta = client.get("/challenges/andamento?asse=gesto")
        assert risposta.status_code == 302
        assert "sezione=allenamento" in risposta.location
        assert "asse=gesto" in risposta.location

    def test_chi_non_e_entrato_va_al_login(self, app):
        risposta = app.test_client().get("/player/statistiche")
        assert risposta.status_code == 302
        assert "login" in risposta.location

    def test_il_profilo_porta_alle_statistiche(self, logged_in_client):
        client, _user = logged_in_client()
        pagina = client.get("/player/profile").get_data(as_text=True)
        assert 'href="/player/statistiche"' in pagina
