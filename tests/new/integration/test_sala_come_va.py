"""«Come va» una sala: chi la apre, e che cosa ci legge (ADR-129)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest

from models.base import db
from models.competition.models import Gara, Inscription
from models.individual_match.match_models import IndividualMatch
from models.kpi.calendario import istante, oggi
from models.location.models import BilliardHall
from models.match.models import Match
from models.statistiche.domanda import Periodo
from models.statistiche.pagina_sala import pagina_sala
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User, VenueManagement

pytestmark = pytest.mark.integration


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _utente(nome: str = "u") -> User:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=f"{nome}_{sigla}", email=f"{sigla}@test.com", role="player")
    user.set_password("x")
    return _salva(user)


def _sala(**campi) -> BilliardHall:
    nome = f"Sala {uuid.uuid4().hex[:6]}"
    return _salva(BilliardHall(name=nome, city="Udine", **campi))


def _gara(sala, *chi, giorni_fa=1, tavolo=None, **campi) -> Gara:
    """Una gara conclusa: i primi due hanno giocato, gli altri sono iscritti."""
    giorno = oggi() - timedelta(days=giorni_fa)
    base = dict(
        name=f"Gara {uuid.uuid4().hex[:6]}",
        number=1,
        date=giorno,
        discipline=Discipline.NINE_BALL.value,
        status=GaraStatus.COMPLETED.value,
        distance=5,
        billiard_hall_id=sala.id,
    )
    gara = _salva(Gara(**{**base, **campi}))
    for uno in chi:
        _salva(Inscription(gara_id=gara.id, user_id=uno.id))
    _salva(
        Match(
            gara_id=gara.id,
            round_number=1,
            player1_id=chi[0].id,
            player2_id=chi[1].id,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
            played_on_table=tavolo,
            ended_at=istante(giorno) + timedelta(hours=21),
        )
    )
    return gara


def _sfida(sala, uno, due, giorni_fa=1):
    quando = istante(oggi() - timedelta(days=giorni_fa)) + timedelta(hours=21)
    return _salva(
        IndividualMatch(
            player1_id=uno.id,
            player2_id=due.id,
            scheduled_at=quando,
            ended_at=quando,
            status=MatchStatus.CONFIRMED_BY_BOTH,
            billiard_hall_id=sala.id,
        )
    )


def _affida(sala, gestore) -> None:
    _salva(
        VenueManagement(user_id=gestore.id, venue_id=sala.id, assigned_by_id=gestore.id)
    )


class TestPagina:
    def test_conta_solo_questa_sala_e_solo_il_periodo(self, db_session):
        a, b, c = _utente(), _utente(), _utente()
        sala, altra = _sala(number_of_tables=2), _sala()
        _gara(sala, a, b, c, tavolo="2")
        _sfida(sala, a, b, giorni_fa=200)
        _sfida(altra, a, c)

        tre = pagina_sala(sala, Periodo.TRE_MESI, oggi())
        dodici = pagina_sala(sala, Periodo.DODICI_MESI, oggi())

        assert (tre.composizione.di_gara, tre.composizione.sfide) == (1, 0)
        assert dodici.composizione.sfide == 1
        assert [(t.nome, t.partite) for t in tre.tavoli] == [("1", 0), ("2", 1)]
        assert (tre.gare.quante, tre.gare.iscritti_in_media) == (1, 3)
        assert pagina_sala(altra, Periodo.TRE_MESI, oggi()).gare.quante == 0

    def test_la_prima_volta_si_conta_da_sempre(self, db_session):
        a, b = _utente(), _utente()
        sala = _sala()
        _sfida(sala, a, _utente(), giorni_fa=300)
        _gara(sala, a, b)

        pagina = pagina_sala(sala, Periodo.TRE_MESI, oggi())

        assert pagina.gare.prime_volte == 1

    def test_senza_partite_e_vuota(self, db_session):
        assert pagina_sala(_sala(), Periodo.SEMPRE, oggi()).vuota


class TestRotta:
    def test_la_apre_solo_chi_gestisce_la_sala(self, logged_in_client):
        client, user = logged_in_client()
        sala, altra = _sala(), _sala()
        _affida(altra, user)
        db.session.commit()

        assert client.get(f"/admin/venues/{sala.id}/come-va").status_code != 200
        assert "Come va" not in client.get(f"/admin/venues/{sala.id}").get_data(
            as_text=True
        )
        assert client.get(f"/admin/venues/{altra.id}/come-va").status_code == 200

    def test_mostra_i_grafici_e_nessun_nome_di_chi_gioca(self, logged_in_client):
        client, gestore = logged_in_client()
        direttore, a, b = _utente("direttore"), _utente("primo"), _utente("secondo")
        sala = _sala(number_of_tables=3)
        _affida(sala, gestore)
        for giorni in (1, 40, 80):
            _gara(sala, a, b, giorni_fa=giorni, tavolo="3", director_id=direttore.id)
            _sfida(sala, a, b, giorni_fa=giorni)
        db.session.commit()

        scheda = client.get(f"/admin/venues/{sala.id}").get_data(as_text=True)
        assert f"/admin/venues/{sala.id}/come-va" in scheda

        pagina = client.get(f"/admin/venues/{sala.id}/come-va").get_data(as_text=True)
        # Fuori da <main> l'app in sviluppo elenca gli utenti per il login rapido.
        pagina = pagina.split("<main", 1)[1].split("</main>", 1)[0]
        for disegno in ("c7-linea", "c7-settimana", "c7-tavoli", "c7-anelli"):
            assert f'class="{disegno}"' in pagina
        assert "3 gare ospitate" in pagina
        assert direttore.username in pagina
        assert a.username not in pagina and b.username not in pagina

    def test_una_sala_vuota_si_apre(self, logged_in_client):
        client, gestore = logged_in_client()
        sala = _sala()
        _affida(sala, gestore)
        db.session.commit()
        for periodo in Periodo:
            risposta = client.get(
                f"/admin/venues/{sala.id}/come-va?periodo={periodo.value}"
            )
            assert risposta.status_code == 200
