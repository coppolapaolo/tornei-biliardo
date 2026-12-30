"""«Elimina l'account» fatto dal giocatore toglie davvero i suoi dati.

La route segnava solo `deleted_at`: la pagina diceva «dati anonimizzati», e
nel database restavano email, telefono, nome, cognome e password. La strada
giusta, `EliminazioneService.anonimizza`, la prendeva solo l'amministratore.
"""

from __future__ import annotations

import uuid

import pytest
from flask import g
from sqlalchemy import select

from models.base import db, utc_now
from models.competition.models import Gara, Inscription
from models.status_enum import Discipline, GaraStatus
from models.user.models import User
from models.user.role_enum import UserRole
from models.user.session_models import UserSession

pytestmark = pytest.mark.integration

PASSWORD = "segreta123"
CONFERMA = "ELIMINA IL MIO ACCOUNT"


def _persona(ruolo: UserRole = UserRole.PLAYER) -> User:
    sigla = uuid.uuid4().hex[:8]
    utente = User(
        username=f"persona_{sigla}",
        email=f"persona_{sigla}@example.com",
        phone="3331234567",
        first_name="Anna",
        last_name="Prova",
        home_city="Udine",
        squadra="I Birilli",
        organization="Scuola di biliardo",
        role=ruolo.value,
        onboarding_completed=True,
    )
    utente.set_password(PASSWORD)
    db.session.add(utente)
    db.session.commit()
    return utente


def _iscritto_a(utente: User, stato: GaraStatus) -> int:
    gara = Gara(
        name=f"Gara {uuid.uuid4().hex[:6]}",
        number=1,
        status=stato.value,
        date=utc_now().date(),
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
    )
    db.session.add(gara)
    db.session.flush()
    db.session.add(Inscription(user_id=utente.id, gara_id=gara.id))
    db.session.commit()
    return gara.id


def _elimina(client, utente: User, password: str = PASSWORD):
    with client.session_transaction() as sess:
        sess["_user_id"] = utente.get_id()
        sess["_fresh"] = True
    g.pop("_login_user", None)
    return client.post(
        "/player/delete_account",
        data={"password": password, "confirmation": CONFERMA},
    )


def _riletto(user_id: int) -> User:
    db.session.expire_all()
    return db.session.execute(
        select(User).where(User.id == user_id).execution_options(include_deleted=True)
    ).scalar_one()


def _iscrizioni(user_id: int) -> set[int]:
    return {i.gara_id for i in Inscription.query.filter_by(user_id=user_id)}


@pytest.mark.parametrize("ruolo", [UserRole.PLAYER, UserRole.DIRECTOR])
def test_i_dati_personali_spariscono(client, db_session, ruolo):
    utente = _persona(ruolo)
    user_id = utente.id

    risposta = _elimina(client, utente)

    assert risposta.status_code == 302
    dopo = _riletto(user_id)
    assert dopo.is_deleted
    assert dopo.username.startswith(f"deleted-{user_id}-")
    for campo in (
        "email",
        "email_hash",
        "phone",
        "first_name",
        "last_name",
        "home_city",
        "squadra",
        "organization",
    ):
        assert getattr(dopo, campo) is None, campo
    assert not dopo.check_password(PASSWORD)
    assert UserSession.query.filter_by(user_id=user_id).count() == 0


def test_con_la_password_sbagliata_non_cambia_niente(client, db_session):
    utente = _persona()
    user_id, email = utente.id, utente.email

    _elimina(client, utente, password="un'altra")

    dopo = _riletto(user_id)
    assert not dopo.is_deleted
    assert dopo.email == email


def test_se_ne_vanno_solo_le_iscrizioni_alle_gare_non_ancora_giocate(
    client, db_session
):
    """SPECIFICHE.md, «Cancellazione»: le iscrizioni a gare non iniziate si
    cancellano, le partite già giocate restano."""
    utente = _persona()
    user_id = utente.id
    _iscritto_a(utente, GaraStatus.SETUP)
    _iscritto_a(utente, GaraStatus.INSCRIPTION)
    in_corso = _iscritto_a(utente, GaraStatus.PLAYING)
    conclusa = _iscritto_a(utente, GaraStatus.COMPLETED)

    _elimina(client, utente)

    db.session.expire_all()
    assert _iscrizioni(user_id) == {in_corso, conclusa}


def test_il_posto_liberato_va_al_primo_in_lista_d_attesa(client, db_session):
    utente, in_attesa = _persona(), _persona()
    gara_id = _iscritto_a(utente, GaraStatus.INSCRIPTION)
    gara = db.session.get(Gara, gara_id)
    gara.max_participants = 1
    db.session.add(
        Inscription(
            user_id=in_attesa.id,
            gara_id=gara_id,
            is_waitlist=True,
            waitlist_position=1,
            waitlist_reason="capacity",
        )
    )
    db.session.commit()
    id_in_attesa = in_attesa.id

    _elimina(client, utente)

    db.session.expire_all()
    promossa = Inscription.query.filter_by(gara_id=gara_id).one()
    assert promossa.user_id == id_in_attesa
    assert not promossa.is_waitlist
