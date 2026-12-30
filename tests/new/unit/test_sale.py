"""Le regole delle sale (ADR-102).

* Una sala nuova è attiva da subito e la possono scegliere tutti.
* Una sala è un nome più una città: del nome contano solo lettere e cifre.
* Fra le vicine compare quando ci si è giocato.
* La scheda la corregge chi l'ha aggiunta, finché non c'è un gestore.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from models import BilliardHall, User
from models.base import db, utc_now
from models.competition.models import Gara
from models.individual_match.models import IndividualMatch
from models.location.sale import (
    elenco_per_i_moduli,
    trova_o_aggiungi,
    trova_sala,
    verifica_nome_e_citta,
)
from models.location.vicino import luoghi_delle_sale
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import VenueManagement
from models.user.role_enum import UserRole

pytestmark = pytest.mark.unit


def _utente(role=UserRole.PLAYER.value) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(username=f"sala_{sigla}", email=f"sala_{sigla}@test.com", role=role)
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _sala(nome="Centrale", citta="Udine", autore=None, **campi) -> BilliardHall:
    s = BilliardHall(
        name=nome, city=citta, added_by_id=autore.id if autore else None, **campi
    )
    db.session.add(s)
    db.session.commit()
    return s


@pytest.fixture
def autore(db_session):
    return _utente()


# ── una sala nuova ───────────────────────────────────────────────────────────


def test_la_sala_nuova_si_sceglie_subito(autore):
    indicata = trova_o_aggiungi("Sala Nuova", "Udine", "3", autore.id)
    # Il salvataggio è concluso: un errore dopo non lascia una sala a metà.
    db.session.rollback()
    db.session.expire_all()

    assert indicata is not None and indicata.nuova
    sala = indicata.sala
    assert (sala.is_active, sala.verified) == (True, False)
    assert (sala.city, sala.added_by_id) == ("Udine", autore.id)
    assert sala.get_table_names() == ["1", "2", "3"]
    assert [s.etichetta for s in elenco_per_i_moduli()] == ["Sala Nuova"]


def test_i_tavoli_elencati_restano_con_il_loro_nome(autore):
    indicata = trova_o_aggiungi("Sala Nuova", "Udine", "Rosso, Verde", autore.id)
    assert indicata and indicata.sala.get_table_names() == ["Rosso", "Verde"]


def test_senza_tavoli_la_sala_nasce_lo_stesso(autore):
    indicata = trova_o_aggiungi("Sala Nuova", "Udine", "", autore.id)
    assert indicata and indicata.nuova
    assert indicata.sala.number_of_tables is None


def test_senza_nome_nessuna_sala(autore):
    assert trova_o_aggiungi("   ", "Udine", "3", autore.id) is None
    assert BilliardHall.query.count() == 0


# ── nome più città ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "nome", ["Bar Sport", "bar  sport ", "BARSPORT", "Bar-Sport", "Bàr Sport'"]
)
def test_contano_solo_lettere_e_cifre(autore, nome):
    esistente = _sala("Bar Sport", "Udine")
    indicata = trova_o_aggiungi(nome, "udine", "3", autore.id)
    assert indicata and indicata.sala.id == esistente.id and not indicata.nuova


def test_lo_stesso_nome_in_un_altra_citta_e_un_altra_sala(autore):
    udine = _sala("Bar Sport", "Udine")
    indicata = trova_o_aggiungi("Bar Sport", "Milano", "3", autore.id)
    assert indicata and indicata.nuova and indicata.sala.id != udine.id


def test_una_sala_senza_citta_prende_quella_indicata(autore):
    senza = _sala("Bar Sport", None)
    indicata = trova_o_aggiungi("Bar Sport", "Udine", "", autore.id)
    assert indicata and not indicata.nuova and indicata.sala.id == senza.id
    assert senza.city == "Udine"


def test_gli_omonimi_si_distinguono_nell_elenco_e_si_rileggono(db_session):
    udine, milano = _sala("Bar Sport", "Udine"), _sala("Bar Sport", "Milano")
    _sala("Unica", "Roma")

    etichette = {s.id: s.etichetta for s in elenco_per_i_moduli()}
    assert etichette[udine.id] == "Bar Sport (Udine)"
    assert "Unica" in etichette.values()
    for sala in (udine, milano):
        trovata = trova_sala(etichette[sala.id])
        assert trovata is not None and trovata.id == sala.id


def test_il_nome_intero_vince_sul_nome_con_la_citta(db_session):
    _sala("Stella", "Udine")
    intera = _sala("Stella Udine", "Udine")
    trovata = trova_sala("Stella Udine", "Udine")
    assert trovata is not None and trovata.id == intera.id


def test_fra_due_sale_uguali_vince_quella_attiva(db_session):
    _sala("Bar Sport", "Udine", is_active=False)
    attiva = _sala("Bar Sport", "Udine")
    trovata = trova_sala("Bar Sport", "Udine")
    assert trovata is not None and trovata.id == attiva.id


def test_correggendo_non_si_crea_un_doppione(db_session):
    _sala("Bar Sport", "Udine")
    altra = _sala("Bar Sport", "Milano")
    with pytest.raises(ValueError):
        verifica_nome_e_citta("bar sport", "Udine", altra)
    # Nome e città di prima: niente da controllare, nemmeno se è un doppione.
    verifica_nome_e_citta("Bar Sport", "Milano", altra)


# ── fra le vicine ────────────────────────────────────────────────────────────


def _gara(sala, status, **campi) -> None:
    db.session.add(
        Gara(
            name="Gara",
            number=1,
            date=date.today(),
            discipline=Discipline.NINE_BALL.value,
            status=status,
            distance=5,
            is_race_to=True,
            billiard_hall_id=sala.id,
            **campi,
        )
    )
    db.session.commit()


def _sfida(sala, status) -> None:
    db.session.add(
        IndividualMatch(
            player1_id=_utente().id,
            player2_id=_utente().id,
            discipline=Discipline.NINE_BALL.value,
            distance=5,
            location=sala.name,
            billiard_hall_id=sala.id,
            status=status,
            scheduled_at=utc_now(),
        )
    )
    db.session.commit()


@pytest.mark.parametrize(
    "prepara, si_vede",
    [
        (lambda s: None, False),
        (lambda s: _gara(s, GaraStatus.INSCRIPTION.value), False),
        (lambda s: _gara(s, GaraStatus.CANCELLED.value), False),
        (lambda s: _gara(s, GaraStatus.COMPLETED.value, is_prova=True), False),
        (lambda s: _gara(s, GaraStatus.COMPLETED.value), True),
        (lambda s: _sfida(s, MatchStatus.IN_PROGRESS.value), False),
        (lambda s: _sfida(s, MatchStatus.CONFIRMED_BY_BOTH.value), True),
    ],
    ids=[
        "mai",
        "gara-aperta",
        "gara-annullata",
        "gara-di-prova",
        "gara-conclusa",
        "sfida-in-corso",
        "sfida-confermata",
    ],
)
def test_fra_le_vicine_quando_ci_si_e_giocato(autore, prepara, si_vede):
    sala = _sala(autore=autore)
    prepara(sala)
    assert (sala.id in luoghi_delle_sale()) is si_vede
    # La posizione c'è comunque: serve a mostrare le sue gare.
    assert sala.id in luoghi_delle_sale(solo_vicine=False)


def test_vicine_da_subito_le_verificate_e_quelle_dell_amministratore(autore):
    verificata = _sala("Verificata", autore=autore, verified=True)
    dell_admin = _sala("Dell'admin")
    spenta = _sala("Spenta", verified=True, is_active=False)
    vicine = luoghi_delle_sale()
    assert verificata.id in vicine and dell_admin.id in vicine
    assert spenta.id not in vicine


# ── chi corregge la scheda ───────────────────────────────────────────────────


def test_corregge_chi_l_ha_aggiunta_finche_non_c_e_un_gestore(autore):
    sala = _sala(autore=autore)
    altri, gestore = _utente(), _utente()
    assert autore.can_edit_venue(sala.id)
    assert not altri.can_edit_venue(sala.id)
    assert not autore.can_manage_venue(sala.id)

    db.session.add(
        VenueManagement(
            venue_id=sala.id,
            user_id=gestore.id,
            assigned_by_id=gestore.id,
            is_active=True,
        )
    )
    db.session.commit()
    assert not autore.can_edit_venue(sala.id)
    assert gestore.can_edit_venue(sala.id)
