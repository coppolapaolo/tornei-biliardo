"""Il giudizio dopo la gara, attraverso le route (ADR-091).

Il giunto pagina↔server: chi apre una gara conclusa da giudicare trova la
pagina del giudizio, la croce lo riporta alla gara con un richiamo, il voto e
la segnalazione arrivano al servizio, chi organizza non vede niente, e il voto
compare nel profilo pubblico di chi organizza.
"""

from __future__ import annotations

import uuid
from datetime import date

from flask import g

from models.base import db, utc_now
from models.competition.models import Gara, Inscription
from models.giudizio.models import GiudizioGara
from models.match.models import Match
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole


def _utente(ruolo=UserRole.PLAYER) -> int:
    s = uuid.uuid4().hex[:8]
    u = User(
        username=f"r_{s}", email=f"r_{s}@test.local", role=ruolo.value, is_verified=True
    )
    u.set_password("test1234")
    db.session.add(u)
    db.session.commit()
    return u.id


def _login(client, user_id: int) -> None:
    # In questa suite `g` non è per-richiesta: senza toglierlo, Flask-Login
    # continuerebbe a vedere l'utente di prima (tests/CLAUDE.md).
    g.pop("_login_user", None)
    with client.session_transaction() as session:
        session["_user_id"] = db.session.get(User, user_id).get_id()
        session["_fresh"] = True


def _gara_conclusa(org_id: int, a_id: int, b_id: int, **extra) -> int:
    valori = dict(
        name=f"Sabato {uuid.uuid4().hex[:5]}",
        number=1,
        date=date(2026, 12, 12),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        status=GaraStatus.COMPLETED.value,
        completed_at=utc_now(),
        director_id=org_id,
        matchmaking_strategy="amalfi",
    )
    valori.update(extra)
    g = Gara(**valori)
    db.session.add(g)
    db.session.flush()
    for uid in (a_id, b_id):
        db.session.add(Inscription(gara_id=g.id, user_id=uid))
    db.session.add(
        Match(
            gara_id=g.id,
            round_number=1,
            player1_id=a_id,
            player2_id=b_id,
            player1_score=5,
            player2_score=2,
            status=MatchStatus.CLOSED_UNILATERALLY.value,
        )
    )
    db.session.commit()
    return g.id


def _scena():
    org, a, b = _utente(UserRole.DIRECTOR), _utente(), _utente()
    return org, a, b, _gara_conclusa(org, a, b)


def test_aprendo_la_gara_conclusa_si_trova_il_giudizio(app, client):
    with app.app_context():
        org, a, _b, gara_id = _scena()
        _login(client, a)
        r = client.get(f"/admin/gara/{gara_id}")
        assert r.status_code == 302
        assert f"/player/gara/{gara_id}/giudizio" in r.headers["Location"]

        pagina = client.get(f"/player/gara/{gara_id}/giudizio").get_data(as_text=True)
        assert (
            "Com&#39;è andata la gara?" in pagina or "Com'è andata la gara?" in pagina
        )
        assert 'name="voto"' in pagina and 'value="ben_organizzata"' in pagina
        assert "La gara non si è giocata" in pagina
        assert db.session.get(User, org).username in pagina
        assert "il voto si vede da 5 giudizi" in pagina


def test_la_croce_porta_alla_gara_col_richiamo(app, client):
    with app.app_context():
        _org, a, _b, gara_id = _scena()
        _login(client, a)
        r = client.get(f"/admin/gara/{gara_id}?giudizio=dopo")
        assert r.status_code == 200
        assert f"/player/gara/{gara_id}/giudizio" in r.get_data(as_text=True)


def test_dare_il_giudizio_lo_registra_e_torna_alla_gara(app, client):
    with app.app_context():
        _org, a, _b, gara_id = _scena()
        _login(client, a)
        r = client.post(
            f"/player/gara/{gara_id}/giudizio",
            data={"voto": "4", "etichette": ["puntuale", "bel_clima"]},
        )
        assert r.status_code == 302
        assert f"/admin/gara/{gara_id}" in r.headers["Location"]
        g = GiudizioGara.query.filter_by(gara_id=gara_id, user_id=a).one()
        assert g.voto == 4
        assert [e.value for e in g.etichette] == ["puntuale", "bel_clima"]

        # Giudicato: la gara si apre normalmente, senza richiamo.
        r = client.get(f"/admin/gara/{gara_id}")
        assert r.status_code == 200
        assert f"/player/gara/{gara_id}/giudizio" not in r.get_data(as_text=True)
        # E la pagina del giudizio rimanda alla gara.
        assert client.get(f"/player/gara/{gara_id}/giudizio").status_code == 302


def test_voto_mancante_non_registra_niente(app, client):
    with app.app_context():
        _org, a, _b, gara_id = _scena()
        _login(client, a)
        r = client.post(f"/player/gara/{gara_id}/giudizio", data={})
        assert r.status_code == 302
        assert "/giudizio" in r.headers["Location"]
        assert GiudizioGara.query.filter_by(gara_id=gara_id).count() == 0


def test_la_segnalazione_si_registra(app, client):
    with app.app_context():
        _org, a, _b, gara_id = _scena()
        _login(client, a)
        r = client.post(f"/player/gara/{gara_id}/non-giocata")
        assert r.status_code == 302
        g = GiudizioGara.query.filter_by(gara_id=gara_id, user_id=a).one()
        assert g.non_giocata and g.voto is None


def test_chi_organizza_non_trova_il_giudizio(app, client):
    with app.app_context():
        org, _a, _b, gara_id = _scena()
        _login(client, org)
        assert client.get(f"/player/gara/{gara_id}/giudizio").status_code == 302
        client.post(f"/player/gara/{gara_id}/giudizio", data={"voto": "5"})
        assert GiudizioGara.query.filter_by(gara_id=gara_id).count() == 0


def test_la_gara_di_prova_non_porta_al_giudizio(app, client):
    with app.app_context():
        org, a, b = _utente(UserRole.DIRECTOR), _utente(), _utente()
        gara_id = _gara_conclusa(org, a, b, is_prova=True)
        _login(client, a)
        # La prova è invisibile agli altri (ADR-058); in ogni caso il giudizio
        # non si apre e non si registra.
        r = client.get(f"/player/gara/{gara_id}/giudizio")
        assert r.status_code in (302, 404)
        assert "/giudizio" not in r.headers.get("Location", "")
        client.post(f"/player/gara/{gara_id}/giudizio", data={"voto": "5"})
        assert GiudizioGara.query.filter_by(gara_id=gara_id).count() == 0


def test_il_voto_compare_nel_profilo_di_chi_organizza(app, client):
    with app.app_context():
        org = _utente(UserRole.DIRECTOR)
        giocatori = [_utente() for _ in range(6)]
        gare = [_gara_conclusa(org, giocatori[i], giocatori[i + 1]) for i in (0, 2, 4)]
        visitatore = _utente()
        _login(client, visitatore)
        pagina = client.get(f"/player/profile/{org}").get_data(as_text=True)
        assert "Gare organizzate" in pagina
        assert "ne mancano 5" in pagina

        for gara_id, (x, y) in zip(gare, [(0, 1), (2, 3), (4, 5)]):
            for uid, voto in ((giocatori[x], "5"), (giocatori[y], "4")):
                _login(client, uid)
                client.post(f"/player/gara/{gara_id}/giudizio", data={"voto": voto})
        assert GiudizioGara.query.count() == 6

        _login(client, visitatore)
        pagina = client.get(f"/player/profile/{org}").get_data(as_text=True)
        assert "4,5" in pagina
        assert "su 6 giudizi" in pagina


def test_la_gara_conclusa_prima_dell_arrivo_si_apre_come_sempre(app, client):
    """Decisione del 2026-12-20: niente reindirizzamento e niente richiamo per
    una gara conclusa prima che il giudizio arrivasse su questo database."""
    from datetime import timedelta

    from models.giudizio.models import GiudizioAttivazione

    with app.app_context():
        adesso = utc_now()
        org, a, b = _utente(UserRole.DIRECTOR), _utente(), _utente()
        gara_id = _gara_conclusa(org, a, b, completed_at=adesso - timedelta(days=2))
        db.session.add(GiudizioAttivazione(id=1, attivato_at=adesso))
        db.session.commit()
        _login(client, a)

        r = client.get(f"/admin/gara/{gara_id}")
        assert r.status_code == 200
        assert f"/player/gara/{gara_id}/giudizio" not in r.get_data(as_text=True)
        assert client.get(f"/player/gara/{gara_id}/giudizio").status_code == 302
        r = client.post(f"/player/gara/{gara_id}/non-giocata")
        assert GiudizioGara.query.filter_by(gara_id=gara_id).count() == 0
