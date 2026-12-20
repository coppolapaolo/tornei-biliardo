"""Il giudizio dopo la gara: i sei rilievi della revisione della PR #788.

Uno per correzione: il voto mancante nel CHECK, il terzo giocatore del trio,
l'insieme dei giocatori caricato una volta sola, l'avviso di contesa mandato
una volta sola anche se il conto ripassa dalla soglia, la cattura della guida
che non va reindirizzata, la posizione mostrata a pari merito.
"""

from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from sqlalchemy.exc import IntegrityError

from models.giudizio import service as giudizio_service
from models.giudizio.models import GaraContesa, GiudizioGara
from models.giudizio.service import GiudizioService, chi_puo_giudicare, puo_giudicare
from models.match.models import TrioMatch
from models.notification.models import Notification, NotificationType
from models.status_enum import MatchStatus
from models.user.role_enum import UserRole
from tests.new.unit.test_giudizio_gara import _gara, _partita, _utente
from tests.new.unit.test_giudizio_gara import scena  # noqa: F401  la fixture

_RADICE = Path(__file__).resolve().parents[3]


# ── 1. Il voto mancante ──────────────────────────────────────────────────────


def test_un_voto_mancante_senza_segnalazione_lo_rifiuta_lo_schema(
    db_session, scena  # noqa: F811
):
    """In SQL un CHECK che vale NULL passa: il ramo del voto chiede NOT NULL."""
    gara, _org, (a, _b, _c) = scena
    db_session.add(
        GiudizioGara(gara_id=gara.id, user_id=a.id, voto=None, non_giocata=False)
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def _migration():
    percorso = _RADICE / "migrations" / "20261220_giudizio_gara.py"
    spec = importlib.util.spec_from_file_location("m_giudizio", percorso)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_la_migration_rifiuta_il_voto_mancante_ed_e_idempotente(tmp_path):
    db = str(tmp_path / "prova.db")
    migration = _migration()
    migration.upgrade_sqlite(db)
    migration.upgrade_sqlite(db)
    conn = sqlite3.connect(db)
    riga = "INSERT INTO giudizio_gara (gara_id, user_id, voto, non_giocata, created_at, updated_at) VALUES (1, {u}, {v}, {n}, '2026-12-20', '2026-12-20')"  # noqa: E501
    conn.execute(riga.format(u=1, v=4, n=0))
    for u, v, n in ((2, "NULL", 0), (3, 4, 1), (4, 9, 0)):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(riga.format(u=u, v=v, n=n))
    tabelle = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    conn.close()
    assert "gara_contesa" in tabelle


# ── 2. Il terzo giocatore del trio ───────────────────────────────────────────


def test_il_terzo_giocatore_del_trio_giudica(db_session):
    org = _utente(db_session, UserRole.DIRECTOR)
    a, b, c = (_utente(db_session) for _ in range(3))
    gara = _gara(db_session, org)
    partita = _partita(db_session, gara, a, b, is_trio=True)
    db_session.add(
        TrioMatch(
            match_id=partita.id,
            player1_id=a.id,
            player2_id=b.id,
            player3_id=c.id,
            is_completed=True,
        )
    )
    db_session.commit()
    assert puo_giudicare(gara, c)
    assert c.id in chi_puo_giudicare(gara)


def test_il_trio_non_finito_non_basta(db_session):
    org = _utente(db_session, UserRole.DIRECTOR)
    a, b, c = (_utente(db_session) for _ in range(3))
    gara = _gara(db_session, org)
    partita = _partita(
        db_session, gara, a, b, stato=MatchStatus.IN_PROGRESS, is_trio=True
    )
    db_session.add(
        TrioMatch(
            match_id=partita.id, player1_id=a.id, player2_id=b.id, player3_id=c.id
        )
    )
    db_session.commit()
    assert not puo_giudicare(gara, c)


# ── 3. Niente N+1 alla chiusura della gara ───────────────────────────────────


def test_chi_puo_giudicare_carica_i_giocatori_una_volta(
    scena, monkeypatch  # noqa: F811
):
    gara, _org, giocatori = scena
    originale = giudizio_service._giocatori_della_gara
    chiamate = []

    def spia(gara_id):
        chiamate.append(gara_id)
        return originale(gara_id)

    monkeypatch.setattr(giudizio_service, "_giocatori_della_gara", spia)
    assert chi_puo_giudicare(gara) == sorted(g.id for g in giocatori)
    assert chiamate == [gara.id]


# ── 4. La contesa, scritta una volta sola ────────────────────────────────────


def test_la_contesa_ripassata_dalla_soglia_resta_una(db_session):
    """La riassegnazione cancella un giudizio: il conto scende e risale. La
    contesa resta una riga, e dal 2026-12-20 non avvisa nessuno (ADR-093)."""
    admin = _utente(db_session, UserRole.ADMIN)
    org = _utente(db_session, UserRole.DIRECTOR)
    a, b, c, d = (_utente(db_session) for _ in range(4))
    gara = _gara(db_session, org)
    _partita(db_session, gara, a, b)
    _partita(db_session, gara, c, d)
    db_session.commit()

    GiudizioService.segnala_non_giocata(gara.id, a.id)
    GiudizioService.segnala_non_giocata(gara.id, b.id)
    GiudizioGara.query.filter_by(gara_id=gara.id, user_id=b.id).delete()
    db_session.commit()
    GiudizioService.segnala_non_giocata(gara.id, c.id)

    avvisi = Notification.query.filter_by(
        notification_type=NotificationType.GARA_CONTESTATA, user_id=admin.id
    ).all()
    assert avvisi == []
    assert GaraContesa.query.filter_by(gara_id=gara.id).count() == 1


def test_una_contesa_per_gara_sta_nello_schema():
    colonna = GaraContesa.__table__.c.gara_id
    assert colonna.unique and not colonna.nullable


# ── 5. La cattura della classifica nella guida ───────────────────────────────


def test_la_cattura_della_classifica_non_va_al_giudizio():
    """Marco Rossi ha giocato la gara 1, conclusa: senza `giudizio=dopo` la
    pagina lo porterebbe alla tavola del giudizio, e la cattura cliccherebbe
    una linguetta che non c'è."""
    manifest = yaml.safe_load(
        (_RADICE / "help_content" / "screenshots.yaml").read_text(encoding="utf-8")
    )
    voci = manifest["shots"]
    voce = next(v for v in voci if v["id"] == "gara-classifica")
    assert "giudizio=dopo" in voce["route"]


# ── 6. La posizione mostrata a pari merito ───────────────────────────────────


def _righe(*coppie):
    return [
        SimpleNamespace(
            user_id=uid,
            position=pos,
            posizione_mostrata=mostrata,
            matches_won=2,
            rack_difference=6,
        )
        for uid, pos, mostrata in coppie
    ]


def test_a_pari_merito_si_mostra_la_posizione_piu_alta(monkeypatch):
    """SPECIFICHE.md, «Come si mostra il pari merito»: il sorteggio mette uno
    al 2° posto, ma si mostra 1° pari merito."""
    from models.classification.models import RoundClassification
    from models.competition.spareggio_service import SpareggioService
    from routes.player.giudizio import piazzamento_di

    monkeypatch.setattr(
        RoundClassification,
        "ordered_for_display",
        staticmethod(lambda gara_id, turno: _righe((1, 1, 1), (2, 2, 1), (3, 3, 3))),
    )
    monkeypatch.setattr(
        SpareggioService, "effective_final_round", staticmethod(lambda gara: 3)
    )
    gara = SimpleNamespace(id=1)
    secondo = piazzamento_di(gara, 2)  # type: ignore[arg-type]
    assert secondo and secondo["posto"] == 1 and secondo["pari_merito"]
    terzo = piazzamento_di(gara, 3)  # type: ignore[arg-type]
    assert terzo and terzo["posto"] == 3 and not terzo["pari_merito"]
