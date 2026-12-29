"""Due persone salvano nello stesso istante: si mettono in fila (ADR-106).

Fino al 2026-12-27 una transazione che aveva letto e poi scriveva riceveva
subito «database is locked» se un'altra stava scrivendo: `busy_timeout` non si
applica a chi tiene già un blocco di lettura. Ora il turno di scrittura si
prende all'inizio, e chi arriva secondo aspetta.

Mettersi in fila non basta: la route ha già letto la partita prima della
transazione, e sommare a quel valore cancellerebbe ciò che l'altro ha appena
salvato. Perciò, avuto il turno, si rilegge.

La suite usa un database in memoria con una connessione sola, dove il difetto
non può comparire: qui il database è **su file** e le connessioni sono vere.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from config import TestingConfig
from models.base import db
from models.exceptions import DatabaseBusyError
from models.transaction.manager import read_only, savepoint, transactional
from models.user.models import User

ELO_INIZIALE = 1000


@pytest.fixture
def percorso(tmp_path):
    return str(tmp_path / "contesa.db")


@pytest.fixture
def app_su_file(percorso, monkeypatch):
    import config as modulo_config
    from app import create_app

    class SuFile(TestingConfig):
        @classmethod
        def environment_settings(cls):
            valori = super().environment_settings()
            valori["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + percorso
            return valori

    monkeypatch.setitem(modulo_config.config, "testing_su_file", SuFile)
    app = create_app("testing_su_file")
    with app.app_context():
        db.create_all()
        giocatore = User(username="contesa", email="c@example.com", role="player")
        giocatore.set_password("segreta123")
        giocatore.elo_rating = ELO_INIZIALE
        db.session.add(giocatore)
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def giocatore_id(app_su_file):
    with app_su_file.app_context():
        return User.query.filter_by(username="contesa").one().id


@contextmanager
def _un_altro_sta_scrivendo(percorso: str):
    """Un'altra connessione che tiene il turno; dà il comando per salvare."""
    altra = sqlite3.connect(percorso, isolation_level=None, check_same_thread=False)
    altra.execute("BEGIN IMMEDIATE")
    try:
        yield altra
    finally:
        if altra.in_transaction:
            altra.rollback()
        altra.close()


def _sul_database(percorso: str, colonna: str):
    connessione = sqlite3.connect(percorso)
    try:
        return connessione.execute(
            f"SELECT {colonna} FROM user WHERE username LIKE 'contesa%'"
        ).fetchone()[0]
    finally:
        connessione.close()


@transactional()
def _aggiungi(giocatore_id: int, punti: int) -> None:
    """Come ogni nostro servizio: legge, poi scrive."""
    giocatore = db.session.get(User, giocatore_id)
    assert giocatore is not None
    giocatore.elo_rating += punti


def test_premessa_leggere_e_poi_scrivere_viene_rifiutato_subito(app_su_file, percorso):
    """Il comportamento di SQLite da cui nasce tutto.

    Se questo test diventa rosso, SQLite ha smesso di comportarsi così e
    l'apertura con `BEGIN IMMEDIATE` va rivalutata.
    """
    with _un_altro_sta_scrivendo(percorso):
        mia = sqlite3.connect(percorso, isolation_level=None, timeout=60)
        mia.execute("BEGIN")
        mia.execute("SELECT COUNT(*) FROM user").fetchone()
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            mia.execute("UPDATE user SET elo_rating = 1")
        mia.close()


def test_chi_arriva_secondo_aspetta_e_somma_al_valore_nuovo(
    app_su_file, percorso, giocatore_id
):
    with app_su_file.app_context(), _un_altro_sta_scrivendo(percorso) as altra:
        # La route legge prima di chiamare il servizio.
        giocatore = db.session.get(User, giocatore_id)
        assert giocatore is not None and giocatore.elo_rating == ELO_INIZIALE

        altra.execute("UPDATE user SET elo_rating = elo_rating + 10")
        salvataggio = threading.Timer(0.3, altra.commit)
        salvataggio.start()
        _aggiungi(giocatore_id, 5)
        salvataggio.join()

    assert _sul_database(percorso, "elo_rating") == ELO_INIZIALE + 15


def test_tante_scritture_insieme_e_non_se_ne_perde_una(
    app_su_file, percorso, giocatore_id
):
    persone, volte = 3, 15
    partenza = threading.Barrier(persone)
    errori: list[Exception] = []

    def segna() -> None:
        partenza.wait()
        for _ in range(volte):
            try:
                with app_su_file.app_context():
                    db.session.get(User, giocatore_id)
                    _aggiungi(giocatore_id, 1)
            except Exception as errore:  # si raccoglie: siamo in un thread
                errori.append(errore)

    in_corso = [threading.Thread(target=segna) for _ in range(persone)]
    for filo in in_corso:
        filo.start()
    for filo in in_corso:
        filo.join()

    assert errori == []
    assert _sul_database(percorso, "elo_rating") == ELO_INIZIALE + persone * volte


def test_le_modifiche_in_sospeso_non_si_perdono_rileggendo(
    app_su_file, percorso, giocatore_id
):
    with app_su_file.app_context():
        giocatore = db.session.get(User, giocatore_id)
        assert giocatore is not None
        giocatore.username = "contesa-rinominata"
        _aggiungi(giocatore_id, 5)

    assert _sul_database(percorso, "username") == "contesa-rinominata"
    assert _sul_database(percorso, "elo_rating") == ELO_INIZIALE + 5


def test_un_savepoint_fuori_dal_decoratore_prende_il_turno(app_su_file, percorso):
    with app_su_file.app_context():
        db.session.execute(text("SELECT COUNT(*) FROM user")).scalar()
        with savepoint():
            assert not _il_turno_e_libero(percorso)
        db.session.rollback()


def _il_turno_e_libero(percorso: str) -> bool:
    altra = sqlite3.connect(percorso, isolation_level=None, timeout=0)
    try:
        altra.execute("BEGIN IMMEDIATE")
        altra.rollback()
        return True
    except sqlite3.OperationalError:
        return False
    finally:
        altra.close()


def test_chi_legge_soltanto_non_occupa_il_turno(app_su_file, percorso, giocatore_id):
    @read_only()
    def leggi() -> bool:
        db.session.get(User, giocatore_id)
        return _il_turno_e_libero(percorso)

    @transactional()
    def scrivi() -> bool:
        return _il_turno_e_libero(percorso)

    with app_su_file.app_context():
        assert leggi() is True
        assert scrivi() is False


class TestChiLeggeSoltanto:
    """`@read_only` non apre e non chiude niente (emendamento all'ADR-106)."""

    def test_non_fa_rileggere_gli_oggetti_caricati(self, app_su_file, giocatore_id):
        @read_only()
        def leggi() -> None:
            db.session.get(User, giocatore_id)

        with app_su_file.app_context():
            giocatore = db.session.get(User, giocatore_id)
            leggi()
            assert "username" in giocatore.__dict__

    def test_se_scrive_lo_si_dice(self, app_su_file, percorso, giocatore_id):
        @read_only()
        def scrive_lo_stesso() -> None:
            db.session.get(User, giocatore_id).elo_rating = 0
            db.session.flush()

        with app_su_file.app_context():
            with pytest.raises(RuntimeError, match="scrive_lo_stesso"):
                scrive_lo_stesso()
            db.session.rollback()

    def test_le_modifiche_di_chi_la_chiama_non_sono_sue(
        self, app_su_file, percorso, giocatore_id
    ):
        @read_only()
        def leggi() -> int:
            return User.query.count()

        @transactional()
        def scrivi() -> None:
            db.session.get(User, giocatore_id).elo_rating = 7
            leggi()

        with app_su_file.app_context():
            scrivi()

        assert _sul_database(percorso, "elo_rating") == 7

    def test_un_servizio_chiamato_da_dentro_salva(
        self, app_su_file, percorso, giocatore_id
    ):
        @read_only()
        def legge_e_chiama() -> None:
            _aggiungi(giocatore_id, 5)

        with app_su_file.app_context():
            legge_e_chiama()

        assert _sul_database(percorso, "elo_rating") == ELO_INIZIALE + 5


class TestSeLAttesaScade:
    @pytest.fixture(autouse=True)
    def _poca_pazienza(self, monkeypatch):
        monkeypatch.setattr("models.base.SQLITE_BUSY_TIMEOUT_MS", 50)

    def test_si_dice_di_riprovare_e_poi_si_puo(
        self, app_su_file, percorso, giocatore_id, caplog
    ):
        with app_su_file.app_context():
            db.session.remove()
            db.engine.dispose()
            with _un_altro_sta_scrivendo(percorso):
                with pytest.raises(DatabaseBusyError) as rifiuto:
                    _aggiungi(giocatore_id, 5)
            assert isinstance(rifiuto.value.__cause__, OperationalError)
            assert "Riprova" in str(rifiuto.value)
            # Di livello ERROR: è quello che arriva a GlitchTip.
            assert any(
                riga.levelname == "ERROR" and "Database occupato" in riga.message
                for riga in caplog.records
            )

            _aggiungi(giocatore_id, 5)

        assert _sul_database(percorso, "elo_rating") == ELO_INIZIALE + 5

    def test_un_altro_errore_del_database_resta_se_stesso(self, app_su_file):
        @transactional()
        def rotta() -> None:
            db.session.execute(text("SELECT * FROM tabella_che_non_esiste"))

        with app_su_file.app_context(), pytest.raises(OperationalError):
            rotta()


@pytest.mark.parametrize("ajax", [True, False])
def test_la_risposta_e_un_503_che_dice_di_riprovare(app, ajax):
    intestazioni = {"X-Requested-With": "XMLHttpRequest"} if ajax else {}
    with app.test_request_context("/", headers=intestazioni):
        risposta = app.make_response(
            app.handle_user_exception(DatabaseBusyError("Riprova fra un momento."))
        )
    assert risposta.status_code == 503
    assert "Riprova fra un momento" in risposta.get_data(as_text=True)


def test_anche_le_route_json_con_l_errore_generico_dicono_di_riprovare(app):
    from utils.route_helpers import safe_json_error

    with app.test_request_context("/"):
        risposta, stato = safe_json_error(DatabaseBusyError("Riprova."), "prova")
    assert stato == 503
    assert risposta.get_json() == {"error": "Riprova."}
