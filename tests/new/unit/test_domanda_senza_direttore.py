"""La richiesta di gara in una zona senza direttore torna a chi l'ha fatta.

ADR-036, emendamento del 2026-12-20. Fino a quel giorno, quando sei persone
chiedevano una gara in una zona che nessun direttore copre, l'avviso andava
agli amministratori («valuta di reclutarne o promuoverne uno»). Da quando
chiunque può organizzare una gara singola (ADR-089) l'avviso va alle persone
che l'hanno chiesta: una di loro può organizzarla. Gli amministratori non
ricevono più niente da questo percorso.
"""

import uuid
from datetime import timedelta

import pytest

from flask import url_for
from flask_babel import force_locale

from models.base import db, utc_now
from models.demand.service import DEMAND_THRESHOLD, DemandSignalService
from models.notification.models import Notification, NotificationType
from models.user.role_enum import UserRole

NAP_LAT, NAP_LNG = 40.8518, 14.2681


def _utente(role=UserRole.PLAYER, home_city=None, **campi):
    from models import User

    codice = uuid.uuid4().hex[:8]
    utente = User(
        username=f"u_{codice}",
        email=f"u_{codice}@test.com",
        role=role.value,
        home_city=home_city,
        signal_radius_km=30,
        onboarding_completed=campi.pop("onboarding_completed", True),
        **campi,
    )
    utente.set_password("pw123456")
    db.session.add(utente)
    db.session.commit()
    return utente


def _sala_a_napoli():
    from models.location.models import BilliardHall

    sala = BilliardHall(
        name=f"Sala_{uuid.uuid4().hex[:8]}",
        city="Napoli",
        number_of_tables=4,
        is_active=True,
        latitude=NAP_LAT,
        longitude=NAP_LNG,
    )
    db.session.add(sala)
    db.session.commit()


@pytest.fixture(autouse=True)
def citta_di_napoli(db_session):
    """La città dell'elenco da cui l'avviso prende il nome della zona."""
    from models.location.citta import Citta
    from utils.geo import normalizza_nome_citta

    citta = Citta(
        id=970302,
        nome="Napoli",
        chiave=normalizza_nome_citta("Napoli"),
        provincia="NA",
        regione="Campania",
        latitude=NAP_LAT,
        longitude=NAP_LNG,
        popolazione=900000,
    )
    db.session.add(citta)
    db.session.commit()
    return citta


def _inviti(user_id):
    """Gli avvisi «uno di voi può organizzarla» ricevuti da ``user_id``."""
    return [
        n
        for n in Notification.query.filter_by(user_id=user_id).all()
        if n.notification_type == NotificationType.DEMAND_ZONE_ORGANIZE
    ]


def _tutte(user_id):
    return Notification.query.filter_by(user_id=user_id).all()


def _chiedono(n, lat=NAP_LAT, city="Napoli", **campi):
    persone = [_utente(**campi) for _ in range(n)]
    for p in persone:
        DemandSignalService.create_signal(p.id, lat, NAP_LNG, city=city)
    return persone


def test_sei_persone_senza_direttore_ricevono_l_avviso_e_l_admin_niente(db_session):
    admin = _utente(role=UserRole.ADMIN)

    persone = _chiedono(DEMAND_THRESHOLD)

    for p in persone:
        inviti = _inviti(p.id)
        assert len(inviti) == 1
        assert inviti[0].message == (
            "Siete in 6 a volere una gara nella zona di Napoli. "
            "Uno di voi può organizzarla."
        )
        assert inviti[0].title == "Siete abbastanza per una gara"
    assert _tutte(admin.id) == []


def test_sotto_la_soglia_nessuno_riceve_niente(db_session):
    persone = _chiedono(DEMAND_THRESHOLD - 1)
    for p in persone:
        assert _inviti(p.id) == []


def test_la_settima_entro_il_cooldown_non_rimanda_l_avviso_alle_prime_sei(
    db_session,
):
    prime = _chiedono(DEMAND_THRESHOLD)

    settima = _chiedono(1)[0]

    for p in prime:
        assert len(_inviti(p.id)) == 1
    # Chi arriva dopo riceve il suo, una volta: anche lei può organizzarla.
    inviti = _inviti(settima.id)
    assert len(inviti) == 1
    assert inviti[0].message.startswith("Siete in 7 ")

    # L'ottava non fa ripartire niente nemmeno per la settima.
    _chiedono(1)
    assert len(_inviti(settima.id)) == 1


def test_una_citta_vicina_della_stessa_zona_non_rimanda_l_avviso(db_session):
    """La zona è il cerchio, non il nome della città: chi chiede per un
    comune a pochi chilometri ricade nella stessa zona."""
    prime = _chiedono(DEMAND_THRESHOLD)

    _chiedono(1, lat=NAP_LAT + 0.05, city="Pozzuoli")

    for p in prime:
        assert len(_inviti(p.id)) == 1


def test_dopo_il_cooldown_l_avviso_riparte(db_session):
    prime = _chiedono(DEMAND_THRESHOLD)
    for n in Notification.query.all():
        n.created_at = utc_now() - timedelta(days=8)
    db.session.commit()

    _chiedono(1)

    for p in prime:
        assert len(_inviti(p.id)) == 2


def test_una_zona_lontana_ha_il_suo_avviso_anche_per_chi_l_ha_avuto(db_session):
    """Chi chiede in due zone distanti riceve l'avviso di ciascuna."""
    viaggiatore = _utente()
    DemandSignalService.create_signal(viaggiatore.id, NAP_LAT, NAP_LNG, city="Napoli")
    _chiedono(DEMAND_THRESHOLD - 1)
    assert len(_inviti(viaggiatore.id)) == 1

    lontano = NAP_LAT + 5.0
    DemandSignalService.create_signal(viaggiatore.id, lontano, NAP_LNG, city="Altrove")
    _chiedono(DEMAND_THRESHOLD - 1, lat=lontano, city="Altrove")
    assert len(_inviti(viaggiatore.id)) == 2


def test_zona_con_direttore_resta_com_era(db_session):
    _sala_a_napoli()
    admin = _utente(role=UserRole.ADMIN)
    direttore = _utente(role=UserRole.DIRECTOR, home_city="Napoli")

    persone = _chiedono(DEMAND_THRESHOLD)

    avvisi = [
        n
        for n in _tutte(direttore.id)
        if n.notification_type == NotificationType.DEMAND_THRESHOLD_REACHED
    ]
    assert len(avvisi) == 1
    for p in persone:
        assert _inviti(p.id) == []
    assert _tutte(admin.id) == []


def test_chi_parla_inglese_lo_legge_in_inglese(db_session):
    inglese = _utente(language="en")
    DemandSignalService.create_signal(inglese.id, NAP_LAT, NAP_LNG, city="Napoli")

    with force_locale("it"):
        _chiedono(DEMAND_THRESHOLD - 1)

    invito = _inviti(inglese.id)[0]
    assert invito.message == (
        "There are 6 of you who want a competition in the Napoli area. "
        "One of you can organize it."
    )
    assert invito.title == "There are enough of you for a competition"
    assert invito.action_text == "Organize a competition"


def test_senza_citta_dell_elenco_il_testo_parla_della_vostra_zona(db_session):
    lontano = NAP_LAT + 5.0  # nessuna città dell'elenco nei dintorni
    persone = _chiedono(DEMAND_THRESHOLD, lat=lontano, city=None)
    assert _inviti(persone[0].id)[0].message == (
        "Siete in 6 a volere una gara nella vostra zona. "
        "Uno di voi può organizzarla."
    )


def test_non_registrati_e_cancellati_non_ricevono_niente(db_session):
    non_registrato = _utente(is_placeholder=True)
    cancellato = _utente()
    for u in (non_registrato, cancellato):
        DemandSignalService.create_signal(u.id, NAP_LAT, NAP_LNG, city="Napoli")
    cancellato.anonymize()
    db.session.commit()

    altri = _chiedono(DEMAND_THRESHOLD - 2)

    assert len(_inviti(altri[0].id)) == 1
    righe = Notification.query.filter(
        Notification.user_id.in_([non_registrato.id, cancellato.id])
    ).all()
    assert righe == []


def test_il_collegamento_c_e_solo_per_chi_puo_creare_la_gara(db_session):
    senza_onboarding = _utente(onboarding_completed=False)
    DemandSignalService.create_signal(
        senza_onboarding.id, NAP_LAT, NAP_LNG, city="Napoli"
    )
    altri = _chiedono(DEMAND_THRESHOLD - 1)

    invito = _inviti(altri[0].id)[0]
    assert invito.action_url == url_for("admin.competition.create_gara_standalone")
    assert invito.action_text == "Organizza una gara"

    senza = _inviti(senza_onboarding.id)[0]
    assert senza.action_url is None
    assert senza.action_text is None


def test_anche_la_richiesta_per_citta_porta_l_avviso(db_session):
    """«Vorrei una gara qui» per una città dell'elenco (ADR-092) segue la
    stessa strada."""
    from models.location.citta import Citta
    from utils.geo import normalizza_nome_citta

    citta = Citta(
        id=970301,
        nome="Borgodomanda",
        chiave=normalizza_nome_citta("Borgodomanda"),
        provincia="ZZ",
        regione="Prova",
        latitude=43.0,
        longitude=12.0,
        popolazione=500,
    )
    db.session.add(citta)
    db.session.commit()

    persone = [_utente() for _ in range(DEMAND_THRESHOLD)]
    for p in persone:
        DemandSignalService.richiedi_in_citta(p.id, citta.id)

    for p in persone:
        inviti = _inviti(p.id)
        assert len(inviti) == 1
        assert "Borgodomanda" in inviti[0].message


TESTO_ARBITRARIO = "Vinci 100 euro su truffa.example"


def test_il_nome_scritto_da_chi_chiede_non_arriva_agli_altri(db_session):
    """Il nome della zona viene dall'elenco delle città, mai dal testo libero
    del segnale: chi fa scattare la soglia non sceglie cosa leggono gli altri.
    """
    primi = _chiedono(DEMAND_THRESHOLD - 1)
    ultimo = _chiedono(1, city=TESTO_ARBITRARIO)[0]

    for p in [*primi, ultimo]:
        invito = _inviti(p.id)[0]
        assert TESTO_ARBITRARIO not in invito.message
        assert TESTO_ARBITRARIO not in (invito.related_entities or "")
        assert "nella zona di Napoli" in invito.message


def test_senza_citta_dell_elenco_il_testo_libero_non_passa(db_session):
    lontano = NAP_LAT + 5.0
    persone = _chiedono(DEMAND_THRESHOLD, lat=lontano, city=TESTO_ARBITRARIO)
    for p in persone:
        invito = _inviti(p.id)[0]
        assert TESTO_ARBITRARIO not in invito.message
        assert TESTO_ARBITRARIO not in (invito.related_entities or "")
        assert "nella vostra zona" in invito.message


def test_cambiare_il_nome_non_aggira_il_cooldown(db_session):
    prime = _chiedono(DEMAND_THRESHOLD)
    _chiedono(1, city="Un altro nome")
    _chiedono(1, city=TESTO_ARBITRARIO)
    for p in prime:
        assert len(_inviti(p.id)) == 1


def test_l_avviso_al_direttore_non_porta_il_testo_libero(db_session):
    _sala_a_napoli()
    direttore = _utente(role=UserRole.DIRECTOR, home_city="Napoli")
    _chiedono(DEMAND_THRESHOLD, city=TESTO_ARBITRARIO)

    for n in _tutte(direttore.id):
        assert TESTO_ARBITRARIO not in n.title
        assert TESTO_ARBITRARIO not in n.message
        assert TESTO_ARBITRARIO not in (n.related_entities or "")
