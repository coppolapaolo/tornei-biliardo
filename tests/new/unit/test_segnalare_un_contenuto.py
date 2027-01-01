"""«Segnala» su sale, gare, esercizi e nomi (ADR-109).

* Tre persone diverse nascondono un contenuto; una stessa persona conta una volta.
* Chi lo cura lo rimette in vista, correggendolo o dicendo che è a posto.
* La seconda volta decide un amministratore.
* «È illegale» arriva subito all'amministratore, anche senza un account.
"""

from __future__ import annotations

import uuid
import warnings
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import SAWarning

from models import BilliardHall, User
from models.base import db, utc_now
from models.challenge.catalog_view import CatalogFilter, build_catalog
from models.challenge.models import Challenge
from models.challenge.services import ChallengeService
from models.competition.in_elenco import gara_in_elenco
from models.competition.models import Gara, Inscription
from models.exceptions import ConflictError, PermissionDeniedError, ValidationError
from models.kpi.calendario import giorno_locale, lunedi
from models.kpi.disturbi import disturbi
from models.location.sale import sale_attive
from models.location.scheda import modifica_tracciata
from models.notification.models import Notification
from models.segnalazione import service
from models.segnalazione.models import Motivo, SegnalazioneContenuto, TipoContenuto
from models.segnalazione.visibilita import e_nascosto
from models.user.profile_service import UserProfileService
from models.user.role_enum import UserRole
from models.user.services import UserService

pytestmark = pytest.mark.unit

SALA, GARA = TipoContenuto.SALA, TipoContenuto.GARA
ESERCIZIO, NOME = TipoContenuto.ESERCIZIO, TipoContenuto.NOME


def _utente(role=UserRole.PLAYER.value, verificato=True) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(
        username=f"segn_{sigla}",
        email=f"segn_{sigla}@test.com",
        role=role,
        is_verified=verificato,
    )
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _segnalano(tipo, contenuto_id, quante=3, motivo=Motivo.OFFENSIVO) -> None:
    for _ in range(quante):
        service.segnala(tipo, contenuto_id, motivo.value, chi=_utente(), testo="testo")


def _avvisi(utente: User) -> list[Notification]:
    return Notification.query.filter_by(user_id=utente.id).all()


@pytest.fixture
def autore(db_session) -> User:
    return _utente()


@pytest.fixture
def admin(db_session) -> User:
    return _utente(UserRole.ADMIN.value)


@pytest.fixture
def sala(db_session, autore) -> BilliardHall:
    s = BilliardHall(
        name=f"Sala {uuid.uuid4().hex[:6]}", city="Udine", added_by_id=autore.id
    )
    db.session.add(s)
    db.session.commit()
    return s


@pytest.fixture
def esercizio(db_session, autore) -> Challenge:
    e = Challenge(
        title="Filo", description="Filo", image_path="x.png", created_by_id=autore.id
    )
    db.session.add(e)
    db.session.commit()
    return e


# ── tre persone ─────────────────────────────────────────────────────────────


def test_alla_terza_persona_la_sala_esce_dagli_elenchi(sala, autore):
    _segnalano(SALA, sala.id, 2)
    assert sala in sale_attive()
    assert _avvisi(autore) == []

    _segnalano(SALA, sala.id, 1)

    assert sala not in sale_attive()
    (avviso,) = _avvisi(autore)
    assert sala.name in avviso.title
    assert "segn_" not in avviso.title + avviso.message


def test_la_stessa_persona_conta_una_volta(sala):
    chi = _utente()
    service.segnala(SALA, sala.id, Motivo.NON_ESISTE.value, chi=chi)
    with pytest.raises(ConflictError):
        service.segnala(SALA, sala.id, Motivo.OFFENSIVO.value, chi=chi)


def test_serve_un_email_verificata(sala):
    with pytest.raises(PermissionDeniedError):
        service.segnala(
            SALA, sala.id, Motivo.OFFENSIVO.value, chi=_utente(verificato=False)
        )


def test_chi_cura_il_contenuto_non_lo_segnala(sala, autore):
    with pytest.raises(PermissionDeniedError):
        service.segnala(SALA, sala.id, Motivo.OFFENSIVO.value, chi=autore)


def test_un_motivo_di_un_altro_contenuto_non_vale(sala):
    with pytest.raises(ValidationError):
        service.segnala(SALA, sala.id, Motivo.NON_BILIARDO.value, chi=_utente())


def test_i_dati_sbagliati_avvisano_e_non_nascondono(sala, autore):
    _segnalano(SALA, sala.id, 4, Motivo.DATI_SBAGLIATI)

    assert not e_nascosto(SALA, sala.id)
    assert len(_avvisi(autore)) == 4

    with modifica_tracciata(sala, autore):
        sala.address = "Via Nuova 1"
    assert service.segnalazioni_aperte(SALA, sala.id) == []


# ── come torna in vista ─────────────────────────────────────────────────────


def test_la_scheda_corretta_torna_in_vista(sala, autore):
    _segnalano(SALA, sala.id)
    with modifica_tracciata(sala, autore):
        sala.name = "Nome corretto"
    assert sala in sale_attive()


def test_correggere_prima_non_azzera_le_segnalazioni(sala, autore):
    _segnalano(SALA, sala.id, 2)
    with modifica_tracciata(sala, autore):
        sala.phone = "0432"
    _segnalano(SALA, sala.id, 1)
    assert e_nascosto(SALA, sala.id)


def test_tutto_a_posto_lo_dice_solo_chi_lo_cura(sala, autore):
    _segnalano(SALA, sala.id)
    with pytest.raises(PermissionDeniedError):
        service.tutto_a_posto(SALA, sala.id, _utente())

    service.tutto_a_posto(SALA, sala.id, autore)
    assert sala in sale_attive()


def test_la_seconda_volta_decide_un_amministratore(sala, autore, admin):
    _segnalano(SALA, sala.id)
    service.tutto_a_posto(SALA, sala.id, autore)
    assert _avvisi(admin) == []

    _segnalano(SALA, sala.id)
    assert len(_avvisi(admin)) == 1
    with pytest.raises(PermissionDeniedError):
        service.tutto_a_posto(SALA, sala.id, autore)
    with modifica_tracciata(sala, autore):
        sala.name = "Un altro nome"
    assert e_nascosto(SALA, sala.id)

    service.tutto_a_posto(SALA, sala.id, admin)
    assert not e_nascosto(SALA, sala.id)


def test_una_sala_di_nessuno_aspetta_l_amministratore(sala, admin):
    sala.added_by_id = None
    db.session.commit()
    _segnalano(SALA, sala.id)
    assert len(_avvisi(admin)) == 1


# ── «È illegale» ────────────────────────────────────────────────────────────


def test_illegale_arriva_subito_anche_senza_account(sala, admin):
    service.segnala(SALA, sala.id, Motivo.ILLEGALE.value, testo="foto rubata")

    assert len(_avvisi(admin)) == 1
    (riga,) = service.elenco_per_amministratore()
    assert riga.da_decidere and not riga.nascosto


def test_senza_account_si_dice_solo_illegale_e_non_conta(sala):
    with pytest.raises(PermissionDeniedError):
        service.segnala(SALA, sala.id, Motivo.OFFENSIVO.value)
    with pytest.raises(ValidationError):
        service.segnala(SALA, sala.id, Motivo.ILLEGALE.value)
    for _ in range(3):
        service.segnala(SALA, sala.id, Motivo.ILLEGALE.value, testo="qui")
    assert not e_nascosto(SALA, sala.id)


# ── gare ed esercizi ────────────────────────────────────────────────────────


def test_la_gara_nascosta_la_vede_chi_e_iscritto(db_session):
    organizza, iscritto, passante = (_utente(), _utente(), _utente())
    gara = Gara(
        number=1,
        name="Gara falsa",
        date=date.today() + timedelta(days=3),
        discipline="8_ball",
        distance=5,
        director_id=organizza.id,
    )
    db.session.add(gara)
    db.session.flush()
    db.session.add(Inscription(gara_id=gara.id, user_id=iscritto.id))
    db.session.commit()
    _segnalano(GARA, gara.id)

    def la_vede(user_id):
        return gara in Gara.query.filter(gara_in_elenco(user_id)).all()

    assert la_vede(iscritto.id) and la_vede(organizza.id)
    assert not la_vede(passante.id) and not la_vede(None)


def test_l_esercizio_nascosto_resta_fra_quelli_di_chi_l_ha_creato(esercizio, autore):
    _segnalano(ESERCIZIO, esercizio.id)

    def nel_catalogo(user_id):
        righe = build_catalog(user_id, CatalogFilter()).cards
        return esercizio.id in [c.challenge.id for c in righe]

    assert not nel_catalogo(_utente().id)
    assert nel_catalogo(autore.id)

    ChallengeService.update_challenge(esercizio.id, description="Filo, corretto")
    assert not e_nascosto(ESERCIZIO, esercizio.id)


# ── i nomi ──────────────────────────────────────────────────────────────────


def test_il_nome_nascosto_non_chiude_fuori_la_persona(autore):
    vero = autore.username
    _segnalano(NOME, autore.id)

    assert autore.username == f"Giocatore {autore.id}"
    for scritto in (vero, autore.email, autore.username):
        assert UserService.authenticate_user(scritto, "pw123456") == autore
    assert UserService.authenticate_user(vero, "sbagliata") is None


def test_un_nome_nuovo_rimette_in_vista(autore):
    _segnalano(NOME, autore.id)
    service.scegli_nome(autore.id, "Mario Bianchi", autore)

    assert autore.username == "Mario Bianchi"
    assert autore.nome_nascosto is None
    assert not e_nascosto(NOME, autore.id)


def test_se_era_un_dispetto_torna_il_nome_di_prima(autore):
    vero = autore.username
    _segnalano(NOME, autore.id)
    service.tutto_a_posto(NOME, autore.id, autore)
    assert autore.username == vero


def test_la_seconda_volta_il_nome_non_si_cambia_da_se(autore):
    _segnalano(NOME, autore.id)
    service.scegli_nome(autore.id, "Mario Bianchi", autore)
    _segnalano(NOME, autore.id)

    with pytest.raises(ValueError):
        UserProfileService.update_user(autore.id, username="Terzo Nome")
    # Salvare il profilo senza toccare il nome si può.
    UserProfileService.update_user(autore.id, username=autore.username, phone="1")


def test_il_nome_di_chi_non_ha_un_creatore_aspetta_l_amministratore(db_session, admin):
    """L'account del creatore può non esserci più, e allora `created_by_id` è
    vuoto: cercarlo lo stesso è un SAWarning, che arrivava su GlitchTip."""
    persona = _utente()
    persona.is_placeholder = True
    db.session.commit()

    with warnings.catch_warnings():
        warnings.simplefilter("error", SAWarning)
        _segnalano(NOME, persona.id)

    assert e_nascosto(NOME, persona.id)
    assert len(_avvisi(admin)) == 1


# ── i KPI ───────────────────────────────────────────────────────────────────


def test_i_kpi_contano_segnalazioni_e_contenuti_nascosti(sala, autore):
    _segnalano(SALA, sala.id)
    service.tutto_a_posto(SALA, sala.id, autore)
    _segnalano(SALA, sala.id, 2)

    settimana = lunedi(giorno_locale(utc_now()))
    conti = disturbi([settimana], utc_now() - timedelta(days=8))
    assert conti.segnalazioni == [5]
    assert conti.contenuti_nascosti == [1]


def test_l_unicita_e_nello_schema():
    vincoli = {c.name for c in SegnalazioneContenuto.__table__.constraints}
    assert "uq_segnalazione_persona_contenuto" in vincoli
