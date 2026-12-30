"""Unire due sale, e cancellare quelle mai usate (ADR-130).

* Tutto ciò che riguarda il doppione passa alla sala che resta.
* La scheda della sala che resta non cambia.
* Una sala a cui si appoggia qualcosa non si cancella.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from models import BilliardHall, User
from models.base import db, utc_now
from models.campionato.models import Campionato
from models.competition.models import Gara
from models.exceptions import ConflictError, PermissionDeniedError, ValidationError
from models.individual_match.models import IndividualMatch
from models.location import gestione, scheda
from models.location.models import UserLocationAvailability
from models.location.services import LocationService
from models.location.unione import (
    ACCESSORIE,
    USO_DELLA_TABELLA,
    Uso,
    altre_sale,
    cancella,
    unisci,
    usi_della_sala,
)
from models.notification.models import Notification
from models.segnalazione.models import Motivo, SegnalazioneContenuto, TipoContenuto
from models.shared.riferimenti import colonne_verso
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.storia.models import SettingsChangeAction
from models.storia.service import StoriaModificheService
from models.user.role_enum import UserRole

pytestmark = pytest.mark.unit


def _utente(role=UserRole.PLAYER.value) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(username=f"uni_{sigla}", email=f"uni_{sigla}@test.com", role=role)
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _salva(oggetto):
    db.session.add(oggetto)
    db.session.commit()
    return oggetto


def _sala(nome: str, **campi) -> BilliardHall:
    return _salva(BilliardHall(name=nome, **campi))


def _gara(**campi) -> Gara:
    return _salva(
        Gara(
            number=1,
            name="G",
            date=date(2026, 3, 1),
            status=GaraStatus.COMPLETED.value,
            distance=5,
            discipline=Discipline.EIGHT_BALL.value,
            rounds_count=3,
            **campi,
        )
    )


@pytest.fixture
def admin(db_session) -> User:
    return _utente(UserRole.ADMIN.value)


@pytest.fixture
def ufficiale(db_session) -> BilliardHall:
    return _sala(f"stella {uuid.uuid4().hex[:6]}", city="Udine", number_of_tables=7)


@pytest.fixture
def doppione(ufficiale) -> BilliardHall:
    return _sala(ufficiale.name.title(), is_active=False, number_of_tables=4)


# ── la mappa ─────────────────────────────────────────────────────────────────


def test_ogni_tabella_che_punta_a_una_sala_ha_un_nome(app):
    """Una tabella nuova va detta a chi legge, o messa fra le accessorie."""
    chiavi = {t.name for t, _c in colonne_verso(BilliardHall.__table__)}
    per_nome = {t.name for t in db.metadata.sorted_tables if "location" in t.c}
    assert chiavi | per_nome == set(USO_DELLA_TABELLA) | ACCESSORIE


# ── unire ────────────────────────────────────────────────────────────────────


def test_gare_sfide_e_campionati_passano_alla_sala_che_resta(
    admin, ufficiale, doppione
):
    a, b = _utente(), _utente()
    gara = _gara(billiard_hall_id=doppione.id, location=doppione.name)
    cancellata = _gara(
        billiard_hall_id=doppione.id, location=doppione.name, deleted_at=utc_now()
    )
    campionato = _salva(
        Campionato(
            name="C",
            campionato_type="random",
            planned_gare_count=3,
            default_venue_id=doppione.id,
        )
    )
    sfida = _salva(
        IndividualMatch(
            player1_id=a.id,
            player2_id=b.id,
            billiard_hall_id=doppione.id,
            location=doppione.name,
            scheduled_at=utc_now(),
            discipline=Discipline.EIGHT_BALL.value,
            distance=5,
            status=MatchStatus.CONFIRMED_BY_BOTH.value,
        )
    )
    ids = gara.id, cancellata.id, campionato.id, sfida.id
    vecchio, nome = doppione.id, ufficiale.name
    assert usi_della_sala(doppione) == {Uso.GARE: 2, Uso.CAMPIONATI: 1, Uso.SFIDE: 1}

    unisci(doppione.id, ufficiale.id, admin)

    assert db.session.get(BilliardHall, vecchio) is None
    gara, campionato, sfida = (
        db.session.get(Gara, ids[0]),
        db.session.get(Campionato, ids[2]),
        db.session.get(IndividualMatch, ids[3]),
    )
    assert (gara.billiard_hall_id, gara.location) == (ufficiale.id, nome)
    assert (sfida.billiard_hall_id, sfida.location) == (ufficiale.id, nome)
    assert campionato.default_venue_id == ufficiale.id
    righe = db.session.execute(
        db.select(Gara.__table__.c.billiard_hall_id).where(
            Gara.__table__.c.id == ids[1]
        )
    ).scalar_one()
    assert righe == ufficiale.id


def test_una_gara_vecchia_ha_solo_il_nome(admin, ufficiale, doppione):
    vecchia = _gara(location=doppione.name)
    assert usi_della_sala(doppione) == {Uso.GARE: 1}
    unisci(doppione.id, ufficiale.id, admin)
    assert db.session.get(Gara, vecchia.id).location == ufficiale.name


def test_il_solo_nome_non_decide_fra_due_sale_uguali(admin, ufficiale, doppione):
    _sala(doppione.name, city="Milano")
    vecchia = _gara(location=doppione.name)
    prima = vecchia.location
    unisci(doppione.id, ufficiale.id, admin)
    assert db.session.get(Gara, vecchia.id).location == prima


def test_la_scheda_che_resta_non_cambia_e_l_unione_resta_scritta(
    admin, ufficiale, doppione
):
    nome = doppione.name
    LocationService.update_billiard_hall(doppione.id, autore=admin, phone="0432")
    prima = scheda.campi_della_scheda(ufficiale)
    unisci(doppione.id, ufficiale.id, admin)
    assert scheda.campi_della_scheda(ufficiale) == prima
    (voce,) = scheda.storia_della_scheda(ufficiale.id)
    assert voce.action == SettingsChangeAction.UNIONE
    assert voce.author_id == admin.id
    assert [(r.field, r.old_value) for r in voce.fields] == [("sala_unita", nome)]


def test_la_storia_di_una_gara_cita_la_sala_che_resta(admin, ufficiale, doppione):
    gara = _gara()
    StoriaModificheService.registra(
        cambi={"billiard_hall_id": (None, doppione.id), "distance": (5, doppione.id)},
        gara_id=gara.id,
        autore=admin,
    )
    numero = str(doppione.id)
    assert usi_della_sala(doppione) == {Uso.STORIA: 1}
    unisci(doppione.id, ufficiale.id, admin)
    (voce,) = StoriaModificheService.voci_della_gara(gara.id)
    assert {r.field: r.new_value for r in voce.fields} == {
        "billiard_hall_id": str(ufficiale.id),
        "distance": numero,
    }


def test_chi_giocava_in_tutte_e_due_ha_una_disponibilita_sola(
    admin, ufficiale, doppione
):
    tutte, solo_li = _utente(), _utente()
    for chi, sala in ((tutte, ufficiale), (tutte, doppione), (solo_li, doppione)):
        LocationService.set_user_availability(chi.id, sala.id)
    unisci(doppione.id, ufficiale.id, admin)
    for chi in (tutte, solo_li):
        (riga,) = UserLocationAvailability.query.filter_by(user_id=chi.id).all()
        assert riga.billiard_hall_id == ufficiale.id


def test_il_gestore_passa_se_la_sala_non_ne_ha_uno(admin, ufficiale, doppione):
    anna = _utente()
    doppione.is_active = True
    db.session.commit()
    gestione.chiedi_gestione(anna.id, doppione.id)
    unisci(doppione.id, ufficiale.id, admin)
    assert gestione.gestore_di(ufficiale.id).id == anna.id


def test_fra_due_gestori_resta_quello_della_sala_che_resta(admin, ufficiale, doppione):
    anna, bruno = _utente(), _utente()
    doppione.is_active = True
    db.session.commit()
    gestione.chiedi_gestione(anna.id, ufficiale.id)
    gestione.chiedi_gestione(bruno.id, doppione.id)
    unisci(doppione.id, ufficiale.id, admin)
    assert gestione.gestore_di(ufficiale.id).id == anna.id
    assert Notification.query.filter_by(user_id=bruno.id).count() == 1
    assert Notification.query.filter_by(user_id=anna.id).count() == 0


def test_chi_non_puo_e_che_cosa_non_si_unisce(admin, ufficiale, doppione):
    with pytest.raises(PermissionDeniedError):
        unisci(doppione.id, ufficiale.id, _utente(UserRole.DIRECTOR.value))
    with pytest.raises(ValidationError):
        unisci(ufficiale.id, ufficiale.id, admin)
    assert db.session.get(BilliardHall, doppione.id) is not None


def test_fra_le_altre_sale_prima_quelle_attive(ufficiale, doppione):
    terza = _sala("Aaa spenta", is_active=False)
    altre = altre_sale(doppione)
    assert doppione not in altre
    assert altre.index(ufficiale) < altre.index(terza)


# ── cancellare ───────────────────────────────────────────────────────────────


def test_una_sala_mai_usata_si_cancella_con_cio_che_parla_di_lei(admin, doppione):
    chi = _utente()
    LocationService.set_user_availability(chi.id, doppione.id)
    LocationService.update_billiard_hall(doppione.id, autore=admin, phone="0432")
    _salva(
        SegnalazioneContenuto(
            tipo=TipoContenuto.SALA.value,
            contenuto_id=doppione.id,
            user_id=chi.id,
            motivo=Motivo.NON_ESISTE.value,
        )
    )
    sala_id, nome = doppione.id, doppione.name
    assert usi_della_sala(doppione) == {}

    assert cancella(sala_id, admin) == nome

    assert db.session.get(BilliardHall, sala_id) is None
    assert scheda.storia_della_scheda(sala_id) == []
    assert UserLocationAvailability.query.filter_by(user_id=chi.id).count() == 0
    assert SegnalazioneContenuto.query.filter_by(contenuto_id=sala_id).count() == 0


def test_una_sala_dove_si_e_giocato_non_si_cancella(admin, doppione):
    _gara(billiard_hall_id=doppione.id)
    with pytest.raises(ConflictError):
        cancella(doppione.id, admin)
    assert db.session.get(BilliardHall, doppione.id) is not None


def test_cancella_solo_un_amministratore(doppione):
    with pytest.raises(PermissionDeniedError):
        cancella(doppione.id, _utente())
