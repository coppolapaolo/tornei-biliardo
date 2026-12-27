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

import sentry_sdk
from flask import Flask, request
from sqlalchemy import create_engine, text

from config import ProductionConfig
from tests.new.unit.glitchtip_armato import Registratore, opzioni_sentry

NOME = "Nome-Riservato"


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
    registratore = Registratore()
    opzioni = opzioni_sentry()
    web = _app_che_fallisce_scrivendo(logga)
    scope_globale = sentry_sdk.get_global_scope()
    client_prima = scope_globale.client
    sentry_sdk.init(**dict(opzioni, transport=registratore))
    try:
        web.test_client().post("/registrati", data={"first_name": NOME})
        sentry_sdk.get_client().close()
    finally:
        scope_globale.set_client(client_prima)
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
