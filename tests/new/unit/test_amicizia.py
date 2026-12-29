"""Le regole dell'amicizia (ADR-122, SPECIFICHE.md «Amici»)."""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from models.base import db
from models.exceptions import NotFoundError, ValidationError
from models.notification.models import Notification, NotificationType
from models.user.amicizia import Amicizia, StatoAmicizia
from models.user.amicizia_service import AmiciziaService, Rapporto
from models.user.models import User
from models.user.privacy_service import PrivacyService
from models.user.visibilita import Visibilita


def _utente(nome, **campi):
    u = User(username=nome, email=f"{nome}@example.com", role="player", **campi)
    u.set_password("password123")
    db.session.add(u)
    db.session.commit()
    return u


@pytest.fixture
def ada(db_session):
    return _utente("ada")


@pytest.fixture
def bea(db_session):
    return _utente("bea")


def _avvisi(user):
    return [
        n.notification_type for n in Notification.query.filter_by(user_id=user.id).all()
    ]


def _amici(a, b):
    AmiciziaService.chiedi(a.id, b.id)
    AmiciziaService.accetta(b.id, a.id)


def test_si_chiede_si_accetta_e_vale_per_tutti_e_due(ada, bea):
    AmiciziaService.chiedi(ada.id, bea.id)
    assert AmiciziaService.rapporto(ada.id, bea.id) is Rapporto.CHIESTA
    assert AmiciziaService.rapporto(bea.id, ada.id) is Rapporto.DA_RISPONDERE
    assert not AmiciziaService.sono_amici(ada.id, bea.id)

    AmiciziaService.accetta(bea.id, ada.id)
    assert AmiciziaService.sono_amici(ada.id, bea.id)
    assert AmiciziaService.sono_amici(bea.id, ada.id)
    assert _avvisi(bea) == [NotificationType.AMICIZIA_CHIESTA]
    assert _avvisi(ada) == [NotificationType.AMICIZIA_ACCETTATA]


def test_chi_chiede_non_si_accetta_da_solo(ada, bea):
    AmiciziaService.chiedi(ada.id, bea.id)
    with pytest.raises(ValidationError):
        AmiciziaService.accetta(ada.id, bea.id)


def test_il_no_non_si_annuncia_e_non_si_insiste(ada, bea):
    AmiciziaService.chiedi(ada.id, bea.id)
    AmiciziaService.rifiuta(bea.id, ada.id)

    # Chi ha chiesto vede quello che vedeva prima, e riprovare non scrive a
    # nessuno.
    assert AmiciziaService.rapporto(ada.id, bea.id) is Rapporto.CHIESTA
    assert AmiciziaService.chiedi(ada.id, bea.id) is Rapporto.CHIESTA
    assert AmiciziaService.rapporto(bea.id, ada.id) is Rapporto.NESSUNO
    assert _avvisi(ada) == []
    assert _avvisi(bea) == [NotificationType.AMICIZIA_CHIESTA]


def test_dopo_un_no_puo_richiedere_chi_ha_rifiutato(ada, bea):
    AmiciziaService.chiedi(ada.id, bea.id)
    AmiciziaService.rifiuta(bea.id, ada.id)

    assert AmiciziaService.chiedi(bea.id, ada.id) is Rapporto.CHIESTA
    AmiciziaService.accetta(ada.id, bea.id)
    assert AmiciziaService.sono_amici(ada.id, bea.id)
    assert Amicizia.query.count() == 1


def test_chiedersi_a_vicenda_e_accettare(ada, bea):
    AmiciziaService.chiedi(ada.id, bea.id)
    assert AmiciziaService.chiedi(bea.id, ada.id) is Rapporto.AMICI
    assert Amicizia.query.count() == 1


def test_togliere_non_avvisa_e_si_puo_ricominciare(ada, bea):
    _amici(ada, bea)
    prima = _avvisi(bea)
    AmiciziaService.togli(ada.id, bea.id)

    assert not AmiciziaService.sono_amici(ada.id, bea.id)
    assert _avvisi(bea) == prima
    assert AmiciziaService.rapporto(bea.id, ada.id) is Rapporto.NESSUNO


def test_a_chi_non_si_puo_chiedere(ada):
    fittizio = _utente("fittizio", is_fittizio=True)
    non_registrato = _utente("ospite", is_placeholder=True)
    amministratore = _utente("capo")
    amministratore.role = "admin"
    db.session.commit()

    with pytest.raises(ValidationError):
        AmiciziaService.chiedi(ada.id, ada.id)
    for persona in (fittizio, non_registrato, amministratore):
        with pytest.raises(NotFoundError):
            AmiciziaService.chiedi(ada.id, persona.id)
    with pytest.raises(NotFoundError):
        AmiciziaService.chiedi(ada.id, 999_999)


def test_la_coppia_e_unica_anche_per_il_database(ada, bea):
    db.session.add(Amicizia(richiedente_id=ada.id, destinatario_id=bea.id))
    db.session.commit()
    db.session.add(Amicizia(richiedente_id=bea.id, destinatario_id=ada.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_la_ricerca_vuole_due_lettere_e_non_legge_i_jolly(ada, bea):
    assert AmiciziaService.cerca("a") == []
    assert AmiciziaService.cerca("%%") == []
    assert AmiciziaService.cerca("BE") == [bea]
    assert AmiciziaService.cerca("bea", escludi={bea.id}) == []


def test_il_livello_amici_si_apre_solo_agli_amici(ada, bea):
    estraneo = _utente("carlo")
    PrivacyService.aggiorna_livelli(ada.id, {"phone": Visibilita.AMICI})

    AmiciziaService.chiedi(bea.id, ada.id)
    assert not PrivacyService.can_view_field(bea, ada.id, "phone")
    AmiciziaService.accetta(ada.id, bea.id)
    assert PrivacyService.can_view_field(bea, ada.id, "phone")
    assert not PrivacyService.can_view_field(estraneo, ada.id, "phone")
    assert not PrivacyService.can_view_field(None, ada.id, "phone")

    AmiciziaService.togli(ada.id, bea.id)
    assert not PrivacyService.can_view_field(bea, ada.id, "phone")


def test_chi_elimina_l_account_sparisce_dagli_amici(ada, bea):
    _amici(ada, bea)
    ada.anonymize()
    db.session.commit()
    assert Amicizia.query.count() == 0


class TestUnioneDegliAccount:
    def test_i_due_account_erano_amici_fra_loro(self, ada, bea):
        _amici(ada, bea)
        AmiciziaService.fondi(ada.id, bea.id)
        assert Amicizia.query.count() == 0

    @pytest.mark.parametrize("amico_del_vecchio", [True, False])
    def test_resta_l_amicizia_e_non_la_richiesta(self, ada, bea, amico_del_vecchio):
        carlo = _utente("carlo")
        amica, richiedente = (ada, bea) if amico_del_vecchio else (bea, ada)
        _amici(amica, carlo)
        AmiciziaService.chiedi(richiedente.id, carlo.id)

        AmiciziaService.fondi(ada.id, bea.id)
        riga = Amicizia.query.one()
        assert riga.stato == StatoAmicizia.ACCETTATA.value

    def test_l_unione_vera_porta_gli_amici_sul_nuovo_account(self, ada, bea):
        from models.identita.merge_service import UserMergeService

        capo = _utente("capo")
        capo.role = "admin"
        carlo, dora = _utente("carlo"), _utente("dora")
        db.session.commit()
        _amici(ada, bea)
        _amici(ada, carlo)
        _amici(bea, carlo)
        _amici(dora, ada)

        UserMergeService.merge_users(ada.id, bea.id, performed_by_id=capo.id)

        assert AmiciziaService.sono_amici(bea.id, carlo.id)
        assert AmiciziaService.sono_amici(bea.id, dora.id)
        assert Amicizia.query.count() == 2


def test_la_migration_crea_la_stessa_tabella(tmp_path):
    """Colonne e indici come quelli del modello, e si può rilanciare."""
    import importlib.util
    import sqlite3
    from pathlib import Path

    file = Path(__file__).resolve().parents[3] / "migrations/20261230_amicizia.py"
    spec = importlib.util.spec_from_file_location("amicizia_migration", file)
    assert spec and spec.loader
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    path = str(tmp_path / "prova.db")
    migration.upgrade_sqlite(path)
    migration.upgrade_sqlite(path)

    with sqlite3.connect(path) as conn:
        colonne = {r[1] for r in conn.execute("PRAGMA table_info(amicizia)")}
        indici = {r[1] for r in conn.execute("PRAGMA index_list(amicizia)")}
        conn.execute("INSERT INTO amicizia VALUES (1, 1, 2, 'in_attesa', NULL, '', '')")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO amicizia VALUES (2, 2, 1, 'in_attesa', NULL, '', '')"
            )
    tabella = Amicizia.metadata.tables["amicizia"]
    assert colonne == set(tabella.columns.keys())
    assert indici == {i.name for i in tabella.indexes}
