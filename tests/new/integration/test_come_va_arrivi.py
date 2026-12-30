"""«Arrivi»: dal registro del server ai conteggi, alla pagina (ADR-126)."""

from __future__ import annotations

import importlib
import sqlite3
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from models import db
from models.kpi.arrivi import pagina_arrivi
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.periodo import Periodo
from models.user.role_enum import UserRole
from models.visite.models import VisiteDelGiorno
from models.visite.service import VisiteService
from tests.new.integration.test_come_va_persone import _utente

pytestmark = pytest.mark.integration

OGGI = date(2026, 12, 30)


def _riga(quando: datetime, percorso="/", ip="1.1.1.1") -> str:
    return (
        f"{ip} - - [{quando:%d}/Dec/2026:{quando:%H:%M:%S} +0000] "
        f'"GET {percorso} HTTP/1.1" 200 10 "-" "Mozilla/5.0 (iPhone)" "{ip}" '
        "response-time=0.1\n"
    )


@pytest.fixture
def registro(app, tmp_path, monkeypatch):
    percorso = tmp_path / "a.log"
    monkeypatch.setitem(app.config, "ACCESS_LOG", str(percorso))
    return percorso


def _visite(giorno: int, quante: int, **campi) -> None:
    valori = {"provenienza": "diretta", "endpoint": "main.index", **campi}
    db.session.add(
        VisiteDelGiorno(giorno=OGGI - timedelta(days=giorno), visite=quante, **valori)
    )
    db.session.flush()


def _totale() -> int:
    return db.session.scalar(select(func.sum(VisiteDelGiorno.visite))) or 0


def test_si_contano_solo_i_giorni_interi_e_una_volta_sola(registro, db_session):
    registro.write_text(
        _riga(datetime(2026, 12, 27, 11))  # il registro comincia a metà giornata
        + _riga(datetime(2026, 12, 28, 11))
        + _riga(datetime(2026, 12, 29, 11))
        + _riga(datetime(2026, 12, 29, 12), ip="2.2.2.2")
        + _riga(datetime(2026, 12, 30, 11))  # oggi non è finito
    )
    attesi = [date(2026, 12, 28), date(2026, 12, 29)]
    assert VisiteService.aggiorna(al=OGGI) == attesi
    assert _totale() == 3
    assert VisiteService.aggiorna(al=OGGI) == attesi
    assert _totale() == 3


def test_i_giorni_che_il_registro_non_ha_piu_restano(registro, db_session):
    _visite(20, 7)
    registro.write_text(
        _riga(datetime(2026, 12, 28, 11)) + _riga(datetime(2026, 12, 29, 11))
    )
    VisiteService.aggiorna(al=OGGI)
    assert _totale() == 8


def test_senza_registro_il_lavoro_lo_dice(registro, db_session):
    with pytest.raises(FileNotFoundError):
        VisiteService.aggiorna(al=OGGI)


def test_il_periodo_finisce_ieri_e_si_confronta_solo_se_coperto(db_session):
    _visite(0, 100)
    _visite(1, 5)
    _visite(3, 2, provenienza="qr", endpoint="main.gara_invite")
    pagina = pagina_arrivi(Periodo.MESE, OGGI)
    assert (pagina.totale, pagina.prima) == (7, None)
    assert [riga.visite for riga in pagina.pagine] == [5, 2]

    primo_di_prima = Periodo.MESE.primo_giorno_di_prima(OGGI - timedelta(days=1))
    _visite((OGGI - primo_di_prima).days, 4)
    assert pagina_arrivi(Periodo.MESE, OGGI).prima == 4


class TestPagina:
    def _apri(self, app, utente):
        db.session.commit()
        client = app.test_client()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client.get("/admin/kpi/arrivi")

    def test_un_giocatore_non_entra(self, app, db_session):
        assert self._apri(app, _utente()).status_code == 403

    def test_senza_conteggi_lo_dice(self, app, db_session):
        risposta = self._apri(app, _utente(UserRole.ADMIN))
        assert "Ancora nessun conteggio" in risposta.get_data(as_text=True)

    def test_con_le_visite_disegna_i_nastri(self, app, db_session):
        ieri = oggi_in_italia() - timedelta(days=1)
        db.session.add(
            VisiteDelGiorno(
                giorno=ieri, provenienza="qr", endpoint="main.index", visite=3
            )
        )
        testo = self._apri(app, _utente(UserRole.ADMIN)).get_data(as_text=True)
        assert "QR code, Home della zona: 3 visite" in testo


def test_la_migration_ha_le_colonne_del_modello(tmp_path):
    migration = importlib.import_module("migrations.20270101_visite_del_giorno")
    percorso = str(tmp_path / "x.db")
    migration.upgrade_sqlite(percorso)
    migration.upgrade_sqlite(percorso)
    conn = sqlite3.connect(percorso)
    colonne = {r[1] for r in conn.execute("PRAGMA table_info(visite_del_giorno)")}
    conn.close()
    assert colonne == set(VisiteDelGiorno.__table__.columns.keys())
