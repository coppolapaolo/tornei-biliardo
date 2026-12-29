"""Togliere dagli avvisi una sala, un giorno, un gioco o un giocatore (ADR-114).

SPECIFICHE.md, «Avvisi sul telefono»: sala, giorno e gioco valgono per le
proposte aperte; un invito diretto arriva sempre, a meno di aver tolto chi lo
manda.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import pytest

from models.base import db, utc_now
from models.individual_match.availability_service import AvailabilityService
from models.individual_match.avvisi import tratti_da_scegliere
from models.individual_match.proposal_service import ProposalService
from models.location.models import BilliardHall
from models.notification import push_sending
from models.notification.models import Notification
from models.notification.push_models import CriterioEsclusione
from models.notification.push_service import PushService
from models.status_enum import Discipline
from scripts.genera_chiave_push import genera_chiave

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def chiave(app, monkeypatch):
    monkeypatch.setitem(app.config, "VAPID_PRIVATE_KEY", genera_chiave())
    monkeypatch.setattr(push_sending, "_in_un_thread", lambda _ids: None)


@pytest.fixture
def sala(db_session) -> BilliardHall:
    sala = BilliardHall(name=f"Sala {uuid.uuid4().hex[:8]}", city="Udine")
    db_session.add(sala)
    db_session.commit()
    return sala


@pytest.fixture
def mario(isolated_players):
    return isolated_players[0]


@pytest.fixture
def lettore(isolated_players, sala):
    lettore = isolated_players[1]
    AvailabilityService.set_venue_availability(lettore.id, sala.id)
    return lettore


def _un_martedi_alle(ora: int) -> datetime:
    """Il primo martedì fra almeno due giorni, all'ora UTC data."""
    giorno = utc_now() + timedelta(days=2)
    giorno += timedelta(days=(1 - giorno.weekday()) % 7)
    return giorno.replace(hour=ora, minute=30, second=0, microsecond=0)


def _notifica_di(proposta, lettore) -> Notification:
    return Notification.query.filter_by(
        user_id=lettore.id, action_url=f"/match/proposals/{proposta.id}"
    ).one()


def _proposta(mario, sala, lettore, *, diretta=False, quando=None):
    dati = dict(
        proposer_id=mario.id,
        location=sala.name,
        billiard_hall_id=sala.id,
        scheduled_at=quando or _un_martedi_alle(18),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
    )
    if diretta:
        return ProposalService.create_direct_proposal(
            invited_user_ids=[lettore.id], **dati
        )
    return ProposalService.create_open_proposal(**dati)


def _togli(lettore, criterio, valore):
    PushService.scegli(lettore.id, criterio, str(valore), voluto=False)


def _tratto(criterio, mario, sala) -> str:
    return {
        CriterioEsclusione.SALA: str(sala.id),
        CriterioEsclusione.GIORNO: "1",
        CriterioEsclusione.DISCIPLINA: Discipline.NINE_BALL.value,
        CriterioEsclusione.GIOCATORE: str(mario.id),
    }[criterio]


TRATTI = [c for c in CriterioEsclusione if c is not CriterioEsclusione.GRUPPO]


@pytest.mark.parametrize("criterio", TRATTI)
def test_un_tratto_tolto_ferma_la_proposta_aperta(mario, lettore, sala, criterio):
    _togli(lettore, criterio, _tratto(criterio, mario, sala))
    notifica = _notifica_di(_proposta(mario, sala, lettore), lettore)
    assert not PushService.vuole(notifica)


@pytest.mark.parametrize("criterio", TRATTI)
def test_un_invito_diretto_lo_ferma_solo_chi_lo_manda(mario, lettore, sala, criterio):
    _togli(lettore, criterio, _tratto(criterio, mario, sala))
    notifica = _notifica_di(_proposta(mario, sala, lettore, diretta=True), lettore)
    assert PushService.vuole(notifica) is (criterio != CriterioEsclusione.GIOCATORE)


def test_gli_altri_tratti_non_fermano_niente(mario, lettore, sala):
    _togli(lettore, CriterioEsclusione.GIORNO, 2)
    _togli(lettore, CriterioEsclusione.DISCIPLINA, Discipline.EIGHT_BALL.value)
    _togli(lettore, CriterioEsclusione.GIOCATORE, lettore.id)
    assert PushService.vuole(_notifica_di(_proposta(mario, sala, lettore), lettore))


def test_il_giorno_e_quello_di_chi_riceve(mario, lettore, sala):
    """Le 23:30 UTC di martedì, a Roma sono già mercoledì."""
    lettore.timezone = "Europe/Rome"
    db.session.commit()
    _togli(lettore, CriterioEsclusione.GIORNO, 1)
    proposta = _proposta(mario, sala, lettore, quando=_un_martedi_alle(23))
    assert PushService.vuole(_notifica_di(proposta, lettore))
    _togli(lettore, CriterioEsclusione.GIORNO, 2)
    assert not PushService.vuole(_notifica_di(proposta, lettore))


def _entra(client, user) -> None:
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True


def test_la_domanda_c_e_solo_aprendo_dall_avviso(client, mario, lettore, sala):
    proposta = _proposta(mario, sala, lettore)
    notifica = _notifica_di(proposta, lettore)
    _entra(client, lettore)

    apri = client.get(f"/player/notifications/{notifica.id}/apri")
    dall_avviso = client.get(apri.location).get_data(as_text=True)
    assert "data-avvisi-domanda" in dall_avviso
    for criterio in TRATTI:
        valore = _tratto(criterio, mario, sala)
        casella = (
            f'data-avviso-criterio="{criterio.value}" data-avviso-valore="{valore}"'
        )
        assert casella in dall_avviso

    dall_app = client.get(f"/match/proposals/{proposta.id}").get_data(as_text=True)
    assert "data-avvisi-domanda" not in dall_app


def test_chi_propone_non_ha_niente_da_togliere(client, mario, lettore, sala):
    proposta = _proposta(mario, sala, lettore)
    _entra(client, mario)
    pagina = client.get(f"/match/proposals/{proposta.id}?da=avviso")
    assert "data-avvisi-domanda" not in pagina.get_data(as_text=True)


def test_la_pagina_elenca_le_sale_da_cui_arrivano_e_chi_e_tolto(mario, lettore, sala):
    scelte = tratti_da_scegliere(lettore.id)
    assert [t.nome for t in scelte["sala"]] == [sala.name]
    assert scelte["giocatore"] == []

    _togli(lettore, CriterioEsclusione.GIOCATORE, mario.id)
    assert [t.nome for t in tratti_da_scegliere(lettore.id)["giocatore"]] == [
        mario.username
    ]
