"""Rispondere a una proposta: no di tutti, altra data, sfide mai giocate."""

import uuid
from datetime import datetime, timedelta

import pytest
from flask import g

from models.base import db, utc_now
from models.exceptions import ConflictError
from models.individual_match.models import (
    IndividualMatch,
    MatchProposal,
    ProposalStatus,
    ProposalType,
)
from models.individual_match.services import MatchProposalService
from models.notification.models import Notification
from models.sfide.elenco import Gruppo, riga_di
from models.sfide.proposte import proposte_di
from models.sfide.riepilogo import riepilogo_di
from models.statistiche.domanda import Domanda
from models.status_enum import Discipline, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    with app.test_request_context():
        yield


def _giocatore():
    nome = f"risp{uuid.uuid4().hex[:8]}"
    giocatore = User(
        username=nome, email=f"{nome}@test.local", role=UserRole.PLAYER.value
    )
    giocatore.set_password("test123")
    db.session.add(giocatore)
    db.session.commit()
    return giocatore


def _proponi(da, *invitati, **altro):
    termini = {
        "location": "Sala Risposte",
        "scheduled_at": utc_now() + timedelta(days=2),
        "expires_at": utc_now() + timedelta(days=1),
        "discipline": Discipline.NINE_BALL.value,
        "distance": 7,
        **altro,
    }
    return MatchProposalService.create_proposal(
        proposer_id=da.id,
        proposal_type=ProposalType.DIRECT if invitati else ProposalType.OPEN,
        invited_user_ids=[u.id for u in invitati],
        **termini,
    )


def _client(app, utente):
    g.pop("_login_user", None)
    client = app.test_client()
    with client.session_transaction() as sessione:
        sessione["_user_id"] = utente.get_id()
        sessione["_fresh"] = True
    return client


def _avvisi(utente):
    return Notification.query.filter_by(user_id=utente.id).all()


def _fissata(io, altro, giorni_fa, **altri_campi):
    sfida = IndividualMatch(
        player1_id=io.id,
        player2_id=altro.id,
        scheduled_at=utc_now() - timedelta(days=giorni_fa),
        location="Sala Risposte",
        discipline=Discipline.NINE_BALL.value,
        distance=7,
        **{"status": MatchStatus.SCHEDULED, **altri_campi},
    )
    db.session.add(sfida)
    db.session.commit()
    return sfida


# ---------- Rifiutata da tutti ----------


def test_rifiutata_da_tutti_si_chiude_subito():
    io, uno, due = _giocatore(), _giocatore(), _giocatore()
    proposta = _proponi(io, uno, due)

    MatchProposalService.reject_proposal(proposta.id, uno.id)
    assert proposta.status == ProposalStatus.PENDING

    MatchProposalService.reject_proposal(proposta.id, due.id)
    assert proposta.status == ProposalStatus.REJECTED


def test_la_pagina_delle_proposte_separa_le_chiuse():
    io, altro = _giocatore(), _giocatore()
    rifiutata, attesa = _proponi(io, altro), _proponi(io, altro)
    ricevuta = _proponi(altro, io)
    MatchProposalService.reject_proposal(rifiutata.id, altro.id)

    mie = proposte_di(Domanda.di(io.id))

    assert [a.voce.id for a in mie.mie] == [attesa.id]
    assert [a.voce.id for a in mie.chiuse] == [rifiutata.id]
    assert [a.voce.id for a in mie.inviti] == [ricevuta.id]


# ---------- Altra data ----------


def _modulo(invito, **altro):
    return {
        "altra_data": invito.id,
        "scheduled_at": (datetime.now() + timedelta(days=4)).strftime("%Y-%m-%dT%H:%M"),
        "location": "Sala Risposte",
        "discipline": Discipline.NINE_BALL.value,
        "match_format": "single",
        "distance": "7",
        **altro,
    }


def test_altra_data_chiude_l_invito_e_ne_manda_uno_solo_al_contrario(app):
    chi_propone, io = _giocatore(), _giocatore()
    invito = _proponi(chi_propone, io)

    risposta = _client(app, io).post("/match/proposals/create", data=_modulo(invito))

    assert risposta.status_code == 302
    db.session.expire_all()
    assert db.session.get(MatchProposal, invito.id).status == ProposalStatus.REJECTED
    nuova = MatchProposal.query.filter_by(proposer_id=io.id).one()
    assert [i.invited_user_id for i in nuova.invitations] == [chi_propone.id]
    # Un avviso solo: la data nuova, e non anche un rifiuto.
    assert [a.title for a in _avvisi(chi_propone)] == ["Ti propone un'altra data"]


def test_con_piu_invitati_gli_altri_possono_ancora_accettare():
    chi_propone, io, terzo = _giocatore(), _giocatore(), _giocatore()
    invito = _proponi(chi_propone, io, terzo)

    MatchProposalService.propose_another_date(
        invito.id,
        io.id,
        location="Altrove",
        scheduled_at=utc_now() + timedelta(days=5),
        expires_at=utc_now() + timedelta(days=4),
    )

    assert invito.status == ProposalStatus.PENDING
    assert invito.can_be_accepted_by(terzo.id)


def test_se_la_nuova_proposta_non_riesce_l_invito_resta():
    chi_propone, io = _giocatore(), _giocatore()
    invito = _proponi(chi_propone, io)

    with pytest.raises(ValueError):
        MatchProposalService.propose_another_date(
            invito.id,
            io.id,
            location="Altrove",
            scheduled_at=utc_now() - timedelta(days=1),
            expires_at=utc_now() - timedelta(days=1),
        )

    db.session.expire_all()
    assert db.session.get(MatchProposal, invito.id).can_be_accepted_by(io.id)


def test_altra_data_solo_a_un_invito_che_mi_aspetta(app):
    chi_propone, io, estraneo = _giocatore(), _giocatore(), _giocatore()
    invito = _proponi(chi_propone, io)
    aperta = _proponi(chi_propone)

    for proposta, chi in ((invito, estraneo), (aperta, io)):
        with pytest.raises(ConflictError):
            MatchProposalService.propose_another_date(
                proposta.id,
                chi.id,
                location="Altrove",
                scheduled_at=utc_now() + timedelta(days=5),
                expires_at=utc_now() + timedelta(days=4),
            )
        pagina = _client(app, chi).get(
            f"/match/proposals/create?altra_data={proposta.id}"
        )
        assert pagina.status_code == 302


def test_il_modulo_parte_dal_gioco_dell_invito(app):
    chi_propone, io = _giocatore(), _giocatore()
    invito = _proponi(chi_propone, io, distance=11)

    pagina = _client(app, io).get(f"/match/proposals/create?altra_data={invito.id}")

    html = pagina.get_data(as_text=True)
    assert f'name="altra_data" value="{invito.id}"' in html
    assert "Al 11" in html and "Sala Risposte" in html


def test_le_tre_risposte_solo_sugli_inviti_diretti(app):
    chi_propone, io = _giocatore(), _giocatore()
    diretta, aperta = _proponi(chi_propone, io), _proponi(chi_propone)
    client = _client(app, io)

    con_le_tre = client.get(f"/match/proposals/{diretta.id}").get_data(as_text=True)
    solo_ci_sto = client.get(f"/match/proposals/{aperta.id}").get_data(as_text=True)

    assert f"altra_data={diretta.id}" in con_le_tre
    assert "Ci sto" in solo_ci_sto and "altra_data=" not in solo_ci_sto


# ---------- L'avete giocata? ----------


def test_passato_il_giorno_si_chiede_se_e_stata_giocata(app):
    io, altro = _giocatore(), _giocatore()
    ieri, domani = _fissata(io, altro, 1), _fissata(io, altro, -1)

    mie = riepilogo_di(io, Domanda.di(io.id))

    assert [a.voce.id for a in mie.da_chiarire] == [ieri.id]
    assert [a.voce.id for a in mie.in_programma] == [domani.id]
    pagina = _client(app, io).get("/match/").get_data(as_text=True)
    assert "avete giocata?" in pagina


def test_dopo_sette_giorni_esce_dalle_cose_da_fare():
    io, altro = _giocatore(), _giocatore()
    vecchia = _fissata(io, altro, 8)
    domanda = Domanda.di(io.id)

    mie = riepilogo_di(io, domanda)
    riga = riga_di(vecchia, io.id, domanda)

    assert not mie.da_chiarire and not mie.in_programma
    assert riga.gruppo == Gruppo.ANNULLATI
    assert riga.stato is not None and riga.stato.testo == "Non giocata"
    assert mie.esiti.giocate == 0


def test_chi_la_comincia_dopo_la_gioca_come_le_altre():
    vecchia = _fissata(_giocatore(), _giocatore(), 8)

    vecchia.start_match()

    assert not vecchia.is_unplayed


def test_non_giocata_la_annulla_e_torna_alla_pagina(app):
    io, altro = _giocatore(), _giocatore()
    ieri = _fissata(io, altro, 1)

    risposta = _client(app, io).post(
        f"/match/matches/{ieri.id}/cancel", data={"next": "/match/"}
    )

    assert risposta.location.endswith("/match/")
    db.session.expire_all()
    assert db.session.get(IndividualMatch, ieri.id).status == MatchStatus.CANCELLED
