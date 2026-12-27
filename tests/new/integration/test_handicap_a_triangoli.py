"""L'handicap a triangoli per categoria (ADR-095), dalla gara al punteggio.

Chi è di categoria inferiore parte in vantaggio di un triangolo per ogni
livello di differenza; si giocano comunque tutti i triangoli della gara e il
vantaggio conta nella differenza (SPECIFICHE.md, sezione «Match»).
"""

from __future__ import annotations

import importlib.util
import re
import sqlite3
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest

from models import Gara, Inscription, Match, Rack, User
from models.base import utc_now
from models.categoria.service import CategoriaService
from models.classification.models import RoundClassification
from models.competition.inscription_service import InscriptionService
from models.competition.round_configuration import RoundConfiguration
from models.competition.round_manager import AdvancedRoundManager
from models.competition.round_service import RoundService
from models.competition.services import GaraService
from models.competition.validators import validate_gara
from models.exceptions import ConflictError, ValidationError
from models.match.correction_service import MatchCorrectionService
from models.match.handicap_triangoli import vantaggi
from models.match.rack_service import RackService
from models.match.scoring_service import ScoringService
from models.status_enum import HandicapType, MatchStatus
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

LIVELLI = {"A": 1, "B": 2, "C": 3, "D": 4}


def _utente(db_session, ruolo=UserRole.PLAYER) -> User:
    nome = f"u_{uuid.uuid4().hex[:8]}"
    utente = User(
        username=nome,
        email=f"{nome}@test.com",
        role=ruolo.value,
        onboarding_completed=True,
    )
    utente.set_password("x")
    db_session.add(utente)
    db_session.commit()
    return utente


def _gara(db_session, categorie="AC", livelli=LIVELLI, **campi) -> Gara:
    """Una gara pronta a partire, un iscritto per ogni lettera di `categorie`.

    Un trattino è un iscritto senza categoria.
    """
    direttore = _utente(db_session, UserRole.DIRECTOR)
    valori = {
        "number": 1,
        "name": f"Gara {uuid.uuid4().hex[:6]}",
        "date": date.today() + timedelta(days=3),
        "discipline": "8_ball",
        "distance": 5,
        "is_race_to": False,
        "rounds_count": 3,
        "min_participants": 2,
        "max_participants": 16,
        "matchmaking_strategy": "amalfi",
        "first_round_policy": "random",
        "odd_number_policy": "bye",
        "classification_system": "WINS",
        "has_handicap": True,
        "handicap_type": HandicapType.TRIANGOLI.value,
        "director_id": direttore.id,
    }
    gara = Gara(**{**valori, **campi})
    db_session.add(gara)
    db_session.commit()
    InscriptionService.open_inscriptions(
        gara.id, utc_now() - timedelta(hours=1), utc_now() + timedelta(hours=1)
    )
    for lettera in categorie:
        giocatore = _utente(db_session)
        InscriptionService.inscribe_user(giocatore.id, gara.id)
        if lettera != "-":
            _categoria(gara, giocatore.id, lettera)
    for categoria in CategoriaService.list_for_gara(gara):
        categoria.livello = livelli.get(categoria.name)
    db_session.commit()
    return db_session.get(Gara, gara.id)


def _categoria(gara, user_id, nome) -> None:
    iscrizione = Inscription.query.filter_by(gara_id=gara.id, user_id=user_id).one()
    CategoriaService.set_inscription_categoria_by_name(gara, iscrizione, nome)


def _avviata(db_session, *args, **kwargs) -> Gara:
    gara = _gara(db_session, *args, **kwargs)
    RoundService.start_first_round(gara.id)
    db_session.commit()
    return db_session.get(Gara, gara.id)


def _partita(db_session, categorie, **campi) -> Match:
    """La partita fra due iscritti: Amalfi ne vuole tre, la casuale no."""
    casuale = {"matchmaking_strategy": "random", "rounds_count": 1}
    gara = _avviata(db_session, categorie, **{**casuale, **campi})
    return Match.query.filter_by(gara_id=gara.id).one()


def _nome_categoria(gara, user_id) -> str:
    return (
        Inscription.query.filter_by(gara_id=gara.id, user_id=user_id)
        .one()
        .categoria.name
    )


class _Lati:
    """La partita vista dal debole e dal forte, comunque li abbia messi il sorteggio."""

    def __init__(self, match: Match):
        self.match = match
        self.debole_e_primo = match.start_scores[0] > 0

    def punteggio(self, debole: int, forte: int) -> tuple[int, int]:
        return (debole, forte) if self.debole_e_primo else (forte, debole)

    @property
    def debole(self) -> int:
        m = self.match
        return m.player1_id if self.debole_e_primo else m.player2_id

    @property
    def forte(self) -> int:
        m = self.match
        return m.player2_id if self.debole_e_primo else m.player1_id

    @property
    def ora(self) -> tuple[int, int]:
        """(debole, forte)."""
        m = self.match
        return self.punteggio(m.player1_score, m.player2_score)


@pytest.fixture
def lati(db_session) -> _Lati:
    """C contro A, cinque triangoli esatti: C parte da +2."""
    partita = _partita(db_session, "AC")
    partita.table_assignment = 1
    partita.status = MatchStatus.PLAYING.value
    db_session.commit()
    return _Lati(partita)


class TestLaPartitaNasceColVantaggio:
    @pytest.mark.parametrize(
        "livello1, livello2, attesi",
        [(1, 1, (0, 0)), (1, 3, (0, 2)), (4, 1, (3, 0)), (2, 3, (0, 1))],
    )
    def test_il_vantaggio_e_la_differenza_dei_livelli(self, livello1, livello2, attesi):
        assert vantaggi(livello1, livello2) == attesi

    def test_il_piu_debole_parte_avanti(self, lati):
        assert _nome_categoria(lati.match.gara, lati.debole) == "C"
        assert lati.ora == (2, 0)
        assert lati.match.score_limit == 7
        assert lati.match.distance_config.racks == 5
        assert not lati.match.has_scored_racks
        assert not lati.match.is_at_distance

    def test_fra_pari_categoria_si_parte_da_zero(self, db_session):
        partita = _partita(db_session, "BB")
        assert (partita.player1_score, partita.player2_score) == (0, 0)
        assert partita.score_limit == 5

    def test_l_handicap_al_tavolo_non_da_vantaggi(self, db_session):
        partita = _partita(db_session, "AC", handicap_type=HandicapType.AL_TAVOLO.value)
        assert partita.start_scores == (0, 0)

    def test_senza_handicap_il_tipo_non_conta(self, db_session):
        assert _partita(db_session, "AC", has_handicap=False).start_scores == (
            0,
            0,
        )

    def test_la_x_resta_una_vittoria_senza_differenza(self, db_session):
        gara = _avviata(db_session, "ABC")
        x = Match.query.filter_by(gara_id=gara.id, is_bye=True).one()
        assert (x.player1_score, x.start_scores) == (0, (0, 0))
        assert x.winner_id == x.player1_id

    def test_con_la_strategia_casuale_vale_per_tutti_i_turni(self, db_session):
        gara = _avviata(
            db_session, "AACC", matchmaking_strategy="random", rounds_count=3
        )
        partite = Match.query.filter_by(gara_id=gara.id).all()
        assert len(partite) == 6
        for partita in partite:
            diverse = _nome_categoria(gara, partita.player1_id) != _nome_categoria(
                gara, partita.player2_id
            )
            assert sum(partita.start_scores) == (2 if diverse else 0)


class TestIlPunteggio:
    def _segna(self, lati, chi, volte=1):
        for _ in range(volte):
            RackService.add_rack_with_score_update(lati.match.id, chi)

    def test_si_giocano_tutti_i_triangoli(self, lati, db_session):
        """C parte da 2: con 1 dei primi 4 è 3–3, e il quinto decide."""
        self._segna(lati, lati.forte, 3)
        self._segna(lati, lati.debole, 1)
        assert lati.ora == (3, 3)
        assert not lati.match.is_at_distance
        self._segna(lati, lati.forte)
        assert lati.ora == (3, 4)
        assert lati.match.winner_id == lati.forte
        assert Rack.query.filter_by(match_id=lati.match.id).count() == 5
        assert lati.match.racks_won == lati.punteggio(1, 4)

    def test_un_triangolo_in_piu_si_rifiuta(self, lati):
        ScoringService.set_match_result_direct(
            lati.match.id, *lati.punteggio(2, 4), True
        )
        self._segna(lati, lati.forte)
        with pytest.raises(ValueError, match="5 triangoli"):
            ScoringService._validate_rack_addition(lati.match, lati.forte)

    def test_il_risultato_diretto_comprende_il_vantaggio(self, lati):
        ScoringService.set_match_result_direct(lati.match.id, *lati.punteggio(4, 3))
        assert lati.match.winner_id == lati.debole
        assert lati.match.status == MatchStatus.CLOSED_UNILATERALLY.value
        vinti = [r.winner_id for r in Rack.query.filter_by(match_id=lati.match.id)]
        assert (vinti.count(lati.debole), vinti.count(lati.forte)) == (2, 3)

    @pytest.mark.parametrize("debole, forte", [(3, 2), (1, 6), (5, 3)])
    def test_i_risultati_impossibili_si_rifiutano(self, lati, debole, forte):
        """Senza il vantaggio, sotto il vantaggio, un triangolo di troppo."""
        with pytest.raises(ValueError):
            ScoringService.set_match_result_direct(
                lati.match.id, *lati.punteggio(debole, forte)
            )
        assert lati.ora == (2, 0)

    def test_puo_finire_pari(self, db_session):
        """B contro A, cinque triangoli: 2 vinti più 1 di vantaggio fa 3–3."""
        lati = _Lati(_partita(db_session, "AB"))
        ScoringService.set_match_result_direct(lati.match.id, *lati.punteggio(3, 3))
        assert lati.match.winner_id is None
        assert MatchStatus.is_finished(lati.match.status)

    def test_togliere_un_triangolo_riapre_la_partita(self, lati):
        ScoringService.set_match_result_direct(lati.match.id, *lati.punteggio(2, 5))
        ultimo = Rack.query.filter_by(match_id=lati.match.id).first()
        RackService.remove_rack_admin(ultimo.id)
        assert lati.ora == (2, 4)
        assert lati.match.winner_id is None

    def test_azzerare_riporta_al_vantaggio(self, lati):
        ScoringService.set_match_result_direct(lati.match.id, *lati.punteggio(4, 3))
        RackService.reset_match_complete(lati.match.id)
        assert lati.ora == (2, 0)
        assert not lati.match.has_scored_racks

    def test_la_correzione_segue_le_stesse_regole(self, lati, db_session):
        ScoringService.set_match_result_direct(lati.match.id, *lati.punteggio(4, 3))
        db_session.commit()
        direttore = lati.match.gara.director_id
        with pytest.raises(ValueError):
            MatchCorrectionService.correct_result(
                lati.match.id, *lati.punteggio(3, 2), corrected_by_id=direttore
            )
        MatchCorrectionService.correct_result(
            lati.match.id, *lati.punteggio(2, 5), corrected_by_id=direttore
        )
        assert lati.match.winner_id == lati.forte
        assert lati.match.racks_won == lati.punteggio(0, 5)


class TestIlForfait:
    def test_prima_di_cominciare_e_un_tavolino_senza_vantaggio(self, lati):
        ScoringService.forfeit_match(lati.match.id, lati.debole)
        assert lati.ora == (0, 5)

    def test_a_partita_cominciata_i_mancanti_vanno_all_avversario(self, lati):
        RackService.add_rack_with_score_update(lati.match.id, lati.debole)
        ScoringService.forfeit_match(lati.match.id, lati.debole)
        assert lati.ora == (3, 4)
        assert lati.match.winner_id == lati.forte

    def test_azzerata_si_gioca_col_vantaggio(self, lati):
        ScoringService.forfeit_match(lati.match.id, lati.forte)
        assert lati.ora == (5, 0)
        assert sorted(lati.match.racks_won) == [0, 5]
        RackService.reset_match_complete(lati.match.id)
        assert lati.ora == (2, 0)


class TestQuandoIlTurnoNonParte:
    def test_un_iscritto_senza_categoria(self, db_session):
        gara = _gara(db_session, "AB-C")
        senza = (
            Inscription.query.filter_by(gara_id=gara.id, categoria_id=None).one().user
        )
        with pytest.raises(ConflictError, match=senza.username):
            RoundService.start_first_round(gara.id)
        assert Match.query.filter_by(gara_id=gara.id).count() == 0

    def test_una_categoria_senza_livello(self, db_session):
        gara = _gara(db_session, "AC", livelli={"A": 1})
        with pytest.raises(ConflictError, match="senza livello: C"):
            RoundService.start_first_round(gara.id)

    def test_un_turno_al_n(self, db_session):
        gara = _gara(db_session, "AC")
        db_session.add(
            RoundConfiguration(
                gara_id=gara.id, round_number=1, distance=5, is_race_to=True
            )
        )
        db_session.commit()
        with pytest.raises(ConflictError, match="numero esatto"):
            RoundService.start_first_round(gara.id)

    def test_l_handicap_al_tavolo_parte_anche_senza_categorie(self, db_session):
        assert _partita(db_session, "--", handicap_type=HandicapType.AL_TAVOLO.value)

    def test_chi_si_e_ritirato_non_ferma_il_turno(self, db_session):
        gara = _gara(db_session, "ABC-")
        Inscription.query.filter_by(
            gara_id=gara.id, categoria_id=None
        ).one().is_withdrawn = True
        db_session.commit()
        RoundService.start_first_round(gara.id)
        assert Match.query.filter_by(gara_id=gara.id).count() == 2


class TestLaConfigurazione:
    @pytest.mark.parametrize(
        "campi",
        [
            {"is_race_to": True},
            {"is_multi_set": True, "match_distance": 3},
            {"odd_number_policy": "trio"},
            {"matchmaking_strategy": "direct_elimination"},
        ],
    )
    def test_le_regole_incompatibili_si_rifiutano(self, campi):
        valori = {
            "distance": 5,
            "is_race_to": False,
            "is_multi_set": False,
            "matchmaking_strategy": "amalfi",
            "odd_number_policy": "bye",
            "has_handicap": True,
            **campi,
        }

        def errori(tipo):
            return validate_gara(Gara(handicap_type=tipo.value, **valori))[0]

        di_sempre = errori(HandicapType.AL_TAVOLO)
        assert len(errori(HandicapType.TRIANGOLI)) == len(di_sempre) + 1

    def test_la_gara_non_si_crea(self, db_session):
        direttore = _utente(db_session, UserRole.DIRECTOR)
        with pytest.raises(ValueError, match="numero esatto"):
            GaraService.create_gara(
                number=1,
                name="Al 5",
                date=date.today() + timedelta(days=3),
                discipline="8_ball",
                distance=5,
                is_race_to=True,
                director_id=direttore.id,
                has_handicap=True,
                handicap_type=HandicapType.TRIANGOLI.value,
            )

    @pytest.mark.parametrize("testo", ["0", "-1", "21", "due", "1.5"])
    def test_un_livello_fuori_scala_si_rifiuta(self, testo):
        with pytest.raises(ValidationError):
            CategoriaService.livello_dal_testo(testo)

    def test_il_livello_si_puo_togliere(self):
        assert CategoriaService.livello_dal_testo(" ") is None
        assert CategoriaService.livello_dal_testo(" 3 ") == 3


def _gioca_il_turno(gara, turno, risultato) -> None:
    """Chiude le partite del turno: `risultato` dice i triangoli del primo."""
    for i, partita in enumerate(
        Match.query.filter_by(gara_id=gara.id, round_number=turno, is_bye=False)
    ):
        if partita.table_assignment is None:
            partita.table_assignment = i + 1
        del_primo = risultato(i)
        parte1, parte2 = partita.start_scores
        ScoringService.set_match_result_direct(
            partita.id,
            parte1 + del_primo,
            parte2 + partita.distance_config.racks - del_primo,
        )
    RoundService.update_round_progression(gara.id)


class TestLaGaraIntera:
    def test_tre_turni_di_amalfi(self, db_session):
        """La classifica è vittorie e poi differenza, vantaggio compreso."""
        gara = _avviata(db_session, "AABBCCD")
        for turno in (1, 2, 3):
            if turno > 1:
                RoundService.start_next_round(gara.id, turno)
            _gioca_il_turno(gara, turno, lambda i: (i + turno) % 6)
            db_session.commit()

        partite = Match.query.filter_by(gara_id=gara.id).all()
        assert len(partite) == 12  # sette giocatori: tre partite e una X a turno
        attesi = {
            i.user_id: [0, 0] for i in Inscription.query.filter_by(gara_id=gara.id)
        }
        for p in partite:
            assert MatchStatus.is_finished(p.status)
            if p.winner_id:
                attesi[p.winner_id][0] += 1
            if p.is_bye:
                continue
            assert p.player1_score + p.player2_score == 5 + sum(p.start_scores)
            differenza = p.player1_score - p.player2_score
            attesi[p.player1_id][1] += differenza
            attesi[p.player2_id][1] -= differenza

        righe = (
            RoundClassification.query.filter_by(gara_id=gara.id, round_number=3)
            .order_by(RoundClassification.position)
            .all()
        )
        trovati = {r.user_id: [r.matches_won, r.rack_difference] for r in righe}
        assert trovati == attesi
        in_ordine = [trovati[r.user_id] for r in righe]
        assert in_ordine == sorted(in_ordine, reverse=True)

    def test_la_categoria_nuova_vale_dal_turno_dopo(self, db_session):
        gara = _avviata(db_session, "ABBB")
        prima = {m.id: m.start_scores for m in Match.query.filter_by(gara_id=gara.id)}
        for iscrizione in Inscription.query.filter_by(gara_id=gara.id):
            if iscrizione.categoria.name == "B":
                _categoria(gara, iscrizione.user_id, "D")
        CategoriaService.find_by_name(gara, "D").livello = 4
        db_session.commit()
        for match_id, partenza in prima.items():
            assert db_session.get(Match, match_id).start_scores == partenza

        _gioca_il_turno(gara, 1, lambda i: 5)
        RoundService.start_next_round(gara.id, 2)
        vantaggi_nuovi = {
            sum(m.start_scores)
            for m in Match.query.filter_by(gara_id=gara.id, round_number=2)
        }
        assert vantaggi_nuovi == {0, 3}

    def test_il_turno_appena_avviato_si_annulla(self, db_session):
        """Il vantaggio sul tabellone non è un risultato inserito."""
        gara = _avviata(db_session, "ABCD")
        assert gara.can_cancel_round(1)
        _gioca_il_turno(gara, 1, lambda i: 2)
        assert not gara.can_cancel_round(1)
        assert not AdvancedRoundManager.cancel_round(gara.id, 1)[0]
        for partita in Match.query.filter_by(gara_id=gara.id):
            RackService.reset_match_complete(partita.id)
        assert AdvancedRoundManager.cancel_round(gara.id, 1)[0]


class TestLeSchermate:
    @staticmethod
    def _entra(client, db_session, gara) -> None:
        direttore = db_session.get(User, gara.director_id)
        client.post(
            "/auth/login", data={"username": direttore.username, "password": "x"}
        )

    def test_il_foglio_delle_categorie_scrive_il_livello(self, client, db_session):
        gara = _gara(db_session, "AC", livelli={"A": 1})
        self._entra(client, db_session, gara)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert 'name="livello"' in pagina
        assert "Categorie senza livello: C." in pagina

        categoria = CategoriaService.find_by_name(gara, "C")
        url = f"/admin/gara/{gara.id}/categorie/{categoria.id}/rename"
        client.post(url, data={"name": "C", "livello": "3"})
        assert db_session.get(type(categoria), categoria.id).livello == 3
        assert CategoriaService.mancanze_per_il_vantaggio(gara) == []

        client.post(url, data={"name": "Cadetti", "livello": "0"})
        categoria = db_session.get(type(categoria), categoria.id)
        assert (categoria.name, categoria.livello) == ("C", 3)

    def test_le_categorie_si_preparano_prima_degli_iscritti(self, client, db_session):
        """Scritte in ordine di forza, A, B e C trovano il livello già pronto."""
        gara = _gara(db_session, "")
        self._entra(client, db_session, gara)
        for nome, atteso in (("A", 1), ("B", 2), ("C", 3)):
            pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
            modulo = pagina.split("/categorie/create")[1].split("</form>")[0]
            livello = modulo.split('name="livello"')[1].split('value="')[1]
            assert livello.startswith(f'{atteso}"')
            client.post(
                f"/admin/gara/{gara.id}/categorie/create",
                data={"name": nome, "livello": str(atteso)},
            )
        elenco = CategoriaService.list_for_gara(gara)
        assert [(c.name, c.livello) for c in elenco] == [("A", 1), ("B", 2), ("C", 3)]

    def test_un_livello_sbagliato_non_crea_la_categoria(self, client, db_session):
        gara = _gara(db_session, "")
        self._entra(client, db_session, gara)
        client.post(
            f"/admin/gara/{gara.id}/categorie/create",
            data={"name": "A", "livello": "0"},
        )
        assert CategoriaService.list_for_gara(gara) == []

    def test_la_categoria_senza_livello_si_vede(self, client, db_session):
        gara = _gara(db_session, "AC", livelli={"A": 1})
        self._entra(client, db_session, gara)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert "2 categorie · 1 senza livello" in pagina
        foglio = pagina.split('id="categorieModal"')[1]
        assert foglio.count('c7-state--warn">senza livello') == 1
        avvio = pagina.split('id="avviaGaraModal"')[1].split("</form>")[0]
        assert 'data-bs-target="#categorieModal"' in avvio

    def test_con_l_handicap_al_tavolo_il_livello_non_si_chiede(
        self, client, db_session
    ):
        gara = _gara(db_session, "AC", handicap_type=HandicapType.AL_TAVOLO.value)
        self._entra(client, db_session, gara)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert "/categorie/create" in pagina
        assert 'name="livello"' not in pagina
        assert "senza livello" not in pagina

    def test_la_card_del_direttore_porta_limite_e_vantaggio(self, client, db_session):
        gara = _avviata(db_session, "AC", matchmaking_strategy="random", rounds_count=1)
        partita = Match.query.filter_by(gara_id=gara.id).one()
        self._entra(client, db_session, gara)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        inizio = ",".join(str(n) for n in partita.start_scores)
        assert f'data-max="7" data-min="{inizio}"' in pagina
        assert "parte da +2" in pagina

    def test_il_segnapunti_dice_da_dove_si_parte(self, client, db_session, lati):
        self._entra(client, db_session, lati.match.gara)
        url = f"/admin/match/{lati.match.id}"
        risposta = client.get(url)
        assert risposta.status_code == 200
        pagina = risposta.get_data(as_text=True)
        assert "0 triangoli giocati" in pagina
        assert "parte da +2" in pagina

    def test_i_parziali_dei_triangoli_partono_dal_vantaggio(
        self, client, db_session, lati
    ):
        for vincitore in (lati.forte, lati.debole):
            RackService.add_rack_with_score_update(lati.match.id, vincitore)
        self._entra(client, db_session, lati.match.gara)
        pagina = client.get(f"/admin/match/{lati.match.id}").get_data(as_text=True)
        parziali = re.findall(r'c7-racklist__score">(\d+)–(\d+)<', pagina)
        # Dal più recente: 3–1, 2–1. Il primo è il punteggio in testa.
        attesi = [lati.punteggio(3, 1), lati.punteggio(2, 1)]
        assert [(int(a), int(b)) for a, b in parziali] == attesi

    def test_gli_stepper_segnano_dal_vantaggio(self, client, db_session, lati):
        self._entra(client, db_session, lati.match.gara)
        primo, secondo = lati.punteggio(2, 1)
        risposta = client.post(
            f"/admin/match/{lati.match.id}/punteggio",
            data={"player1_score": primo, "player2_score": secondo},
        )
        assert risposta.get_json()["success"] is True
        assert lati.ora == (2, 1)

    def test_il_regolamento_lo_spiega(self, client, db_session):
        gara = _gara(db_session, "AC")
        regolamento = client.get(f"/gara/{gara.id}/regolamento")
        assert "un triangolo per ogni livello di differenza" in (
            regolamento.get_data(as_text=True)
        )


class TestLaMigration:
    @pytest.fixture
    def upgrade(self):
        percorso = (
            Path(__file__).resolve().parents[3]
            / "migrations"
            / "20261224_handicap_a_triangoli.py"
        )
        spec = importlib.util.spec_from_file_location("migration", percorso)
        assert spec is not None and spec.loader is not None
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo.upgrade_sqlite

    def test_aggiunge_le_colonne_e_si_puo_rilanciare(self, upgrade, tmp_path):
        db = tmp_path / "prima.db"
        with sqlite3.connect(db) as conn:
            conn.execute("CREATE TABLE gara (id INTEGER PRIMARY KEY)")
            conn.execute("CREATE TABLE categoria (id INTEGER PRIMARY KEY)")
            conn.execute("INSERT INTO gara (id) VALUES (1)")
            conn.execute("INSERT INTO categoria (id) VALUES (1)")
        upgrade(str(db))
        upgrade(str(db))
        with sqlite3.connect(db) as conn:
            tipo = conn.execute("SELECT handicap_type FROM gara").fetchone()[0]
            livello = conn.execute("SELECT livello FROM categoria").fetchone()[0]
        assert tipo == HandicapType.AL_TAVOLO.value
        assert livello is None

    def test_senza_tabelle_non_solleva(self, upgrade, tmp_path):
        upgrade(str(tmp_path / "vuoto.db"))
