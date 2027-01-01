"""Regression: gli errori spediti a GlitchTip non portano dati delle persone.

Trovato leggendo GlitchTip il 2026-12-27: una registrazione rifiutata dal
database («database is locked») aveva spedito l'intera `INSERT INTO user` con
i suoi valori, cioè il nome della persona e l'hash della sua password. I
valori uscivano da tre strade: il messaggio di SQLAlchemy, le variabili locali
dei frame e il corpo della richiesta.

Il test arma l'SDK con le opzioni vere di `create_app` e l'engine con quelle di
`ProductionConfig`, fa fallire una scrittura dentro una richiesta e cerca il
valore in tutto ciò che arriva al trasporto.
"""

import logging

from flask import Flask, request
from flask_login import LoginManager, UserMixin, login_user
from sqlalchemy import create_engine, text

from config import ProductionConfig
from tests.new.unit.glitchtip_armato import sdk_armato

# I valori stanno quassù perché l'SDK manda anche le righe di sorgente attorno
# all'errore: scritti dentro il test, ci si troverebbero sempre.
NOME = "Nome-Riservato"
EMAIL = "nome.riservato@example.com"
COOKIE = "cookie-riservato"
RETE = "203.0.113"


def _app_che_fallisce_scrivendo(logga: bool) -> Flask:
    """Un'app minima la cui POST fallisce con il nome fra i valori scritti.

    La tabella non esiste: per ciò che SQLAlchemy mette nell'errore vale quanto
    un database occupato, senza dover creare una contesa vera.
    """
    engine = create_engine("sqlite://", **ProductionConfig.SQLALCHEMY_ENGINE_OPTIONS)
    web = Flask("prova_dati_personali")

    @web.route("/registrati", methods=["POST"])
    def registrati():
        nome = request.form["first_name"]
        try:
            with engine.begin() as connessione:
                connessione.execute(
                    text("INSERT INTO persona (nome) VALUES (:nome)"), {"nome": nome}
                )
        except Exception as errore:
            if not logga:
                raise
            logging.getLogger("prova").error("Salvataggio: %s", errore, exc_info=True)
        return "ok"

    return web


def _spedito(logga: bool) -> str:
    """Tutto ciò che la POST fallita consegna al trasporto, come testo."""
    web = _app_che_fallisce_scrivendo(logga)
    with sdk_armato() as registratore:
        web.test_client().post("/registrati", data={"first_name": NOME})
    return "\n".join(busta.serialize().decode("utf-8") for busta in registratore.buste)


def test_un_errore_non_gestito_arriva_senza_i_valori_scritti():
    spedito = _spedito(logga=False)
    # L'errore deve arrivare, e dire quale scrittura è fallita.
    assert "INSERT INTO persona" in spedito
    assert "/registrati" in spedito
    assert NOME not in spedito


def test_un_errore_scritto_nel_log_arriva_senza_i_valori_scritti():
    spedito = _spedito(logga=True)
    assert "INSERT INTO persona" in spedito
    assert NOME not in spedito


class _Persona(UserMixin):
    id = "4217"
    username = NOME
    email = EMAIL


def test_un_errore_non_dice_chi_era_collegato_ne_da_dove():
    """Dalla 3 l'SDK manda di suo utente, cookie, indirizzo e intestazioni."""
    web = Flask("prova_identita")
    web.secret_key = "prova"
    LoginManager(web).user_loader(lambda _id: _Persona())

    @web.route("/rompi")
    def rompi():
        login_user(_Persona())
        raise RuntimeError("boom")

    browser = web.test_client()
    browser.set_cookie("zona", COOKIE)
    with sdk_armato() as registratore:
        browser.get(
            "/rompi",
            headers={"User-Agent": "Browser di prova", "X-Real-Ip": f"{RETE}.7"},
            environ_base={"REMOTE_ADDR": f"{RETE}.8"},
        )

    [evento] = registratore.eventi
    assert "user" not in evento
    assert "cookies" not in evento["request"]
    assert evento["request"]["headers"]["User-Agent"] == "Browser di prova"
    spedito = str(evento)
    for riservato in (NOME, EMAIL, COOKIE, RETE):
        assert riservato not in spedito
