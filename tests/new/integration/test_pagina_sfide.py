"""La pagina «Sfide» e l'elenco: che cosa si vede, e che cosa si può fare lì."""

import re
import uuid
from datetime import datetime, timedelta

import pytest
from flask import g

from models import User, db
from models.base import utc_now
from models.individual_match.models import (
    IndividualMatch,
    MatchProposal,
    ProposalStatus,
    ProposalType,
)
from models.individual_match.services import MatchProposalService
from models.sfide.elenco import Gruppo, elenco_per_mese
from models.sfide.riepilogo import riepilogo_di
from models.statistiche.domanda import Domanda
from models.status_enum import Discipline, MatchStatus
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    with app.test_request_context():
        yield


@pytest.fixture
def io():
    return _giocatore()


@pytest.fixture
def altro():
    return _giocatore()


def _giocatore() -> User:
    nome = f"ps_{uuid.uuid4().hex[:8]}"
    user = User(username=nome, email=f"{nome}@test.com", role=UserRole.PLAYER.value)
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    return user


def _sfida(uno, due, punti=(5, 3), quando=None, **campi) -> IndividualMatch:
    quando = quando or utc_now() - timedelta(days=1)
    dati = {
        "status": MatchStatus.CONFIRMED_BY_BOTH,
        "winner_id": uno.id if punti[0] > punti[1] else due.id,
        "ended_at": quando,
        **campi,
    }
    sfida = IndividualMatch(
        player1_id=uno.id,
        player2_id=due.id,
        location="Sala Rivali",
        scheduled_at=quando,
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        is_race_to=True,
        player1_score=punti[0],
        player2_score=punti[1],
        **dati,
    )
    db.session.add(sfida)
    db.session.commit()
    return sfida


def _da_firmare(chi_ha_firmato, chi_deve) -> IndividualMatch:
    return _sfida(
        chi_ha_firmato,
        chi_deve,
        status=MatchStatus.IN_PROGRESS,
        winner_id=None,
        ended_at=None,
        player1_confirmed=True,
    )


def _proponi(da, *invitati, giorni=2) -> MatchProposal:
    quando = utc_now() + timedelta(days=giorni)
    return MatchProposalService.create_proposal(
        proposer_id=da.id,
        proposal_type=ProposalType.DIRECT if invitati else ProposalType.OPEN,
        location="Sala Rivali",
        scheduled_at=quando,
        expires_at=quando - timedelta(hours=1),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        invited_user_ids=[u.id for u in invitati],
    )


def _client(app, user):
    g.pop("_login_user", None)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return client


def _riepilogo(user):
    return riepilogo_di(user, Domanda.di(user.id))


def _html(app, user, dove="/match/") -> str:
    risposta = _client(app, user).get(dove)
    assert risposta.status_code == 200
    return risposta.get_data(as_text=True)


class TestRiepilogo:
    def test_un_risultato_da_firmare_tocca_a_me_e_non_a_chi_ha_firmato(self, io, altro):
        sfida = _da_firmare(altro, io)

        assert _riepilogo(io).da_confermare == [sfida]
        assert _riepilogo(io).in_attesa == []
        assert _riepilogo(altro).da_confermare == []
        assert _riepilogo(altro).in_attesa == [sfida]

    def test_in_programma_ci_sono_le_date_fissate_e_le_mie_proposte(self, io, altro):
        proposta = _proponi(io, altro, giorni=5)
        fissata = _sfida(
            io,
            altro,
            (0, 0),
            utc_now() + timedelta(days=1),
            status=MatchStatus.SCHEDULED,
            winner_id=None,
            ended_at=None,
        )

        programma = _riepilogo(io).in_programma

        assert [a.voce for a in programma] == [fissata, proposta]
        assert [a.confermato for a in programma] == [True, False]
        assert {a.con for a in programma} == {altro.username}

    def test_i_rivali_contano_partite_e_vantaggio(self, io, altro):
        _sfida(io, altro, (5, 1))
        _sfida(io, altro, (5, 4), utc_now() - timedelta(days=9))
        _sfida(altro, io, (5, 0), utc_now() - timedelta(days=20))

        (rivale,) = _riepilogo(io).rivali.rivali

        assert rivale.giocatore == altro
        assert (rivale.esiti.vinte, rivale.esiti.perse) == (2, 1)
        assert rivale.vantaggio_scritto == "+1"
        assert rivale.giorni == 1

    def test_visto_dall_altro_il_vantaggio_ha_il_segno_opposto(self, io, altro):
        _sfida(io, altro, (5, 1))

        (rivale,) = _riepilogo(altro).rivali.rivali

        assert rivale.vantaggio_scritto == "\u22121"


class TestPagina:
    def test_un_giocatore_nuovo_vede_da_dove_cominciare(self, app, io):
        html = _html(app, io)

        assert "Qui compariranno i tuoi rivali" in html
        assert "Fissa una sfida" in html

    def test_con_un_tocco_comincia_la_partita_con_chi_sfido_di_solito(
        self, app, io, altro
    ):
        _sfida(io, altro)
        html = _html(app, io)
        assert f'name="opponent_id" value="{altro.id}"' in html

        risposta = _client(app, io).post(
            "/match/quick", data={"opponent_id": str(altro.id)}
        )

        assert risposta.status_code == 302
        aperta = IndividualMatch.query.filter_by(
            player1_id=io.id, status=MatchStatus.IN_PROGRESS
        ).one()
        assert aperta.player2_id == altro.id

    def test_e_giusto_conferma_e_riporta_alla_pagina(self, app, io, altro):
        sfida = _da_firmare(altro, io)
        assert "È giusto" in _html(app, io)

        risposta = _client(app, io).post(
            f"/match/matches/{sfida.id}/confirm", data={"next": "/match/"}
        )

        assert risposta.headers["Location"].endswith("/match/")
        assert db.session.get(IndividualMatch, sfida.id).status == (
            MatchStatus.CONFIRMED_BY_BOTH
        )

    def test_no_rifiuta_l_invito_e_riporta_alla_pagina(self, app, io, altro):
        proposta = _proponi(altro, io)
        assert f"{altro.username} ti sfida" in _html(app, io)

        risposta = _client(app, io).post(
            f"/match/proposals/{proposta.id}/decline", data={"next": "/match/"}
        )

        assert risposta.headers["Location"].endswith("/match/")
        assert f"{altro.username} ti sfida" not in _html(app, io)

    def test_ci_sto_prende_una_proposta_aperta(self, app, io, altro):
        proposta = _proponi(altro)
        assert f"/match/proposals/{proposta.id}/accept" in _html(app, io)

        _client(app, io).post(f"/match/proposals/{proposta.id}/accept")

        assert db.session.get(MatchProposal, proposta.id).status == (
            ProposalStatus.ACCEPTED
        )

    def test_dal_rivale_si_apre_la_proposta_col_suo_nome(self, app, io, altro):
        _sfida(io, altro)
        assert f"/match/proposals/create?opponent_id={altro.id}" in _html(app, io)

        html = _html(app, io, f"/match/proposals/create?opponent_id={altro.id}")

        assert altro.username in html


class TestElenco:
    def test_un_gruppo_per_mese_dal_piu_recente(self, io, altro):
        sfide = [
            _sfida(io, altro, quando=datetime(2026, 3, 10, 20)),
            _sfida(io, altro, quando=datetime(2026, 5, 2, 20)),
            _sfida(io, altro, quando=datetime(2026, 3, 28, 20)),
        ]

        mesi = elenco_per_mese(sfide, io.id, Domanda.di(io.id))

        assert [m.primo.month for m in mesi] == [5, 3]
        assert [r.giorno.day for r in mesi[1].righe] == [28, 10]

    def test_il_mese_e_quello_di_chi_legge(self, io, altro):
        """Le 23:30 UTC del 31 marzo in Italia sono già aprile (ADR-043)."""
        sfida = _sfida(io, altro, quando=datetime(2026, 3, 31, 23, 30))

        (mese,) = elenco_per_mese([sfida], io.id, Domanda.di(io.id))

        assert mese.primo.month == 4

    def test_punteggio_ed_esito_sono_dal_lato_di_chi_legge(self, io, altro):
        sfida = _sfida(altro, io, (5, 3))
        domanda = Domanda.di(io.id)

        (mese,) = elenco_per_mese([sfida], io.id, domanda)

        (riga,) = mese.righe
        assert (riga.miei, riga.suoi, riga.esito) == (3, 5, "lost")
        assert riga.gruppo is Gruppo.GIOCATI
        assert riga.stato is None

    def test_la_riga_porta_quello_che_i_filtri_leggono(self, app, io, altro):
        _sfida(io, altro)

        html = _html(app, io, "/match/matches")

        riga = re.search(r'<a class="c7-rows__row c7-sfida[^>]*>', html)
        assert riga is not None
        assert 'data-group="giocati"' in riga.group(0)
        assert f'data-opponent="{altro.id}"' in riga.group(0)
