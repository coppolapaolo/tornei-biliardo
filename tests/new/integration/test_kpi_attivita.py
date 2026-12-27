"""Il registro delle attività legge le tabelle vere (ADR-100).

I KPI di prima vedevano solo le partite di gara chiuse dal direttore: qui si
prova ogni specie di partita, e chi non deve entrare nei conti.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta

import pytest

from models import Gara, Match, db
from models.base import utc_now
from models.certificazione import Vista
from models.challenge.models import Challenge, ChallengeAttempt
from models.competition.gara_bye_challenge import GaraByeChallenge
from models.competition.models import Inscription
from models.individual_match.match_models import IndividualMatch
from models.kpi.attivita import (
    Funzione,
    leggi_attivita,
    non_registrati,
    persone_vere,
)
from models.kpi.presenze import presenze_in_gara, presenze_in_sfida
from models.kpi.user_metrics import UserMetricService
from models.location.models import BilliardHall
from models.match.models import TrioMatch
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

#: Mezzogiorno UTC: lo stesso giorno in Italia, estate e inverno.
QUANDO = datetime(2026, 12, 1, 12, 0)


def _utente(ruolo=UserRole.PLAYER, **campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=sigla, email=f"{sigla}@test.com", role=ruolo.value, **campi)
    user.set_password("x")
    return _salva(user)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _sala(nome="Sala vera") -> BilliardHall:
    return _salva(BilliardHall(name=f"{nome} {uuid.uuid4().hex[:6]}", city="Udine"))


def _gara(**campi) -> Gara:
    return _salva(
        Gara(
            name="Gara",
            number=1,
            date=date(2026, 12, 1),
            discipline=Discipline.NINE_BALL.value,
            status=GaraStatus.COMPLETED.value,
            distance=5,
            **campi,
        )
    )


def _partita(gara, uno, due, status=MatchStatus.CLOSED_UNILATERALLY, **campi) -> Match:
    return _salva(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=uno.id,
            player2_id=due.id if due else None,
            status=status.value,
            ended_at=QUANDO,
            **campi,
        )
    )


def _sfida(uno, due, status=MatchStatus.CONFIRMED_BY_BOTH, **campi) -> IndividualMatch:
    return _salva(
        IndividualMatch(
            player1_id=uno.id,
            player2_id=due.id,
            scheduled_at=QUANDO,
            ended_at=QUANDO,
            status=status,
            **campi,
        )
    )


def _chi_ha_giocato(presenze) -> list:
    return sorted(p.user_id for p in presenze)


class TestPresenze:
    def test_conta_anche_la_partita_confermata_dai_due(self, db_session):
        a, b = _utente(), _utente()
        _partita(_gara(), a, b, MatchStatus.CONFIRMED_BY_BOTH)
        assert _chi_ha_giocato(presenze_in_gara()) == [a.id, b.id]

    def test_in_tre_contano_tutti_una_volta(self, db_session):
        a, b, c = _utente(), _utente(), _utente()
        partita = _partita(_gara(), a, b, is_trio=True)
        _salva(
            TrioMatch(
                match_id=partita.id, player1_id=a.id, player2_id=b.id, player3_id=c.id
            )
        )
        assert _chi_ha_giocato(presenze_in_gara()) == [a.id, b.id, c.id]

    def test_fuori_la_x_le_prove_le_cancellate_e_quelle_in_corso(self, db_session):
        a, b = _utente(), _utente()
        _partita(_gara(), a, None, is_bye=True)
        _partita(_gara(is_prova=True), a, b)
        _partita(_gara(deleted_at=utc_now()), a, b)
        _partita(_gara(), a, b, MatchStatus.IN_PROGRESS)
        assert presenze_in_gara() == []

    def test_la_data_e_la_fine_della_partita_non_l_ultima_modifica(self, db_session):
        partita = _partita(_gara(), _utente(), _utente())
        partita.updated_at = QUANDO + timedelta(days=90)
        db.session.flush()
        assert {p.giorno for p in presenze_in_gara()} == {date(2026, 12, 1)}
        assert presenze_in_gara(dal=QUANDO + timedelta(days=1)) == []

    def test_la_sala_si_trova_anche_dal_nome(self, db_session):
        a, b, vera, scritta = _utente(), _utente(), _sala(), _sala()
        _partita(_gara(billiard_hall_id=vera.id), a, b)
        _partita(_gara(location=scritta.name), a, b)
        _partita(_gara(location="Casa mia"), a, b)
        sale = {p.sala_id for p in presenze_in_gara()}
        assert sale == {vera.id, scritta.id, None}

    def test_la_sfida_registrata_da_uno_non_e_confermata(self, db_session):
        a, ospite = _utente(), _utente(is_placeholder=True)
        _sfida(a, ospite, MatchStatus.CLOSED_UNILATERALLY, recorded_by_id=a.id)
        assert presenze_in_sfida(Vista.CONFERMATE) == []
        assert _chi_ha_giocato(presenze_in_sfida(Vista.TUTTE)) == [a.id, ospite.id]


class TestPersone:
    def test_chi_conta_e_chi_no(self, db_session):
        giocatore = _utente()
        ospite = _utente(is_placeholder=True)
        altri = [
            _utente(UserRole.ADMIN),
            _utente(is_fittizio=True),
            _utente(deleted_at=utc_now()),
        ]
        assert giocatore.id in persone_vere()
        assert not {ospite.id, *(u.id for u in altri)} & persone_vere().keys()
        assert non_registrati() == {ospite.id}


class TestRegistro:
    def _funzioni_di(self, user) -> set:
        return {a.funzione for a in leggi_attivita() if a.user_id == user.id}

    def test_ogni_funzione_ha_la_sua_voce(self, db_session):
        """Le query girano tutte, anche su un database vuoto."""
        assert leggi_attivita() == []
        assert leggi_attivita(dal=QUANDO) == []

    def test_farsi_iscrivere_non_e_iscriversi(self, db_session):
        da_solo, iscritto, direttore = _utente(), _utente(), _utente(UserRole.DIRECTOR)
        gara = _gara(director_id=direttore.id)
        _salva(Inscription(gara_id=gara.id, user_id=da_solo.id))
        _salva(
            Inscription(
                gara_id=gara.id, user_id=iscritto.id, inscribed_by_id=direttore.id
            )
        )
        assert self._funzioni_di(da_solo) == {Funzione.ISCRIZIONE}
        assert self._funzioni_di(iscritto) == set()
        assert self._funzioni_di(direttore) == {Funzione.ORGANIZZA}

    def test_dieci_prove_in_un_giorno_sono_un_attivita(self, db_session):
        a = _utente()
        esercizio = _salva(Challenge(description="x", image_path="/x.png"))
        for _ in range(10):
            _salva(
                ChallengeAttempt(
                    user_id=a.id, challenge_id=esercizio.id, attempted_at=QUANDO
                )
            )
        [attivita] = leggi_attivita()
        assert (attivita.user_id, attivita.funzione) == (a.id, Funzione.ALLENAMENTO)

    def test_la_prova_al_posto_della_x_non_e_allenamento(self, db_session):
        a = _utente()
        gara = _gara()
        esercizio = _salva(Challenge(description="x", image_path="/x.png"))
        prova = _salva(
            ChallengeAttempt(
                user_id=a.id,
                challenge_id=esercizio.id,
                attempted_at=QUANDO,
                completed=True,
            )
        )
        assert self._funzioni_di(a) == {Funzione.ALLENAMENTO}

        ponte = GaraByeChallenge.create_for_bye(gara.id, a.id, round_number=1)
        ponte.challenge_attempt_id = prova.id
        _salva(ponte)

        assert self._funzioni_di(a) == set()
        for metrica in ("tournament_drills_completed", "gare_with_drill_played"):
            assert UserMetricService.get_metric(a.id, metrica) == 1

    def test_l_avversario_non_registrato_non_e_un_utente_attivo(self, db_session):
        a, ospite = _utente(), _utente(is_placeholder=True)
        _sfida(a, ospite)
        assert {x.user_id for x in leggi_attivita()} == {a.id}
