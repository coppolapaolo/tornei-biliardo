"""L'elenco offline delle città e la sua migration (ADR-088).

Il file `data/geonames/citta_it.tsv` è la fonte, la migration
`20261220_citta_e_zona` lo carica. Qui si controlla che il file sia quello
che l'ADR dice (solo Italia, comuni, chiave coerente con la ricerca) e che la
migration sia idempotente e lasci intatti i profili esistenti.
"""

from __future__ import annotations

import csv
import importlib.util
import sqlite3
from pathlib import Path

import pytest

from utils.geo import normalizza_nome_citta

RADICE = Path(__file__).resolve().parents[3]
FILE = RADICE / "data" / "geonames" / "citta_it.tsv"
MIGRATION = RADICE / "migrations" / "20261220_citta_e_zona.py"


def _righe():
    with FILE.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def _migration():
    spec = importlib.util.spec_from_file_location("m_citta", MIGRATION)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_il_file_c_e_ed_e_italiano():
    righe = _righe()
    # I comuni italiani sono circa ottomila: un file molto più corto è
    # troncato, uno molto più lungo ha dentro frazioni o altri paesi.
    assert 7500 < len(righe) < 9000
    for r in righe:
        assert 35.0 < float(r["latitudine"]) < 47.2, r
        assert 6.5 < float(r["longitudine"]) < 18.6, r
        assert r["regione"], r


def test_la_chiave_e_quella_della_ricerca():
    """La colonna `chiave` è calcolata da chi genera il file; la ricerca usa
    `normalizza_nome_citta`. Se divergono, una città non si trova più."""
    diverse = [
        r["nome"] for r in _righe() if r["chiave"] != normalizza_nome_citta(r["nome"])
    ]
    assert diverse == []


def test_ci_sono_le_citta_che_ci_aspettiamo():
    per_nome = {r["nome"]: r for r in _righe()}
    # I nomi in italiano: il dump di GeoNames scrive «Rome», «Milan», «Turin».
    for nome, provincia in (
        ("Bologna", "BO"),
        ("Udine", "UD"),
        ("Roma", "RM"),
        ("Milano", "MI"),
        ("Torino", "TO"),
        ("Napoli", "NA"),
    ):
        assert per_nome[nome]["provincia"] == provincia
    assert not {"Rome", "Milan", "Turin", "Naples", "Venice"} & set(per_nome)
    assert "Bolognano" in per_nome and "Bolotana" in per_nome


@pytest.fixture
def db_vecchio(tmp_path):
    """Un DB com'era prima: `user` con una città scritta a mano."""
    percorso = tmp_path / "vecchio.db"
    conn = sqlite3.connect(percorso)
    conn.execute('CREATE TABLE "user" (id INTEGER PRIMARY KEY, home_city VARCHAR(100))')
    conn.execute("INSERT INTO \"user\" (id, home_city) VALUES (1, 'udine')")
    conn.commit()
    conn.close()
    return percorso


def test_migration_carica_ed_e_idempotente(db_vecchio):
    modulo = _migration()
    modulo.upgrade_sqlite(str(db_vecchio))
    modulo.upgrade_sqlite(str(db_vecchio))  # rilanciata non duplica

    conn = sqlite3.connect(db_vecchio)
    try:
        assert conn.execute("SELECT COUNT(*) FROM citta").fetchone()[0] == len(_righe())
        colonne = {r[1] for r in conn.execute('PRAGMA table_info("user")')}
        assert {"home_city_id", "home_radius_km"} <= colonne
        # Nessun backfill: la città scritta a mano resta com'era, senza id.
        assert conn.execute(
            'SELECT home_city, home_city_id, home_radius_km FROM "user"'
        ).fetchone() == ("udine", None, None)
        citta = {r[1] for r in conn.execute('PRAGMA table_info("citta")')}
        assert {"created_at", "updated_at"} <= citta
    finally:
        conn.close()


def test_migration_senza_tabella_user_non_solleva(tmp_path):
    percorso = tmp_path / "vuoto.db"
    sqlite3.connect(percorso).close()
    _migration().upgrade_sqlite(str(percorso))
    conn = sqlite3.connect(percorso)
    try:
        assert conn.execute("SELECT COUNT(*) FROM citta").fetchone()[0] > 7500
    finally:
        conn.close()


def test_la_migration_regge_la_tabella_nata_dal_modello(tmp_path):
    """Se l'app parte col codice nuovo prima della migration, `create_all`
    crea `citta` dal modello: `created_at`/`updated_at` NOT NULL e senza
    DEFAULT in SQL. La migration deve riuscire lo stesso, altrimenti
    `auto_deploy` la ritenta ogni notte e il deploy resta fermo."""
    from sqlalchemy import create_engine

    from models.location.citta import Citta

    db = tmp_path / "nata_dal_modello.db"
    motore = create_engine(f"sqlite:///{db}")
    Citta.__table__.create(motore)
    motore.dispose()
    conn = sqlite3.connect(db)
    conn.execute('CREATE TABLE "user" (id INTEGER PRIMARY KEY)')
    conn.commit()
    conn.close()

    _migration().upgrade_sqlite(str(db))

    conn = sqlite3.connect(db)
    quante, senza_data = conn.execute(
        "SELECT COUNT(*), SUM(created_at IS NULL OR updated_at IS NULL) FROM citta"
    ).fetchone()
    conn.close()
    assert quante > 7500
    assert senza_data == 0
