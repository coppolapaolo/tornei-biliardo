"""Una pagina legge in una transazione sola, e la lascia prima di scrivere.

Il rischio da presidiare è quello dell'ADR-106: chi scrive tenendo un blocco di
lettura viene rifiutato subito, e chi scrive sul valore letto prima cancella il
triangolo di un altro. Database **su file** e connessioni vere, come in
`test_scritture_contemporanee.py`: in memoria il difetto non può comparire.
"""

from __future__ import annotations

import sqlite3
import threading

import pytest
from flask import Flask
from sqlalchemy import event, text
from sqlalchemy.engine import Engine

import config as modulo_config
from config import Config, TestingConfig
from models.base import db
from models.transaction.lettura_unica import lettura_aperta
from models.transaction.manager import read_only, savepoint, transactional
from models.user.models import User


def _crea_app(percorso: str, monkeypatch, *, accesa: bool = True) -> Flask:
    from app import create_app

    class SuFile(TestingConfig):
        @classmethod
        def environment_settings(cls):
            return super().environment_settings() | {
                "SQLALCHEMY_DATABASE_URI": "sqlite:///" + percorso,
                "LETTURA_UNICA": accesa,
            }

    monkeypatch.setitem(modulo_config.config, "testing_su_file", SuFile)
    app = create_app("testing_su_file")
    _aggiungi_pagine_di_prova(app)
    with app.app_context():
        db.create_all()
        giocatore = User(username="contesa", email="c@example.com", role="player")
        giocatore.set_password("segreta123")
        giocatore.elo_rating = 0
        db.session.add(giocatore)
        db.session.commit()
    return app


def _giocatore() -> User:
    return User.query.filter_by(username="contesa").one()


@transactional()
def _segna() -> None:
    _giocatore().elo_rating += 1


def _aggiungi_pagine_di_prova(app: Flask) -> None:
    def stato() -> dict:
        connessione = db.session.connection()
        dbapi = connessione.connection.dbapi_connection
        assert isinstance(dbapi, sqlite3.Connection)
        return {
            "lettura": lettura_aperta(connessione),
            "transazione": dbapi.in_transaction,
        }

    @app.route("/prova/legge", methods=["GET", "POST"])
    def prova_legge():
        _giocatore()
        return stato()

    @app.route("/prova/salva", methods=["GET", "POST"])
    def prova_salva():
        _giocatore()
        _segna()
        return stato()

    @app.get("/prova/salva-a-mano")
    def prova_salva_a_mano():
        _giocatore().elo_rating += 1
        db.session.commit()
        return stato()

    @app.get("/prova/savepoint")
    def prova_savepoint():
        _giocatore()
        with savepoint():
            _giocatore().elo_rating += 1
        db.session.commit()
        return stato()

    @app.get("/prova/scrive-di-nascosto")
    def prova_scrive_di_nascosto():
        @read_only()
        def scrive() -> None:
            db.session.execute(text("UPDATE user SET elo_rating = 99"))

        with pytest.raises(RuntimeError):
            scrive()
        db.session.rollback()
        return stato()

    @app.get("/prova/guasta")
    def prova_guasta():
        _giocatore()
        raise ValueError("guasta")

    @app.get("/prova/scrittura-rifiutata")
    def prova_scrittura_rifiutata():
        _giocatore()
        db.session.add(User(username="contesa", email="d@example.com", role="player"))
        db.session.flush()
        return stato()


@pytest.fixture
def percorso(tmp_path) -> str:
    return str(tmp_path / "lettura.db")


@pytest.fixture
def app_su_file(percorso, monkeypatch):
    app = _crea_app(percorso, monkeypatch)
    # Un `ValueError` in pagina deve dare 500, non arrivare al test.
    app.config["PROPAGATE_EXCEPTIONS"] = False
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def _elo(percorso: str) -> int:
    connessione = sqlite3.connect(percorso)
    try:
        return connessione.execute("SELECT elo_rating FROM user").fetchone()[0]
    finally:
        connessione.close()


def _nessuno_legge(percorso: str) -> bool:
    """`BEGIN EXCLUSIVE` riesce solo se nessuno tiene un blocco di lettura."""
    altra = sqlite3.connect(percorso, isolation_level=None, timeout=0)
    try:
        altra.execute("BEGIN EXCLUSIVE")
        altra.rollback()
        return True
    except sqlite3.OperationalError:
        return False
    finally:
        altra.close()


def test_una_pagina_legge_in_una_transazione(app_su_file):
    risposta = app_su_file.test_client().get("/prova/legge")
    assert risposta.json == {"lettura": True, "transazione": True}


def test_ci_sta_anche_chi_e_collegato_e_i_controlli_iniziali(app_su_file):
    fuori: list[str] = []

    def annota(connessione, _cursore, comando, *_altro):
        dbapi = connessione.connection.dbapi_connection
        if not dbapi.in_transaction and comando != "BEGIN":
            fuori.append(comando)

    event.listen(Engine, "before_cursor_execute", annota)
    try:
        app_su_file.test_client().get("/prova/legge")
    finally:
        event.remove(Engine, "before_cursor_execute", annota)
    assert fuori == []


def test_si_riapre_dopo_un_controllo_iniziale_che_scrive(app_su_file, monkeypatch):
    garanzia = "models.organizzatore.garanzia"
    monkeypatch.setattr(
        f"{garanzia}.ci_sono_gare_da_rendere_definitive", lambda *_: True
    )
    monkeypatch.setattr(f"{garanzia}.rendi_definitive", lambda *_: _segna())
    risposta = app_su_file.test_client().get("/prova/legge")
    assert risposta.json == {"lettura": True, "transazione": True}


def test_un_invio_resta_come_prima(app_su_file):
    risposta = app_su_file.test_client().post("/prova/legge")
    assert risposta.json == {"lettura": False, "transazione": False}


def test_l_interruttore_la_spegne(percorso, monkeypatch):
    app = _crea_app(percorso, monkeypatch, accesa=False)
    risposta = app.test_client().get("/prova/legge")
    assert risposta.json == {"lettura": False, "transazione": False}


@pytest.mark.parametrize(("valore", "accesa"), [(None, True), ("false", False)])
def test_l_interruttore_e_una_variabile_d_ambiente(monkeypatch, valore, accesa):
    if valore is None:
        monkeypatch.delenv("LETTURA_UNICA", raising=False)
    else:
        monkeypatch.setenv("LETTURA_UNICA", valore)
    assert Config.environment_settings()["LETTURA_UNICA"] is accesa


@pytest.mark.parametrize(
    "pagina", ["/prova/legge", "/prova/guasta", "/prova/scrittura-rifiutata"]
)
def test_finita_la_pagina_i_blocchi_sono_liberi(app_su_file, percorso, pagina):
    app_su_file.test_client().get(pagina)
    assert _nessuno_legge(percorso)


def test_anche_se_il_contesto_dell_app_resta_aperto(app_su_file, percorso):
    with app_su_file.app_context():
        app_su_file.test_client().get("/prova/legge")
        assert _nessuno_legge(percorso)


@pytest.mark.parametrize(
    "pagina", ["/prova/salva", "/prova/salva-a-mano", "/prova/savepoint"]
)
def test_una_pagina_che_salva_lascia_prima_la_lettura(app_su_file, percorso, pagina):
    risposta = app_su_file.test_client().get(pagina)
    assert risposta.status_code == 200
    assert risposta.json["lettura"] is False
    assert _elo(percorso) == 1


def test_read_only_si_accorge_ancora_di_chi_scrive(app_su_file, percorso):
    risposta = app_su_file.test_client().get("/prova/scrive-di-nascosto")
    assert risposta.status_code == 200
    assert _elo(percorso) == 0


def test_pagine_che_leggono_e_salvano_insieme_non_perdono_niente(app_su_file, percorso):
    """Tre pagine che salvano, un invio e due pagine che leggono, insieme."""
    volte = 12
    indirizzi = [
        ("GET", "/prova/salva"),
        ("GET", "/prova/salva"),
        ("GET", "/prova/salva"),
        ("POST", "/prova/salva"),
        ("GET", "/prova/legge"),
        ("GET", "/prova/legge"),
    ]
    partenza = threading.Barrier(len(indirizzi))
    risposte: list[int] = []

    def apri(metodo: str, indirizzo: str) -> None:
        cliente = app_su_file.test_client()
        partenza.wait()
        for _ in range(volte):
            risposte.append(cliente.open(indirizzo, method=metodo).status_code)

    in_corso = [threading.Thread(target=apri, args=quale) for quale in indirizzi]
    for filo in in_corso:
        filo.start()
    for filo in in_corso:
        filo.join()

    assert risposte == [200] * volte * len(indirizzi)
    assert _elo(percorso) == 4 * volte
