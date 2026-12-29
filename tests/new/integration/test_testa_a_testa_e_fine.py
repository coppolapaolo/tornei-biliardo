"""Il testa a testa, e la pagina di una sfida arrivata alla fine."""

import uuid
from datetime import timedelta

import pytest
from flask import g

from models import User, db
from models.base import utc_now
from models.individual_match.models import IndividualMatch, IndividualRack
from models.rating.models import MatchRatingHistory, RatingSystem
from models.sfide.fine import fine_di
from models.sfide.testa_a_testa import testa_a_testa as confronto_con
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


def _giocatore(**campi) -> User:
    nome = f"tt_{uuid.uuid4().hex[:8]}"
    user = User(
        username=nome, email=f"{nome}@test.com", role=UserRole.PLAYER.value, **campi
    )
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    return user


def _sfida(uno, due, triangoli, giorni=1, **campi) -> IndividualMatch:
    """``triangoli``: una lettera per triangolo, U se lo vince ``uno``."""
    quando = utc_now() - timedelta(days=giorni)
    punti = triangoli.count("U"), triangoli.count("D")
    dati = {
        "status": MatchStatus.CONFIRMED_BY_BOTH,
        "winner_id": (
            None if punti[0] == punti[1] else uno.id if punti[0] > punti[1] else due.id
        ),
        "ended_at": quando,
        "distance": max(punti),
        "discipline": Discipline.NINE_BALL.value,
        "player1_score": punti[0],
        "player2_score": punti[1],
        **campi,
    }
    sfida = IndividualMatch(
        player1_id=uno.id,
        player2_id=due.id,
        location="Sala Duello",
        scheduled_at=quando,
        is_race_to=True,
        **dati,
    )
    db.session.add(sfida)
    db.session.flush()
    for numero, chi in enumerate(triangoli, start=1):
        db.session.add(
            IndividualRack(
                match_id=sfida.id,
                rack_number=numero,
                winner_id=uno.id if chi == "U" else due.id,
            )
        )
    db.session.commit()
    return sfida


def _alla_distanza(uno, due, **campi) -> IndividualMatch:
    return _sfida(
        uno,
        due,
        "UDUU",
        status=MatchStatus.IN_PROGRESS,
        winner_id=None,
        ended_at=None,
        **campi,
    )


def _apri(app, chi, percorso):
    g.pop("_login_user", None)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = chi.get_id()
        sess["_fresh"] = True
    return client.get(percorso)


def _pagina(app, chi, percorso) -> str:
    risposta = _apri(app, chi, percorso)
    assert risposta.status_code == 200, risposta.status_code
    return risposta.get_data(as_text=True)


# ---------- Testa a testa ----------


def test_il_conto_e_visto_da_chi_legge(io, altro):
    _sfida(io, altro, "UUU", giorni=9)
    _sfida(altro, io, "UDUDU", giorni=5, discipline=Discipline.EIGHT_BALL.value)
    _sfida(io, altro, "UDUDU", giorni=2)
    _sfida(io, _giocatore(), "DDD")

    mio = confronto_con(altro, Domanda.di(io.id))
    suo = confronto_con(io, Domanda.di(altro.id))

    assert (mio.esiti.vinte, mio.esiti.perse) == (2, 1)
    assert (suo.esiti.vinte, suo.esiti.perse) == (1, 2)
    assert (mio.triangoli_vinti, mio.triangoli_persi) == (8, 5)
    assert (mio.all_ultimo.giocate, mio.all_ultimo.vinte) == (2, 1)
    assert [nodo.verso for nodo in mio.altalena.nodi] == [1, -1, 1]
    assert [d.esiti.giocate for d in mio.discipline] == [1, 2]
    assert mio.dal == Domanda.di(io.id).oggi - timedelta(days=9)


def test_le_ultime_partite_partono_dalla_piu_recente(io, altro):
    for giorni in (30, 1, 12):
        _sfida(io, altro, "UUU", giorni=giorni)
    ultime = confronto_con(altro, Domanda.di(io.id)).ultime
    assert [p.giorno for p in ultime] == sorted(
        (p.giorno for p in ultime), reverse=True
    )


def test_senza_partite_la_pagina_invita_a_giocare(app, io, altro):
    pagina = _pagina(app, io, f"/match/testa_a_testa/{altro.id}")
    assert "Non avete ancora giocato" in pagina
    assert f"opponent_id={altro.id}" in pagina


def test_contro_chi_non_e_registrato_si_gioca_e_non_si_propone(app, io):
    ospite = _giocatore(is_placeholder=True, created_by_id=io.id)
    pagina = _pagina(app, io, f"/match/testa_a_testa/{ospite.id}")
    assert "Gioca adesso" in pagina
    assert f"/match/proposals/create?opponent_id={ospite.id}" not in pagina


def test_il_testa_a_testa_con_se_stessi_non_esiste(app, io):
    assert _apri(app, io, f"/match/testa_a_testa/{io.id}").status_code != 200


# ---------- Fine partita ----------


def test_chi_deve_firmare_vede_il_risultato_dal_suo_lato(app, io, altro):
    sfida = _alla_distanza(altro, io, player1_confirmed=True)
    fine = fine_di(sfida, io.id)
    assert (fine.miei, fine.suoi, fine.esito) == (1, 3, "lost")
    assert fine.da_firmare and not fine.in_attesa

    pagina = _pagina(app, io, f"/match/matches/{sfida.id}")
    assert "Confermo 1–3" in pagina
    assert "Non è giusto" in pagina
    assert "Rigioca adesso" not in pagina


def test_chi_ha_firmato_puo_rigiocare_o_togliere_l_ultimo_triangolo(app, io, altro):
    sfida = _alla_distanza(io, altro, player1_confirmed=True)
    pagina = _pagina(app, io, f"/match/matches/{sfida.id}")
    assert f"Manca la conferma di {altro.username}" in pagina
    assert "Rigioca adesso" in pagina
    assert "Annulla ultimo triangolo" in pagina
    assert "Confermo" not in pagina


def test_finche_si_gioca_non_c_e_una_fine(io, altro):
    in_corso = {"status": MatchStatus.IN_PROGRESS, "winner_id": None, "ended_at": None}
    assert fine_di(_sfida(io, altro, "UDU", distance=5, **in_corso), io.id) is None
    libera = _sfida(io, altro, "UDU", distance=None, **in_corso)
    assert fine_di(libera, io.id) is None

    libera.player2_confirmed = True
    assert fine_di(libera, io.id).da_firmare


def test_la_sfida_confermata_dice_l_elo_e_non_si_tocca_piu(app, io, altro):
    sfida = _sfida(io, altro, "UDUU")
    db.session.add(
        MatchRatingHistory(
            individual_match_id=sfida.id,
            user_id=io.id,
            rating_system=RatingSystem.ELO_GLOBAL,
            old_rating=1500.2,
            new_rating=1508.9,
            delta=8.7,
        )
    )
    db.session.commit()
    pagina = _pagina(app, io, f"/match/matches/{sfida.id}")
    assert "+9 di Elo" in pagina
    assert "Annulla ultimo triangolo" not in pagina
    assert fine_di(sfida, altro.id).elo is None


def test_fra_voi_due_non_conta_la_sfida_che_si_guarda(io, altro):
    _sfida(io, altro, "DDD", giorni=9)
    _sfida(io, altro, "UUU", giorni=5)
    fine = fine_di(_sfida(io, altro, "UUU"), io.id)
    assert (fine.fra_voi.vinte, fine.fra_voi.perse) == (1, 1)
    assert fine.precedenti == ["lost", "won"]


def test_dopo_un_forfait_i_triangoli_non_raccontano_il_risultato(app, io, altro):
    sfida = _sfida(
        io,
        altro,
        "UUD",
        status=MatchStatus.CLOSED_UNILATERALLY,
        winner_id=altro.id,
        distance=5,
        player2_score=5,
    )
    fine = fine_di(sfida, io.id)
    assert fine.esito == "lost"
    assert fine.altalena is None and fine.racconto is None
    assert "Com&#39;è andata" not in _pagina(app, io, f"/match/matches/{sfida.id}")


def test_un_triangolo_tolto_non_entra_nell_altalena(io, altro):
    sfida = _sfida(io, altro, "UDUU")
    db.session.add(
        IndividualRack(
            match_id=sfida.id, rack_number=9, winner_id=altro.id, is_deleted=True
        )
    )
    db.session.commit()
    assert len(fine_di(sfida, io.id).altalena.nodi) == 4
