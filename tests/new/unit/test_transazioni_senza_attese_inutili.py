"""Chi non scrive non apre una transazione, e chi la apre non aspetta la rete.

SQLite ha un solo scrittore per volta, per tutta l'app. Due abitudini tenevano
occupata la scrittura senza bisogno: le pagine che a ogni apertura cercavano
le cose scadute dentro un `@transactional`, e le chiamate a GitHub — fino a 15
secondi l'una — fatte a transazione aperta.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from models.base import db, utc_now
from models.feedback.github_client import GitHubClient, Risposta
from models.feedback.service import FeedbackService
from models.feedback.sync import FeedbackSync
from models.individual_match.models import (
    MatchProposal,
    ProposalStatus,
    ProposalType,
)
from models.individual_match.proposal_service import ProposalService
from models.playoff.services import PlayoffService
from models.status_enum import Discipline
from models.transaction.manager import TransactionManager, transaction_manager


@pytest.fixture
def transazioni_aperte(monkeypatch):
    """Conta le transazioni gestite aperte durante il test."""
    aperte = []
    originale = TransactionManager.transaction

    def contata(self, *args, **kwargs):
        aperte.append(kwargs)
        return originale(self, *args, **kwargs)

    monkeypatch.setattr(TransactionManager, "transaction", contata)
    return aperte


def _proposta(db_session, proposer, scade_fra: timedelta) -> MatchProposal:
    proposta = MatchProposal(
        proposer_id=proposer.id,
        proposal_type=ProposalType.OPEN,
        status=ProposalStatus.PENDING,
        location="Sala di prova",
        scheduled_at=utc_now() + timedelta(days=1),
        expires_at=utc_now() + scade_fra,
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
    )
    db_session.add(proposta)
    db_session.commit()
    return proposta


class TestLePagineCheNonScrivono:
    def test_senza_proposte_scadute_nessuna_transazione(
        self, db_session, isolated_players, transazioni_aperte
    ):
        _proposta(db_session, isolated_players[0], timedelta(hours=12))

        assert ProposalService.expire_old_proposals() == 0
        assert transazioni_aperte == []

    def test_una_proposta_scaduta_si_chiude_ancora(
        self, db_session, isolated_players, transazioni_aperte
    ):
        proposta = _proposta(db_session, isolated_players[0], timedelta(hours=-1))

        ProposalService.get_user_proposals(isolated_players[0].id)

        db_session.rollback()
        riletta = db_session.get(MatchProposal, proposta.id)
        assert riletta.status == ProposalStatus.EXPIRED
        assert transazioni_aperte != []

    def test_senza_inviti_ai_playoff_scaduti_nessuna_transazione(
        self, db_session, transazioni_aperte
    ):
        assert PlayoffService.expire_old_qualifications() == 0
        assert transazioni_aperte == []


class GitHubCheGuardaLaTransazione:
    """Un GitHub finto che annota se lo si chiama a transazione aperta."""

    configurato = True

    def __init__(self):
        self.chiamate = []

    def _annota(self, nome: str) -> None:
        in_transazione = transaction_manager.current_transaction is not None
        self.chiamate.append((nome, in_transazione))

    def crea_issue(self, titolo, corpo, etichette):
        self._annota("crea_issue")
        return Risposta(ok=True, corpo={"number": 55})

    def issue_toccate(self, etichetta, da_quando=None, etag=None):
        self._annota("issue_toccate")
        issue = {"number": 55, "state": "closed", "state_reason": "completed"}
        return Risposta(ok=True, corpo=[issue], etag="W/nuovo")

    def commenti(self, numero_issue):
        self._annota("commenti")
        return Risposta(ok=True, corpo=[])


def test_nessuna_chiamata_a_github_a_transazione_aperta(
    db_session, isolated_players, monkeypatch
):
    github = GitHubCheGuardaLaTransazione()
    monkeypatch.setattr(
        GitHubClient, "dalla_configurazione", classmethod(lambda cls: github)
    )
    segnalazione = FeedbackService.registra(
        user_id=isolated_players[0].id, tipo="bug", titolo="T", corpo="C"
    )

    assert FeedbackService.spedisci(segnalazione.id) is True
    esito = FeedbackSync.giro_completo()

    assert esito["aggiornate"] == 1
    db.session.refresh(segnalazione)
    assert segnalazione.issue_number == 55
    assert github.chiamate == [
        ("crea_issue", False),
        ("issue_toccate", False),
        ("commenti", False),
    ]
