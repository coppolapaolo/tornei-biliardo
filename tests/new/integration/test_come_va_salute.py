"""«Salute»: dal registro e dai lavori alla pagina (ADR-127)."""

from __future__ import annotations

import importlib
import sqlite3
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from models import db
from models.base import utc_now
from models.kpi import gare_e_sfide
from models.kpi.calendario import istante
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.presenze import Presenza
from models.kpi.salute import pagina_salute, quanti_problemi
from models.notification.push_models import PushSubscription
from models.salute.consegne import Canale, annota_mancate
from models.salute.models import (
    TUTTE,
    ErroriDelGiorno,
    MancataConsegna,
    TempiDelGiorno,
)
from models.salute.service import SaluteService
from models.user.role_enum import UserRole
from tests.new.integration.test_come_va_arrivi import OGGI, _riga
from tests.new.integration.test_come_va_persone import _utente

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def lavori(app, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "JOBS_DIR", str(tmp_path / "lavori"))
    return tmp_path / "lavori"


def _errore(giorni_fa: int, stato: int = 500, endpoint="main.index", volte=1) -> None:
    db.session.add(
        ErroriDelGiorno(
            giorno=oggi_in_italia() - timedelta(days=giorni_fa),
            stato=stato,
            endpoint=endpoint,
            volte=volte,
        )
    )
    db.session.flush()


def test_rimisurare_non_raddoppia(app, db_session, tmp_path, monkeypatch):
    registro = tmp_path / "a.log"
    monkeypatch.setitem(app.config, "ACCESS_LOG", str(registro))
    guasta = _riga(datetime(2026, 12, 29, 12)).replace(" 200 ", " 500 ")
    registro.write_text(
        _riga(datetime(2026, 12, 28, 11)) + _riga(datetime(2026, 12, 29, 11)) + guasta
    )
    for _volta in range(2):
        assert len(SaluteService.aggiorna(al=OGGI)) == 1
    riga = db.session.execute(
        select(TempiDelGiorno).where(TempiDelGiorno.endpoint == TUTTE)
    ).scalar_one()
    assert (riga.richieste, riga.lente, riga.mediana) == (1, 0, 0.1)
    assert db.session.scalar(select(func.sum(ErroriDelGiorno.volte))) == 1


def test_gli_errori_del_server_vengono_prima(db_session):
    _errore(1, 404, volte=50)
    _errore(2, 500)
    _errore(3, 500, volte=2)
    _errore(8, 500, endpoint="main.storico_gare")  # troppo vecchio
    righe = pagina_salute().errori
    assert [(r.stato, r.volte) for r in righe] == [(500, 3), (404, 50)]


def test_i_problemi_di_ieri_e_i_lavori_non_riusciti(db_session, lavori):
    assert quanti_problemi() == 0
    _errore(1, 500)
    _errore(1, 404)
    _errore(2, 500, endpoint="auth.login")
    assert quanti_problemi() == 1
    lavori.mkdir()
    (lavori / "copia.json").write_text(
        f'{{"quando": "{utc_now().isoformat()}", "riuscito": false, "dettaglio": ""}}'
    )
    assert quanti_problemi() == 2


def test_le_consegne_mancate_si_contano_per_canale(db_session):
    annota_mancate(Canale.PUSH, ["stato 403", "Timeout"])
    annota_mancate(Canale.EMAIL, [])
    db.session.add(
        MancataConsegna(
            canale="email", motivo="x", created_at=utc_now() - timedelta(days=20)
        )
    )
    db.session.flush()
    assert pagina_salute().mancate == {Canale.PUSH: 2, Canale.EMAIL: 0}


def test_annotare_una_consegna_non_solleva_mai(monkeypatch):
    def guasto(*_a):
        raise RuntimeError

    monkeypatch.setattr("models.salute.consegne._scrivi", guasto)
    annota_mancate(Canale.PUSH, ["x"])


def test_avvisi_accesi_e_passaggio_alle_sfide(db_session, monkeypatch):
    solo_gara, tutte_e_due, sfida_prima = _utente(), _utente(), _utente()
    adesso = istante(oggi_in_italia())

    def presenza(user, giorni_fa):
        return Presenza(("x", 1), user.id, adesso - timedelta(days=giorni_fa), None)

    monkeypatch.setattr(
        gare_e_sfide,
        "presenze_in_gara",
        lambda dal=None: [
            presenza(u, 5) for u in (solo_gara, tutte_e_due, sfida_prima)
        ],
    )
    monkeypatch.setattr(
        gare_e_sfide,
        "presenze_in_sfida",
        lambda vista, dal=None: [presenza(tutte_e_due, 2), presenza(sfida_prima, 9)],
    )
    for n in range(2):
        db.session.add(
            PushSubscription(
                user_id=tutte_e_due.id, endpoint=f"https://x/{n}", p256dh="a", auth="b"
            )
        )
    db.session.flush()
    avvisi = gare_e_sfide.avvisi_accesi(adesso)
    assert avvisi.dispositivi == 2
    assert (avvisi.solo_gare.quanti, avvisi.solo_gare.su) == (0, 1)
    assert (avvisi.anche_sfide.quanti, avvisi.anche_sfide.su) == (1, 2)
    # Chi giocava sfide già prima non è passato dalla gara alla sfida.
    passati = gare_e_sfide.dalla_gara_alla_sfida()
    assert (passati.quanti, passati.su) == (1, 3)


class TestPagina:
    def _apri(self, app, utente, indirizzo="/admin/kpi/salute"):
        db.session.commit()
        client = app.test_client()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client.get(indirizzo)

    def test_un_giocatore_non_entra(self, app, db_session):
        assert self._apri(app, _utente()).status_code == 403

    def test_senza_misure_si_apre(self, app, db_session):
        testo = self._apri(app, _utente(UserRole.ADMIN)).get_data(as_text=True)
        assert "Ancora nessuna misura" in testo
        assert "Nessun errore." in testo

    def test_con_le_misure(self, app, db_session):
        for endpoint in (TUTTE, "main.index"):
            db.session.add(
                TempiDelGiorno(
                    giorno=oggi_in_italia() - timedelta(days=1),
                    endpoint=endpoint,
                    richieste=20,
                    lente=1,
                    mediana=0.25,
                    p95=2.5,
                )
            )
        _errore(1)
        admin = _utente(UserRole.ADMIN)
        testo = self._apri(app, admin).get_data(as_text=True)
        assert "di solito 0,25 secondi" in testo
        assert "1 su 20" in testo
        assert "Errore del server" in testo
        assert "Guasti da guardare" in self._apri(app, admin, "/dashboard").get_data(
            as_text=True
        )


@pytest.mark.parametrize("modello", [TempiDelGiorno, ErroriDelGiorno, MancataConsegna])
def test_la_migration_ha_le_colonne_dei_modelli(tmp_path, modello):
    migration = importlib.import_module("migrations.20270103_salute_del_sito")
    percorso = str(tmp_path / "x.db")
    migration.upgrade_sqlite(percorso)
    migration.upgrade_sqlite(percorso)
    conn = sqlite3.connect(percorso)
    tabella = conn.execute(f"PRAGMA table_info({modello.__tablename__})")
    colonne = {riga[1] for riga in tabella}
    conn.close()
    assert colonne == set(modello.__table__.columns.keys())
