"""Regression: GlitchTip non riceve le sessioni, che non sa gestire.

Di default `sentry_sdk` conta le richieste servite e le spedisce come busta
`sessions` (release health). GlitchTip non le implementa — issue #206 del
backend, dove il consiglio è proprio `auto_session_tracking=False` — quindi
ogni invio è traffico verso `/envelope/` che non porta niente. Nell'error log
di produzione del 2026-09-14 i `Retrying ... SSLEOFError ... /envelope/`
compaiono tutto il giorno: le sessioni ne sono la probabile origine, non
provata busta per busta.

Il test non guarda solo il parametro: arma l'SDK con le opzioni vere di
`create_app`, fa passare una richiesta riuscita da un'app Flask e controlla
cosa arriva al trasporto.
"""

from flask import Flask

from tests.new.unit.glitchtip_armato import sdk_armato


def test_una_richiesta_riuscita_non_spedisce_sessioni():
    web = Flask("prova_sessioni")

    @web.route("/")
    def home():
        return "ok"

    # Le sessioni si accumulano e partono alla chiusura del client, che
    # `sdk_armato` fa all'uscita: prima il test passerebbe comunque.
    with sdk_armato() as registratore:
        assert web.test_client().get("/").status_code == 200

    tipi = {item.type for busta in registratore.buste for item in busta.items}
    assert not tipi & {"session", "sessions"}, tipi
