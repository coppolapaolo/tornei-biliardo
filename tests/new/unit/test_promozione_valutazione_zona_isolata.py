"""La promozione a direttore avvisa il segnale-domanda, e regge un suo guasto.

`UserPermissionService` pubblica `DirectorPromotedEvent`, e `models/demand`
valuta la zona del nuovo direttore (ADR-036, ADR-098). La valutazione è in un
savepoint suo: un errore di flush annulla solo quello, non la promozione
(ADR-061). Fino al 2026-09-13 la promozione falliva al salvataggio.
"""

from __future__ import annotations

import uuid

import pytest

from models.base import db
from models.demand.service import DemandSignalService
from models.user.models import DirectorRequest
from models.user.permission_service import UserPermissionService
from models.user.privacy_models import UserPrivacySetting
from models.user.role_enum import UserRole


def _utente(ruolo: UserRole):
    from models import User

    codice = str(uuid.uuid4())[:8]
    utente = User(
        username=f"u_{codice}", email=f"u_{codice}@test.com", role=ruolo.value
    )
    utente.set_password("pw123456")
    db.session.add(utente)
    db.session.commit()
    return utente


def test_un_errore_di_flush_nella_valutazione_non_annulla_la_promozione(
    db_session, monkeypatch
):
    admin = _utente(UserRole.ADMIN)
    candidato = _utente(UserRole.PLAYER)
    candidato_id = candidato.id

    def origine_che_rompe_il_flush(director):
        # Due impostazioni privacy per lo stesso utente: UNIQUE su user_id.
        db.session.add(UserPrivacySetting(user_id=director.id))
        db.session.add(UserPrivacySetting(user_id=director.id))
        db.session.flush()
        return None

    monkeypatch.setattr(
        DemandSignalService,
        "_director_origin",
        staticmethod(origine_che_rompe_il_flush),
    )

    assert UserPermissionService.promote_to_director(candidato_id, admin.id) is True

    db.session.rollback()
    db.session.expire_all()
    from models import User

    assert db.session.get(User, candidato_id).role == UserRole.DIRECTOR.value


@pytest.mark.parametrize("strada", ["promozione diretta", "richiesta approvata"])
def test_chi_diventa_direttore_fa_valutare_la_sua_zona(db_session, monkeypatch, strada):
    admin = _utente(UserRole.ADMIN)
    candidato = _utente(UserRole.PLAYER)
    valutati = []
    monkeypatch.setattr(
        DemandSignalService,
        "evaluate_zone_for_new_director",
        staticmethod(valutati.append),
    )

    if strada == "promozione diretta":
        UserPermissionService.promote_to_director(candidato.id, admin.id)
    else:
        richiesta = DirectorRequest(user_id=candidato.id)
        db.session.add(richiesta)
        db.session.commit()
        UserPermissionService.process_director_request(
            richiesta.id, admin, approve=True
        )

    assert valutati == [candidato.id]
