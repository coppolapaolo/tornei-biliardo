"""Il giudizio vale solo per le gare concluse dopo il suo arrivo (ADR-091).

Decisione del committente del 2026-12-20. Il confine è la riga di
`giudizio_attivazione` che la migration scrive una volta sola; il momento
che si confronta è `gara.completed_at`, scritto da `StateService.complete`.

Nei test lo schema nasce da `db.create_all()` e la riga non c'è: allora non
c'è confine, e conta solo che la gara abbia un momento di conclusione. Questi
test scrivono la riga quando serve.
"""

from __future__ import annotations

import importlib.util
import sqlite3
import time
from datetime import timedelta
from pathlib import Path

import pytest

from models.base import utc_now
from models.exceptions import PermissionDeniedError
from models.giudizio.models import GiudizioAttivazione
from models.giudizio.service import (
    GiudizioService,
    avvisa_chi_puo_giudicare,
    chi_puo_giudicare,
    conclusa_col_giudizio,
    da_giudicare,
    inizio_del_giudizio,
    puo_giudicare,
)
from models.status_enum import GaraStatus
from models.user.role_enum import UserRole
from tests.new.unit.test_giudizio_gara import _gara, _partita, _utente

_RADICE = Path(__file__).resolve().parents[3]


def _attiva(db_session, quando):
    db_session.add(GiudizioAttivazione(id=1, attivato_at=quando))
    db_session.commit()


def _gara_giocata(db_session, **extra):
    org = _utente(db_session, UserRole.DIRECTOR)
    a, b = _utente(db_session), _utente(db_session)
    gara = _gara(db_session, org, **extra)
    _partita(db_session, gara, a, b)
    db_session.commit()
    return gara, a, b


def test_gara_conclusa_prima_dell_arrivo_non_si_giudica(db_session):
    adesso = utc_now()
    gara, a, _b = _gara_giocata(db_session, completed_at=adesso - timedelta(days=3))
    _attiva(db_session, adesso - timedelta(hours=1))

    assert not conclusa_col_giudizio(gara)
    assert not puo_giudicare(gara, a)
    assert not da_giudicare(gara, a)
    assert chi_puo_giudicare(gara) == []
    assert avvisa_chi_puo_giudicare(gara.id) == 0
    with pytest.raises(PermissionDeniedError):
        GiudizioService.giudica(gara.id, a.id, 4)
    with pytest.raises(PermissionDeniedError):
        GiudizioService.segnala_non_giocata(gara.id, a.id)


def test_gara_conclusa_dopo_l_arrivo_si_giudica(db_session):
    adesso = utc_now()
    gara, a, b = _gara_giocata(db_session, completed_at=adesso)
    _attiva(db_session, adesso - timedelta(hours=1))

    assert conclusa_col_giudizio(gara)
    assert da_giudicare(gara, a)
    assert chi_puo_giudicare(gara) == sorted([a.id, b.id])


def test_gara_senza_momento_di_conclusione_conta_come_prima(db_session):
    """Le gare concluse prima che la colonna esistesse hanno NULL."""
    gara, a, _b = _gara_giocata(db_session, completed_at=None)
    assert inizio_del_giudizio() is None
    assert not puo_giudicare(gara, a)


def test_senza_riga_di_attivazione_non_c_e_confine(db_session):
    """Il comportamento dichiarato per gli schemi nati da `db.create_all()`."""
    gara, a, _b = _gara_giocata(
        db_session, completed_at=utc_now() - timedelta(days=400)
    )
    assert inizio_del_giudizio() is None
    assert puo_giudicare(gara, a)


def test_chiudere_la_gara_ne_registra_il_momento(db_session):
    from models.competition.state_service import StateService

    gara, _a, _b = _gara_giocata(
        db_session, stato=GaraStatus.PLAYING, completed_at=None
    )
    prima = utc_now()
    StateService.complete(gara)
    chiusa = db_session.get(type(gara), gara.id)
    assert chiusa.status == GaraStatus.COMPLETED.value
    assert chiusa.completed_at is not None and chiusa.completed_at >= prima


# ── La migration ─────────────────────────────────────────────────────────────


def _migration():
    percorso = _RADICE / "migrations" / "20261220_giudizio_gara.py"
    spec = importlib.util.spec_from_file_location("m_giudizio_rilascio", percorso)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_la_migration_rieseguita_non_sposta_la_data(tmp_path):
    db = str(tmp_path / "prova.db")
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE gara (id INTEGER PRIMARY KEY, status VARCHAR)")
    conn.execute("INSERT INTO gara (id, status) VALUES (1, 'completed')")
    conn.commit()
    conn.close()

    migration = _migration()
    migration.upgrade_sqlite(db)
    conn = sqlite3.connect(db)
    prima = conn.execute("SELECT attivato_at FROM giudizio_attivazione").fetchall()
    conn.close()

    time.sleep(0.01)
    migration.upgrade_sqlite(db)
    conn = sqlite3.connect(db)
    dopo = conn.execute("SELECT attivato_at FROM giudizio_attivazione").fetchall()
    gara = conn.execute("SELECT completed_at FROM gara WHERE id = 1").fetchone()
    conn.close()

    assert len(prima) == 1 and prima == dopo
    # La gara già conclusa non riceve un momento di conclusione inventato.
    assert gara == (None,)
