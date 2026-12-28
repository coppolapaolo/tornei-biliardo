"""«Quanto tempo hai?»: dalla proposta alla seduta, e la scheda che resta o no.

Una seduta preparata non deve riempire l'elenco delle schede (ADR-113): c'è
finché è aperta, poi solo se chi si allena la tiene.
"""

from __future__ import annotations

import uuid

import pytest
from flask import g

from models.base import db
from models.challenge.models import Challenge
from models.challenge.services import ChallengeService
from models.training_sheet import (
    SheetMeasure,
    TrainingSessionService,
    TrainingSheetService,
)
from models.training_sheet.models import TrainingSheet
from models.training_sheet.preparata import ESERCIZI_PER_TEMPO, TEMPI, prepara
from models.user.models import User
from models.user.role_enum import UserRole


@pytest.fixture
def giocatore(app, client) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(
        username=f"qt_{suffix}",
        email=f"qt_{suffix}@test.local",
        role=UserRole.PLAYER.value,
        is_verified=True,
    )
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    with client.session_transaction() as session:
        session["_user_id"] = user.get_id()
        session["_fresh"] = True
    if hasattr(g, "_login_user"):
        delattr(g, "_login_user")
    return user


def _esercizio(titolo: str, *, esito_netto=False) -> Challenge:
    challenge = Challenge(
        title=f"{titolo} {uuid.uuid4().hex[:5]}",
        description="istruzioni",
        image_path="x.png",
        pass_fail_only=esito_netto,
        max_score=None if esito_netto else 10,
        is_active=True,
    )
    db.session.add(challenge)
    db.session.commit()
    return challenge


def _schede(user: User) -> list[TrainingSheet]:
    return TrainingSheet.query.filter_by(owner_id=user.id).all()


def test_si_comincia_da_quello_che_riesce(giocatore):
    facile, difficile = _esercizio("Facile"), _esercizio("Difficile")
    for _esercizio_in_piu in range(6):
        _esercizio("Altro")
    ChallengeService.record_attempt(giocatore.id, facile.id, score=8)
    ChallengeService.record_attempt(giocatore.id, difficile.id, score=2)

    for minuti in TEMPI:
        voci = prepara(giocatore.id, minuti)
        assert len(voci) == ESERCIZI_PER_TEMPO[minuti]
        assert voci[0].challenge.id == facile.id
        assert len({v.challenge.id for v in voci}) == len(voci)
        assert all(v.consiglio.reason for v in voci)


def test_quanto_farne_segue_l_esercizio(giocatore, client):
    netto, punti = _esercizio("Netto", esito_netto=True), _esercizio("Punti")
    client.post(
        "/schede/pronta",
        data={"minuti": 30, "esercizio": [netto.id, punti.id], "azione": "comincia"},
    )
    voci = _schede(giocatore)[0].active_items
    assert [(v.measure, v.amount) for v in voci] == [
        (SheetMeasure.MADE.value, 10),
        (SheetMeasure.SCORE.value, 3),
    ]


def test_la_pagina_propone_e_non_scrive_niente(giocatore, client):
    _esercizio("Uno")
    risposta = client.get("/schede/pronta?minuti=30")
    assert risposta.status_code == 200
    assert 'name="esercizio"' in risposta.get_data(as_text=True)
    assert _schede(giocatore) == []


def test_un_tempo_che_non_c_e_riporta_a_oggi(giocatore, client):
    assert client.get("/schede/pronta?minuti=7").location.endswith("/challenges/")


def test_senza_esercizi_spuntati_non_nasce_niente(giocatore, client):
    risposta = client.post("/schede/pronta", data={"minuti": 30, "azione": "comincia"})
    assert risposta.location.endswith("/schede/pronta?minuti=30")
    assert _schede(giocatore) == []


def test_finita_la_seduta_esce_dall_elenco_e_tenendola_ci_torna(giocatore, client):
    esercizio = _esercizio("Uno", esito_netto=True)
    risposta = client.post(
        "/schede/pronta",
        data={"minuti": 15, "esercizio": esercizio.id, "azione": "comincia"},
    )
    assert "/schede/seduta/" in risposta.location
    scheda = _schede(giocatore)[0]
    assert TrainingSheetService.sheets_of(giocatore.id) == [scheda]

    seduta = TrainingSessionService.open_session(scheda.id, giocatore.id)
    assert seduta is not None
    TrainingSessionService.close(seduta.id, giocatore)
    assert TrainingSheetService.sheets_of(giocatore.id) == []
    fine = client.get(f"/schede/seduta/{seduta.id}/fine").get_data(as_text=True)
    assert f"/schede/{scheda.id}/tieni" in fine

    client.post(f"/schede/{scheda.id}/tieni")
    assert TrainingSheetService.sheets_of(giocatore.id) == [scheda]
    fine = client.get(f"/schede/seduta/{seduta.id}/fine").get_data(as_text=True)
    assert f"/schede/{scheda.id}/tieni" not in fine


def test_cambiarla_la_tiene_e_apre_la_composizione(giocatore, client):
    esercizio = _esercizio("Uno")
    risposta = client.post(
        "/schede/pronta",
        data={"minuti": 45, "esercizio": esercizio.id, "azione": "cambia"},
    )
    assert risposta.location.endswith("/componi")
    assert len(TrainingSheetService.sheets_of(giocatore.id)) == 1


def test_non_si_tiene_la_scheda_di_un_altro(giocatore, client):
    altro = User(
        username=f"al_{uuid.uuid4().hex[:8]}",
        email=f"al_{uuid.uuid4().hex[:8]}@test.local",
        role=UserRole.PLAYER.value,
    )
    altro.set_password("x")
    db.session.add(altro)
    db.session.commit()
    scheda = TrainingSheetService.create_sheet(altro, "Sua")
    scheda.is_one_off = True
    db.session.commit()
    client.post(f"/schede/{scheda.id}/tieni")
    assert db.session.get(TrainingSheet, scheda.id).is_one_off is True
