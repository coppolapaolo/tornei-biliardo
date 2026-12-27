"""Chi gestisce una sala, e la storia della sua scheda (ADR-102).

* Una sala senza gestore è di chi dice di gestirla, da subito.
* Se un gestore c'è, la richiesta va a lui, che la passa o rifiuta.
* L'amministratore resta il rimedio, non un passaggio.
* Ogni modifica alla scheda resta scritta: chi, quando, che cosa.
"""

from __future__ import annotations

import uuid

import pytest

from models import BilliardHall, User
from models.base import db
from models.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from models.identita.eliminazione_service import EliminazioneService
from models.location import gestione, scheda
from models.location.services import LocationService
from models.notification.models import Notification
from models.status_enum import VenueManagerRequestStatus as Stato
from models.storia.etichette import etichetta, valore
from models.user.role_enum import UserRole

pytestmark = pytest.mark.unit


def _utente(role=UserRole.PLAYER.value) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(username=f"gest_{sigla}", email=f"gest_{sigla}@test.com", role=role)
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _avvisi(utente: User) -> list[Notification]:
    return Notification.query.filter_by(user_id=utente.id).all()


@pytest.fixture
def sala(db_session) -> BilliardHall:
    s = BilliardHall(name=f"Sala {uuid.uuid4().hex[:6]}", city="Udine")
    db.session.add(s)
    db.session.commit()
    return s


@pytest.fixture
def anna(db_session) -> User:
    return _utente()


@pytest.fixture
def bruno(db_session) -> User:
    return _utente()


@pytest.fixture
def admin(db_session) -> User:
    return _utente(UserRole.ADMIN.value)


# ── una sala libera ─────────────────────────────────────────────────────────


def test_una_sala_senza_gestore_si_prende_subito(sala, anna, admin):
    richiesta = gestione.chiedi_gestione(anna.id, sala.id)

    assert richiesta.status == Stato.APPROVED.value
    assert gestione.gestore_di(sala.id) == anna
    assert gestione.gestori_per_sala()[sala.id] == anna
    assert anna.can_manage_venue(sala.id)
    # Nessuno deve fare niente, quindi nessuno riceve un avviso.
    assert _avvisi(admin) == []


@pytest.mark.parametrize("spenta", [True, False])
def test_una_sala_che_non_c_e_non_si_gestisce(sala, anna, spenta):
    if spenta:
        sala.is_active = False
        db.session.commit()
    with pytest.raises(NotFoundError):
        gestione.chiedi_gestione(anna.id, sala.id if spenta else 999999)


def test_chi_la_gestisce_non_la_chiede(sala, anna):
    gestione.chiedi_gestione(anna.id, sala.id)
    with pytest.raises(ConflictError):
        gestione.chiedi_gestione(anna.id, sala.id)


# ── una sala che ha un gestore ──────────────────────────────────────────────


@pytest.fixture
def richiesta(sala, anna, bruno):
    """Anna gestisce la sala, Bruno la chiede."""
    gestione.chiedi_gestione(anna.id, sala.id)
    return gestione.chiedi_gestione(bruno.id, sala.id, " è mia da gennaio ")


def test_la_richiesta_va_al_gestore(sala, anna, bruno, admin, richiesta):
    assert richiesta.status == Stato.PENDING.value
    assert gestione.gestore_di(sala.id) == anna
    assert gestione.richieste_in_attesa(sala.id) == [richiesta]
    assert gestione.richiesta_in_attesa_di(bruno.id, sala.id) == richiesta

    (avviso,) = _avvisi(anna)
    assert bruno.username in avviso.message
    assert "è mia da gennaio" in avviso.message
    assert avviso.action_url == f"/admin/venues/{sala.id}#gestione"
    assert _avvisi(admin) == []


def test_non_si_chiede_due_volte(sala, bruno, richiesta):
    with pytest.raises(ConflictError):
        gestione.chiedi_gestione(bruno.id, sala.id)


def test_il_gestore_passa_la_sala(sala, anna, bruno, richiesta):
    gestione.rispondi(richiesta.id, anna, accetta=True)

    assert gestione.gestore_di(sala.id) == bruno
    assert not anna.can_manage_venue(sala.id)
    assert richiesta.processed_at is not None
    assert "Approvata" in _avvisi(bruno)[-1].title
    # Ha deciso lei: non le si dice che le è stata revocata.
    assert len(_avvisi(anna)) == 1


def test_il_gestore_rifiuta_e_si_puo_richiedere(sala, anna, bruno, richiesta):
    gestione.rispondi(richiesta.id, anna, accetta=False, nota="la gestisco io")

    assert gestione.gestore_di(sala.id) == anna
    assert richiesta.processed_at is not None
    assert "la gestisco io" in _avvisi(bruno)[-1].message
    # Una riga per persona e per sala: la seconda volta si riusa.
    assert gestione.chiedi_gestione(bruno.id, sala.id).id == richiesta.id
    assert richiesta.status == Stato.PENDING.value
    assert richiesta.processed_at is None and richiesta.admin_notes is None


def test_gli_altri_non_rispondono(sala, bruno, richiesta):
    with pytest.raises(PermissionDeniedError):
        gestione.rispondi(richiesta.id, bruno, accetta=True)
    with pytest.raises(PermissionDeniedError):
        gestione.togli_gestore(sala.id, bruno)


def test_si_risponde_una_volta_sola(anna, richiesta):
    gestione.rispondi(richiesta.id, anna, accetta=False)
    with pytest.raises(ConflictError):
        gestione.rispondi(richiesta.id, anna, accetta=True)


def test_l_amministratore_passa_la_sala_e_il_gestore_lo_sa(
    sala, anna, bruno, admin, richiesta
):
    gestione.rispondi(richiesta.id, admin, accetta=True)

    assert gestione.gestore_di(sala.id) == bruno
    assert "Revocata" in _avvisi(anna)[-1].title


def test_annulla_solo_chi_ha_chiesto(anna, bruno, richiesta):
    with pytest.raises(PermissionDeniedError):
        gestione.annulla_richiesta(richiesta.id, anna)
    assert (
        gestione.annulla_richiesta(richiesta.id, bruno).status == Stato.CANCELLED.value
    )


# ── lasciare la sala ────────────────────────────────────────────────────────


def test_il_gestore_lascia_e_chi_aspettava_la_prende(sala, anna, bruno, richiesta):
    gestione.togli_gestore(sala.id, anna)
    assert gestione.gestore_di(sala.id) is None

    assert gestione.chiedi_gestione(bruno.id, sala.id).status == Stato.APPROVED.value
    assert gestione.gestore_di(sala.id) == bruno


def test_l_amministratore_toglie_un_gestore_finto(sala, anna, admin):
    gestione.chiedi_gestione(anna.id, sala.id)
    gestione.togli_gestore(sala.id, admin)

    assert gestione.gestore_di(sala.id) is None
    assert "revocata" in _avvisi(anna)[-1].message
    with pytest.raises(NotFoundError):
        gestione.togli_gestore(sala.id, admin)


def test_chi_elimina_l_account_libera_la_sala(sala, anna, bruno, richiesta):
    EliminazioneService.anonimizza(bruno.id)
    assert gestione.richieste_in_attesa(sala.id) == []

    EliminazioneService.anonimizza(anna.id)
    assert gestione.gestore_di(sala.id) is None


# ── la storia della scheda ──────────────────────────────────────────────────


def test_la_correzione_resta_scritta(sala, anna, bruno):
    gestione.chiedi_gestione(anna.id, sala.id)
    LocationService.update_billiard_hall(
        sala.id, autore=anna, phone="0432 1", servizi=["Bar", "WiFi"]
    )

    voce = scheda.ultima_modifica(sala.id)
    assert voce is not None
    assert (voce.author_id, voce.author_role) == (anna.id, "gestore")
    assert {r.field: (r.old_value, r.new_value) for r in voce.fields} == {
        "phone": ("", "0432 1"),
        "servizi": ("", "Bar, WiFi"),
    }


def test_chi_ha_solo_aggiunto_la_sala_non_e_un_direttore(sala, anna):
    LocationService.update_billiard_hall(sala.id, autore=anna, phone="1")
    voce = scheda.ultima_modifica(sala.id)
    assert voce is not None and voce.author_role is None


def test_salvare_senza_cambiare_non_lascia_traccia(sala, anna):
    LocationService.update_billiard_hall(sala.id, autore=anna, city=sala.city)
    assert scheda.ultima_modifica(sala.id) is None


def test_ogni_comando_della_scheda_lascia_una_voce(sala, admin):
    LocationService.set_venue_verified(sala.id, True, admin)
    LocationService.set_venue_active(sala.id, False, admin)
    LocationService.update_venue_table_numbers(sala.id, "A, B", admin)
    LocationService.update_venue_photo(sala.id, "static/uploads/x.jpg", admin)

    voci = scheda.storia_della_scheda(sala.id)
    assert [[r.field for r in v.fields] or v.action for v in reversed(voci)] == [
        ["verified"],
        ["is_active"],
        ["numeri_tavoli"],
        "foto",
    ]


def test_la_storia_dice_chi_gestiva_e_chi_gestisce(sala, anna, bruno, richiesta):
    gestione.rispondi(richiesta.id, anna, accetta=True)
    passaggio, inizio = scheda.storia_della_scheda(sala.id)

    (riga,) = passaggio.fields
    assert etichetta(riga.field) == "Gestore"
    assert valore(riga.field, riga.old_value) == anna.username
    assert valore(riga.field, riga.new_value) == bruno.username
    assert valore("gestore", inizio.fields[0].old_value) == "nessuno"


def test_ogni_voce_della_scheda_ha_un_nome(sala):
    senza = [c for c in scheda.campi_della_scheda(sala) if etichetta(c) == c]
    assert senza == []


# ── ciò che la scheda conserva ──────────────────────────────────────────────


def test_i_servizi_non_cancellano_tavoli_e_foto(sala, anna):
    LocationService.update_venue_table_numbers(sala.id, "1, 2, A", anna)
    LocationService.update_venue_photo(sala.id, "static/uploads/x.jpg", anna)

    for servizi in (["Bar"], []):
        LocationService.update_billiard_hall(sala.id, autore=anna, servizi=servizi)
        assert sala.servizi == servizi
        assert sala.numeri_tavoli == "1, 2, A"
        assert sala.foto == "uploads/x.jpg"

    LocationService.update_venue_table_numbers(sala.id, "", anna)
    assert sala.numeri_tavoli is None


def test_gli_orari_restano_come_sono_stati_scritti(sala, anna):
    testo = "Lunedì: 15:00-24:00\nMartedì: Chiuso"
    LocationService.update_billiard_hall(sala.id, autore=anna, business_hours=testo)
    assert sala.orari == sala.business_hours == testo


def test_gli_orari_avvolti_dai_vecchi_salvataggi_si_leggono(sala):
    import json

    sala.business_hours = json.dumps(json.dumps("Lunedì: 15:00"))
    assert sala.orari == "Lunedì: 15:00"
    sala.business_hours = '"Il Biliardo" apre alle 15'
    assert sala.orari == '"Il Biliardo" apre alle 15'
