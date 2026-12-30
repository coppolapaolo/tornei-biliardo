"""I due totali sulla scheda di una sala: chi ci ha giocato e quante partite.

Fino al 2026-12-30 «Partite giocate» contava le sole sfide e «Utenti attivi»
chi si era detto disponibile: una sala piena di gare risultava vuota.
"""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime

import pytest

from models import Gara, Match, db
from models.individual_match.match_models import IndividualMatch
from models.kpi.sale import ContoSala, conti_delle_sale
from models.location.models import BilliardHall, UserLocationAvailability
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

QUANDO = datetime(2026, 12, 1, 12, 0)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _utente() -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=sigla, email=f"{sigla}@test.com", role=UserRole.PLAYER.value)
    user.set_password("x")
    return _salva(user)


def _sala(**campi) -> BilliardHall:
    return _salva(
        BilliardHall(name=f"Sala {uuid.uuid4().hex[:6]}", city="Udine", **campi)
    )


def _partita(uno, due, **campi) -> Match:
    gara = _salva(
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
    return _salva(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=uno.id,
            player2_id=due.id,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
            ended_at=QUANDO,
        )
    )


def _sfida(uno, due, status=MatchStatus.CONFIRMED_BY_BOTH, **campi):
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


def test_contano_le_partite_di_gara_e_le_sfide(db_session):
    a, b, c = _utente(), _utente(), _utente()
    sala = _sala()
    _partita(a, b, billiard_hall_id=sala.id)
    _sfida(a, c, billiard_hall_id=sala.id)

    assert conti_delle_sale()[sala.id] == ContoSala(giocatori=3, partite=2)


def test_solo_le_sfide_confermate_per_collegamento_o_per_nome(db_session):
    a, b = _utente(), _utente()
    sala, altra = _sala(), _sala()
    _sfida(a, b, location=sala.name)
    _sfida(a, b, location=sala.name, billiard_hall_id=sala.id)
    _sfida(a, b, location=sala.name, billiard_hall_id=altra.id)
    _sfida(a, b, MatchStatus.CANCELLED, location=sala.name)

    conti = conti_delle_sale()

    assert conti[sala.id] == ContoSala(giocatori=2, partite=2)
    assert conti[altra.id] == ContoSala(giocatori=2, partite=1)


def test_chi_e_solo_disponibile_non_ci_ha_giocato(db_session):
    sala = _sala()
    _salva(
        UserLocationAvailability(
            user_id=_utente().id, billiard_hall_id=sala.id, is_available=True
        )
    )

    assert conti_delle_sale()[sala.id] == ContoSala(giocatori=0, partite=0)


def _totali(pagina: str) -> list:
    return re.findall(r'class="badge [^"]*fs-6">(\d+)<', pagina)


@pytest.mark.parametrize("ruolo", ["player", "admin"])
def test_la_scheda_mostra_i_totali_e_i_tipi_di_tavolo(logged_in_client, ruolo):
    client, _chi = logged_in_client(role=ruolo)
    a, b, c = _utente(), _utente(), _utente()
    sala = _sala()
    sala.set_table_types(["Pool 9 piedi"])
    _partita(a, b, billiard_hall_id=sala.id)
    _sfida(a, c, billiard_hall_id=sala.id)
    db.session.commit()

    risposta = client.get(f"/admin/venues/{sala.id}")

    assert risposta.status_code == 200
    pagina = risposta.get_data(as_text=True)
    assert _totali(pagina) == ["3", "2"]
    assert "Pool 9 piedi" in pagina


def test_l_elenco_dell_amministratore_si_apre(logged_in_client):
    client, _admin = logged_in_client(role="admin")
    sala = _sala()
    _partita(_utente(), _utente(), billiard_hall_id=sala.id)
    db.session.commit()

    risposta = client.get("/admin/venues")

    assert risposta.status_code == 200
    assert '<span class="badge bg-primary">2</span>' in risposta.get_data(as_text=True)
