"""Chiunque organizza una gara singola (ADR-089).

Le regole decise dal committente il 20/12/2026 (`docs/redesign-7c/
accoglienza/README.md`, «Chiunque organizza una gara»):

1. niente approvazione: qualunque giocatore registrato crea una gara singola,
   e ne diventa il direttore;
2. chi non ha ancora portato a termine una gara è *alla prima gara*: la sua
   gara porta l'etichetta «PRIMA GARA», ne ha aperta una sola alla volta, e si
   gioca solo da 3 iscritti in su (era 4 fino al 2026-12-20);
3. le gare di prova non contano in nessuno di questi conti.

Si provano attraverso le route quando la regola è visibile (creare, la
pagina della gara, la dashboard) e attraverso i servizi per l'avvio.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from flask import url_for

from models import Gara, User
from models.base import utc_now
from models.competition.inscription_service import InscriptionService
from models.competition.models import Inscription
from models.competition.round_service import RoundService
from models.organizzatore import prima_gara
from models.organizzatore.service import (
    GiaUnaGaraAperta,
    crea_gara_singola,
)
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import DirectorRequest
from models.user.permissions import PermissionChecker
from models.user.role_enum import UserRole
from utils.feature_flags import ENDPOINT_ROLES

pytestmark = pytest.mark.integration

PASSWORD = "organizza123"


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _utente(db_session, role=UserRole.PLAYER.value, **campi) -> User:
    sigla = _uid()
    campi.setdefault("onboarding_completed", True)
    user = User(
        username=f"org_{sigla}",
        email=f"org_{sigla}@test.com",
        role=role,
        **campi,
    )
    user.set_password(PASSWORD)
    db_session.add(user)
    db_session.commit()
    return user


def _non_registrato(db_session) -> User:
    sigla = _uid()
    user = User(
        username=f"nonreg_{sigla}",
        role=UserRole.PLAYER.value,
        is_placeholder=True,
    )
    user.set_password(PASSWORD)
    db_session.add(user)
    db_session.commit()
    return user


def _login(client, user: User) -> None:
    client.post(
        "/auth/login",
        data={"username": user.username, "password": PASSWORD},
        follow_redirects=True,
    )


def _modulo(**altro) -> dict:
    campi = {
        "name": f"Gara {_uid()}",
        "date": (date.today() + timedelta(days=10)).isoformat(),
        "time": "20:30",
        "discipline": Discipline.NINE_BALL.value,
        "distance": "5",
        "rounds_count": "3",
        "min_participants": "2",
        "max_participants": "8",
        "entry_fee": "0",
        "matchmaking_strategy": "amalfi",
        "odd_number_policy": "bye",
        "withdraw_policy": "forfeit",
        "anti_rematch_enabled": "on",
    }
    campi.update(altro)
    return campi


def _dati_servizio(**altro) -> dict:
    dati = {
        "name": f"Gara {_uid()}",
        "date": date.today() + timedelta(days=7),
        "discipline": Discipline.NINE_BALL.value,
        "distance": 3,
        "rounds_count": 2,
        "min_participants": 2,
        "max_participants": 8,
    }
    dati.update(altro)
    return dati


def _apri_e_iscrivi(db_session, gara: Gara, giocatori) -> None:
    InscriptionService.open_inscriptions(
        gara.id, utc_now() - timedelta(hours=1), utc_now() + timedelta(hours=1)
    )
    for giocatore in giocatori:
        db_session.add(Inscription(gara_id=gara.id, user_id=giocatore.id))
    db_session.commit()


# ── 1. Niente approvazione ──────────────────────────────────────────────────


class TestChiPuoCreare:
    def test_il_giocatore_crea_la_gara_e_ne_diventa_il_direttore(
        self, client, db_session
    ):
        giocatore = _utente(db_session)
        _login(client, giocatore)
        dati = _modulo()

        risposta = client.post(
            "/admin/gara/create_standalone", data=dati, follow_redirects=False
        )

        gara = Gara.query.filter_by(name=dati["name"]).one()
        assert risposta.status_code == 302
        assert f"/admin/gara/{gara.id}" in risposta.headers["Location"]
        assert gara.director_id == giocatore.id
        utente = db_session.get(User, giocatore.id)
        assert utente.role == UserRole.DIRECTOR.value
        assert utente.self_promoted_director_at is not None

    def test_il_giocatore_vede_il_modulo(self, client, db_session):
        giocatore = _utente(db_session)
        _login(client, giocatore)
        assert client.get("/admin/gara/create_standalone").status_code == 200

    def test_il_giocatore_salva_la_scelta_semplice_o_completa(self, client, db_session):
        """Il selettore del modulo (ADR-090) vale anche per chi organizza la
        sua prima gara: la route non chiede più il ruolo di direttore."""
        from utils.feature_flags import ENDPOINT_ROLES

        giocatore = _utente(db_session)
        _login(client, giocatore)
        risposta = client.post("/admin/gara/modulo", json={"modulo": "completa"})
        assert risposta.status_code == 200
        assert db_session.get(User, giocatore.id).modulo_gara == "completa"
        assert "player" in ENDPOINT_ROLES["admin.competition.ricorda_modulo_gara"]

    def test_senza_onboarding_si_passa_prima_dal_profilo(self, client, db_session):
        giocatore = _utente(db_session, onboarding_completed=False)
        assert not PermissionChecker.can_create_standalone_gara(giocatore)

    def test_il_non_registrato_non_organizza(self, db_session):
        assert not PermissionChecker.can_create_standalone_gara(
            _non_registrato(db_session)
        )

    def test_in_produzione_la_route_e_aperta_al_giocatore(self):
        """ADR-028: senza «player» la route sarebbe un 404 in produzione."""
        assert "player" in ENDPOINT_ROLES["admin.competition.create_gara_standalone"]
        # `get_strategy_constraints` resta {"director"}: è `@admin_required` e
        # nessun template la chiama, aprirla al giocatore non serviva a niente.

    def test_l_approvazione_vale_quanto_una_gara_portata_a_termine(self, db_session):
        admin = _utente(db_session, role=UserRole.ADMIN.value)
        giocatore = _utente(db_session)
        crea_gara_singola(giocatore.id, **_dati_servizio())
        richiesta = DirectorRequest(user_id=giocatore.id)
        db_session.add(richiesta)
        db_session.commit()

        richiesta.approve(admin)
        db_session.commit()

        utente = db_session.get(User, giocatore.id)
        assert utente.self_promoted_director_at is None
        assert not prima_gara.e_alla_prima_gara(utente)


# ── 2. La prima gara ────────────────────────────────────────────────────────


class TestUnaGaraAllaVolta:
    def test_la_seconda_gara_aperta_si_ferma(self, client, db_session):
        giocatore = _utente(db_session)
        _login(client, giocatore)
        prima = _modulo()
        client.post("/admin/gara/create_standalone", data=prima)
        aperta = Gara.query.filter_by(name=prima["name"]).one()

        seconda = _modulo()
        risposta = client.post(
            "/admin/gara/create_standalone", data=seconda, follow_redirects=True
        )

        assert Gara.query.filter_by(name=seconda["name"]).count() == 0
        pagina = risposta.get_data(as_text=True)
        assert "Hai già una gara aperta" in pagina
        assert aperta.name in pagina

    def test_il_modulo_lo_dice_prima_di_compilarlo(self, client, db_session):
        giocatore = _utente(db_session)
        crea_gara_singola(giocatore.id, **_dati_servizio())
        _login(client, giocatore)

        pagina = client.get("/admin/gara/create_standalone").get_data(as_text=True)

        assert "data-prima-gara-aperta" in pagina

    def test_la_prova_non_conta_e_non_e_limitata(self, db_session):
        from models.prova.service import ProvaService

        giocatore = _utente(db_session)
        crea_gara_singola(giocatore.id, **_dati_servizio())
        prova = crea_gara_singola(
            giocatore.id,
            e_prova=True,
            **_dati_servizio(**ProvaService.campi_di_creazione()),
        )

        assert prova.is_prova
        assert not prima_gara.e_prima_gara(prova)

    def test_la_richiesta_simultanea_si_ferma_dopo_l_inserimento(
        self, db_session, monkeypatch
    ):
        """Due creazioni nello stesso istante: il primo controllo le lascia
        passare tutte e due, il ricontrollo prima del commit ferma la seconda."""
        from models.organizzatore import service

        giocatore = _utente(db_session)
        crea_gara_singola(giocatore.id, **_dati_servizio())
        # La seconda richiesta ha letto «nessuna gara aperta» prima che la
        # prima salvasse: si simula spegnendo il primo controllo.
        monkeypatch.setattr(service.prima_gara, "gara_che_blocca", lambda user: None)
        seconda = _dati_servizio()

        with pytest.raises(GiaUnaGaraAperta):
            crea_gara_singola(giocatore.id, **seconda)

        db_session.rollback()
        assert Gara.query.filter_by(name=seconda["name"]).count() == 0
        assert len(prima_gara.gare_aperte_di(giocatore.id)) == 1

    def test_la_transazione_comincia_scrivendo_sulla_riga_dell_utente(self, db_session):
        """Su SQLite il lock di scrittura si prende alla prima scrittura: deve
        venire prima di ogni lettura, così la seconda richiesta aspetta."""
        from sqlalchemy import event

        user_id = _utente(db_session).id
        db_session.commit()
        istruzioni: list[str] = []
        motore = db_session.get_bind()

        def registra(conn, cursor, statement, *args):
            parola = statement.strip().split()[0].upper()
            if parola not in ("SAVEPOINT", "BEGIN", "RELEASE"):
                istruzioni.append(parola)

        event.listen(motore, "before_cursor_execute", registra)
        try:
            crea_gara_singola(user_id, **_dati_servizio())
        finally:
            event.remove(motore, "before_cursor_execute", registra)

        assert istruzioni[0] == "UPDATE", istruzioni[:4]

    def test_dopo_una_gara_conclusa_non_c_e_piu_limite(self, db_session):
        giocatore = _utente(db_session)
        gara = crea_gara_singola(giocatore.id, **_dati_servizio())
        gara.status = GaraStatus.COMPLETED.value
        db_session.commit()

        utente = db_session.get(User, giocatore.id)
        assert not prima_gara.e_alla_prima_gara(utente)
        crea_gara_singola(giocatore.id, **_dati_servizio())
        crea_gara_singola(giocatore.id, **_dati_servizio())

    def test_una_gara_annullata_non_e_portata_a_termine(self, db_session):
        giocatore = _utente(db_session)
        gara = crea_gara_singola(giocatore.id, **_dati_servizio())
        gara.status = GaraStatus.CANCELLED.value
        db_session.commit()

        utente = db_session.get(User, giocatore.id)
        assert prima_gara.e_alla_prima_gara(utente)
        # Annullata non è aperta: se ne crea un'altra.
        crea_gara_singola(giocatore.id, **_dati_servizio())
        with pytest.raises(GiaUnaGaraAperta):
            crea_gara_singola(giocatore.id, **_dati_servizio())

    def test_una_prova_conclusa_non_e_portata_a_termine(self, db_session):
        from models.prova.service import ProvaService

        giocatore = _utente(db_session)
        prova = crea_gara_singola(
            giocatore.id,
            e_prova=True,
            **_dati_servizio(**ProvaService.campi_di_creazione()),
        )
        prova.status = GaraStatus.COMPLETED.value
        db_session.commit()

        assert prima_gara.e_alla_prima_gara(db_session.get(User, giocatore.id))

    def test_il_direttore_nominato_dall_admin_e_esente(self, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        crea_gara_singola(direttore.id, **_dati_servizio())
        gara = crea_gara_singola(direttore.id, **_dati_servizio())

        assert not prima_gara.e_alla_prima_gara(direttore)
        assert not prima_gara.e_prima_gara(gara)


# ── 3. Si gioca da 3 iscritti ───────────────────────────────────────────────


class TestAvvioDellaPrimaGara:
    def test_con_due_iscritti_non_parte(self, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(2)])

        requisito = prima_gara.requisito_di_avvio(gara)
        assert (requisito.iscritti, requisito.minimo) == (2, 3)
        assert requisito.bloccato
        with pytest.raises(ValueError, match="almeno 3 iscritti"):
            RoundService.start_first_round(gara.id)
        assert db_session.get(Gara, gara.id).current_round == 0

    def test_con_tre_iscritti_parte(self, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(3)])

        assert not prima_gara.requisito_di_avvio(gara).bloccato
        RoundService.start_first_round(gara.id)
        assert db_session.get(Gara, gara.id).status == GaraStatus.PLAYING.value

    def test_tre_non_registrati_iscritti_dal_direttore_la_fanno_partire(
        self, client, db_session
    ):
        """Il committente, 20/12/2026: «deve essere possibile fare gare anche
        solo con non iscritti». Tre giocatori non registrati, creati e
        iscritti da chi organizza col suo gesto di sempre, bastano."""
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [])
        _login(client, db_session.get(User, organizzatore.id))
        for n in range(3):
            risposta = client.post(
                f"/admin/gara/{gara.id}/admin_inscribe_placeholder",
                data={"first_name": f"Ospite{_uid()}", "last_name": f"N{n}"},
            )
            assert risposta.status_code == 302

        iscritti = Inscription.query.filter_by(gara_id=gara.id).all()
        assert len(iscritti) == 3
        assert all(i.user.is_placeholder for i in iscritti)
        assert not prima_gara.requisito_di_avvio(gara).bloccato
        RoundService.start_first_round(gara.id)
        assert db_session.get(Gara, gara.id).status == GaraStatus.PLAYING.value

    def test_con_due_non_registrati_non_parte(self, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(
            db_session, gara, [_non_registrato(db_session) for _ in range(2)]
        )

        requisito = prima_gara.requisito_di_avvio(gara)
        assert (requisito.iscritti, requisito.minimo) == (2, 3)
        with pytest.raises(ValueError, match="almeno 3 iscritti"):
            RoundService.start_first_round(gara.id)
        assert db_session.get(Gara, gara.id).current_round == 0

    def test_registrati_e_non_registrati_contano_insieme(self, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(
            db_session, gara, [_utente(db_session), _non_registrato(db_session)]
        )
        assert prima_gara.requisito_di_avvio(gara).iscritti == 2
        db_session.add(
            Inscription(gara_id=gara.id, user_id=_non_registrato(db_session).id)
        )
        db_session.commit()
        assert not prima_gara.requisito_di_avvio(gara).bloccato

    def test_il_minimo_della_gara_resta_se_e_piu_alto(self, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio(min_participants=6))
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(5)])

        requisito = prima_gara.requisito_di_avvio(gara)
        assert (requisito.iscritti, requisito.minimo) == (5, 6)

    def test_chi_non_e_alla_prima_gara_parte_col_minimo_della_gara(self, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(3)])

        requisito = prima_gara.requisito_di_avvio(gara)
        assert not requisito.prima_gara
        RoundService.start_first_round(gara.id)
        assert db_session.get(Gara, gara.id).status == GaraStatus.PLAYING.value

    def test_il_comando_del_direttore_lo_racconta(self, db_session):
        from models.dashboard.comandi import comando_per

        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(2)])

        comando = comando_per(db_session.get(Gara, gara.id))
        assert comando is not None
        assert comando.bloccato
        assert (comando.iscritti, comando.minimo) == (2, 3)


# ── Le schermate ────────────────────────────────────────────────────────────


class TestCosaSiVede:
    def test_la_pagina_della_gara_dice_prima_gara_e_il_conto(self, client, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(2)])
        visitatore = _utente(db_session)
        _login(client, visitatore)

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "data-prima-gara-blocco" in pagina
        assert "Con 3 iscritti la gara si gioca" in pagina
        assert "data-gara-organizza" in pagina
        assert "Prima gara" in pagina
        assert organizzatore.username in pagina

    def test_la_gara_di_chi_ha_gia_concluso_non_ha_l_etichetta(
        self, client, db_session
    ):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(3)])

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "data-prima-gara-blocco" not in pagina
        # Senza prima gara la card «Organizza» non ha niente da dire: il nome
        # di chi dirige sta già nella riga «Direzione di gara».
        assert "data-gara-organizza" not in pagina

    def test_la_dashboard_del_giocatore_ha_la_porta(self, client, db_session):
        giocatore = _utente(db_session)
        _login(client, giocatore)

        pagina = client.get(url_for("dashboard.dashboard")).get_data(as_text=True)

        assert "data-organizza-una-gara" in pagina
        assert "Organizza una gara" in pagina

    def test_le_tessere_portano_l_etichetta(self, db_session):
        from models.dashboard.dashboard_service import DashboardService

        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [])
        giocatore = _utente(db_session)

        vm = DashboardService.for_player(giocatore.id)
        tessere = [
            c
            for elenco in (vm.gare.aperte, vm.gare.in_arrivo, vm.gare.mie)
            for c in elenco
            if getattr(c, "gara", None) is not None and c.gara.id == gara.id
        ]
        assert tessere and tessere[0].prima_gara


# ── Difetto trovato provando: «non puoi partecipare» sotto «Iscriviti» ──────


class TestChiPuoIscriversiNonELospite:
    """Il riquadro dei non iscritti diceva «Stai guardando come ospite — non
    puoi partecipare» anche a chi, subito sotto, aveva il pulsante Iscriviti.
    C'era già prima di ADR-089: con il blocco della prima gara si vedeva di più.
    """

    def _gara_aperta(self, db_session) -> Gara:
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [])
        return gara

    def test_al_giocatore_che_puo_iscriversi_non_dice_non_puoi(
        self, client, db_session
    ):
        gara = self._gara_aperta(db_session)
        _login(client, _utente(db_session))

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "non puoi partecipare" not in pagina
        assert "Non sei ancora iscritto" in pagina
        assert "Iscriviti" in pagina

    def test_all_anonimo_dice_di_accedere(self, client, db_session):
        gara = self._gara_aperta(db_session)

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "non puoi partecipare" not in pagina
        assert "accedi per iscriverti" in pagina

    def test_a_iscrizioni_chiuse_resta_ospite(self, client, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "non puoi partecipare" in pagina


# ── Revisione della PR #791 ─────────────────────────────────────────────────


class TestRevisione:
    """I rilievi della revisione: ciascun test nomina il caso che ferma."""

    def test_approvare_la_richiesta_toglie_i_limiti(self, db_session):
        from models.user.permission_service import UserPermissionService

        admin = _utente(db_session, role=UserRole.ADMIN.value)
        giocatore = _utente(db_session)
        richiesta = DirectorRequest(user_id=giocatore.id)
        db_session.add(richiesta)
        db_session.commit()
        crea_gara_singola(giocatore.id, **_dati_servizio())

        UserPermissionService.process_director_request(
            richiesta.id, db_session.get(User, admin.id), approve=True
        )

        utente = db_session.get(User, giocatore.id)
        assert utente.self_promoted_director_at is None
        assert not prima_gara.e_alla_prima_gara(utente)

    def test_la_nomina_diretta_toglie_i_limiti_al_direttore_da_se(self, db_session):
        from models.user.permission_service import UserPermissionService

        admin = _utente(db_session, role=UserRole.ADMIN.value)
        giocatore = _utente(db_session)
        crea_gara_singola(giocatore.id, **_dati_servizio())

        assert UserPermissionService.promote_to_director(giocatore.id, admin.id)

        utente = db_session.get(User, giocatore.id)
        assert utente.role == UserRole.DIRECTOR.value
        assert utente.self_promoted_director_at is None

    def test_la_prima_gara_non_nasce_con_meno_di_tre_posti(self, db_session):
        from models.exceptions import ValidationError

        giocatore = _utente(db_session)
        dati = _dati_servizio(max_participants=2)

        with pytest.raises(ValidationError):
            crea_gara_singola(giocatore.id, **dati)

        db_session.rollback()
        assert Gara.query.filter_by(name=dati["name"]).count() == 0

    def test_con_la_gara_aperta_non_nasce_neanche_la_sala(self, client, db_session):
        from models.location.models import BilliardHall

        giocatore = _utente(db_session)
        crea_gara_singola(giocatore.id, **_dati_servizio())
        _login(client, giocatore)
        sala = f"Sala nuova {_uid()}"

        client.post(
            "/admin/gara/create_standalone",
            data=_modulo(location=sala, available_tables="4"),
            follow_redirects=True,
        )

        assert BilliardHall.query.filter_by(name=sala).count() == 0

    def test_la_gara_annullata_non_mostra_il_conto(self, client, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        gara.status = GaraStatus.CANCELLED.value
        db_session.commit()

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "data-prima-gara-blocco" not in pagina

    def test_il_minimo_della_gara_conta_anche_i_non_registrati(self, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio(min_participants=8))
        veri = [_utente(db_session) for _ in range(2)]
        finti = [_non_registrato(db_session) for _ in range(5)]
        _apri_e_iscrivi(db_session, gara, veri + finti)

        r = prima_gara.requisito_di_avvio(db_session.get(Gara, gara.id))
        assert (r.iscritti, r.minimo, r.del_minimo_della_gara) == (7, 8, True)
        assert r.bloccato

        db_session.add(
            Inscription(gara_id=gara.id, user_id=_non_registrato(db_session).id)
        )
        db_session.commit()
        r = prima_gara.requisito_di_avvio(db_session.get(Gara, gara.id))
        assert (r.iscritti, r.minimo) == (8, 8) and not r.bloccato

    def test_il_co_direttore_nominato_dopo_la_gara_non_ha_esperienza(self, db_session):
        from models.user.models import DirectorAssignment
        from models.status_enum import EntityType

        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())
        # La gara si è giocata dieci giorni fa: la data si sposta a mano, il
        # servizio rifiuta giustamente di crearne una nel passato.
        gara.date = date.today() - timedelta(days=10)
        gara.status = GaraStatus.COMPLETED.value
        nuovo = _utente(db_session)
        crea_gara_singola(nuovo.id, **_dati_servizio())
        db_session.add(
            DirectorAssignment(
                user_id=nuovo.id,
                entity_type=EntityType.GARA.value,
                entity_id=gara.id,
                assigned_by_id=direttore.id,
                assigned_at=utc_now(),
            )
        )
        db_session.commit()

        assert prima_gara.e_alla_prima_gara(db_session.get(User, nuovo.id))

    def test_le_partite_di_chi_organizza_seguono_la_sua_privacy(
        self, client, db_session
    ):
        from models.user.privacy_models import UserPrivacySetting

        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _login(client, _utente(db_session))

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert "partite giocate" not in pagina and "partita giocata" not in pagina

        db_session.add(
            UserPrivacySetting(user_id=organizzatore.id, show_statistics=True)
        )
        db_session.commit()
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert "0 partite giocate" in pagina

    def test_la_vetrina_pubblica_dice_prima_gara(self, client, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [])
        gara = db_session.get(Gara, gara.id)

        pagina = client.get(f"/g/{gara.public_slug_or_token}").get_data(as_text=True)

        assert "data-vetrina-prima-gara" in pagina
        assert "Con 3 iscritti la gara si gioca" in pagina

    def test_l_elenco_carica_gli_organizzatori_in_una_query(self, db_session):
        from sqlalchemy import event

        organizzatori = [_utente(db_session) for _ in range(4)]
        gare = [crea_gara_singola(o.id, **_dati_servizio()) for o in organizzatori]
        db_session.commit()
        ids = [g.id for g in gare]
        db_session.expunge_all()
        gare = [db_session.get(Gara, i) for i in ids]
        select_user: list[str] = []
        motore = db_session.get_bind()

        def registra(conn, cursor, statement, *args):
            testo = statement.lstrip().upper()
            if testo.startswith("SELECT") and 'FROM "USER"' in testo.split("WHERE")[
                0
            ].replace("FROM USER", 'FROM "USER"'):
                select_user.append(statement)

        event.listen(motore, "before_cursor_execute", registra)
        try:
            prime = prima_gara.prime_gare_fra(gare)
        finally:
            event.remove(motore, "before_cursor_execute", registra)

        assert prime == {g.id for g in gare}
        assert len(select_user) == 1


# ── La prova non fa direttori (decisione del 2026-12-20) ────────────────────


@pytest.fixture
def allowlist_vera(monkeypatch):
    """L'allowlist come in produzione: nei test è passante (ADR-028)."""
    import utils.feature_flags as feature_flags

    monkeypatch.setattr(feature_flags, "_is_production", lambda: True)


def _crea_prova(client, giocatore: User) -> int:
    """Crea una prova dal modulo, come la crea il giocatore."""
    from models.prova.visibility import prova_visibili

    nome = f"Prova {_uid()}"
    _login(client, giocatore)
    client.post(
        "/admin/gara/create_standalone",
        data=_modulo(name=nome, is_prova="on"),
        follow_redirects=True,
    )
    with prova_visibili():
        gara = Gara.query.filter_by(name=nome).one()
    assert gara.is_prova and gara.director_id == giocatore.id
    return gara.id


class TestLaProvaNonFaDirettori:
    """Chi crea una prova resta giocatore, e la dirige fino in fondo."""

    def test_creare_una_prova_lascia_giocatore(self, client, db_session):
        giocatore = _utente(db_session)

        _crea_prova(client, giocatore)

        utente = db_session.get(User, giocatore.id)
        assert utente.role == UserRole.PLAYER.value
        assert utente.self_promoted_director_at is None

    def test_la_dirige_fino_in_fondo_con_l_allowlist_vera(
        self, client, db_session, allowlist_vera
    ):
        from models.match.models import Match
        from models.prova.visibility import prova_visibili

        giocatore = _utente(db_session)
        gara_id = _crea_prova(client, giocatore)
        base = f"/admin/gara/{gara_id}"

        assert client.get(base).status_code == 200

        inizio = date.today() - timedelta(days=1)
        fine = date.today() + timedelta(days=3)
        risposta = client.post(
            f"{base}/open_inscriptions",
            data={
                "inscription_start": f"{inizio.isoformat()}T00:00",
                "inscription_end": f"{fine.isoformat()}T23:59",
            },
        )
        assert risposta.status_code == 302
        # I comandi della prova compaiono: `feature_visible` sulla pagina
        # della sua prova gli riconosce il direttore.
        assert "prova/iscrivi/minimo" in client.get(base).get_data(as_text=True)
        assert client.post(f"{base}/prova/iscrivi/minimo").status_code == 302
        # Il modulo chiede 2 iscritti, l'Amalfi ne vuole 3: uno in più.
        assert client.post(f"{base}/prova/iscrivi/uno").status_code == 302
        assert client.post(f"{base}/start_first_round").status_code == 302

        with prova_visibili():
            partita = Match.query.filter_by(gara_id=gara_id).first()
            assert db_session.get(Gara, gara_id).status == GaraStatus.PLAYING.value
        assert partita is not None
        risposta = client.post(
            f"/admin/match/{partita.id}/set_result",
            data={"player1_score": "3", "player2_score": "1"},
        )
        assert risposta.status_code in (200, 302)
        with prova_visibili():
            assert MatchStatus.is_finished(db_session.get(Match, partita.id).status)

        assert client.post(f"{base}/prova/elimina").status_code == 302
        with prova_visibili():
            assert db_session.get(Gara, gara_id) is None
        assert db_session.get(User, giocatore.id).role == UserRole.PLAYER.value

    def test_un_altro_giocatore_non_ci_arriva(self, client, db_session, allowlist_vera):
        gara_id = _crea_prova(client, _utente(db_session))
        altro = client.application.test_client()
        _login(altro, _utente(db_session))

        assert altro.post(f"/admin/gara/{gara_id}/start_first_round").status_code == 404
        assert altro.post(f"/admin/gara/{gara_id}/prova/elimina").status_code == 404

    def test_la_sua_prova_non_gli_apre_le_gare_degli_altri(
        self, client, db_session, allowlist_vera
    ):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        altra = crea_gara_singola(direttore.id, **_dati_servizio())
        giocatore = _utente(db_session)
        _crea_prova(client, giocatore)

        risposta = client.post(f"/admin/gara/{altra.id}/start_first_round")

        assert risposta.status_code == 404

    def test_poi_una_gara_vera_lo_fa_direttore(self, client, db_session):
        giocatore = _utente(db_session)
        _crea_prova(client, giocatore)

        client.post(
            "/admin/gara/create_standalone", data=_modulo(), follow_redirects=True
        )

        utente = db_session.get(User, giocatore.id)
        assert utente.role == UserRole.DIRECTOR.value
        assert utente.self_promoted_director_at is not None


# ── La card «Organizza» solo quando ha da dire ──────────────────────────────


class TestLaCardOrganizzaSoloAllaPrimaGara:
    """Sulle gare dei direttori di oggi la pagina resta quella di prima."""

    def test_la_gara_di_un_direttore_esperto_non_ha_la_card(self, client, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())
        _apri_e_iscrivi(db_session, gara, [_utente(db_session) for _ in range(3)])
        RoundService.start_first_round(gara.id)
        _login(client, _utente(db_session))

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert "data-gara-organizza" not in pagina
        assert "data-prima-gara-blocco" not in pagina
        # La colonna delle informazioni resta `d-lg-block`, come su main.
        assert "d-none d-lg-block c7-stack" in pagina

    def test_la_gara_di_chi_e_alla_prima_ha_la_card(self, client, db_session):
        organizzatore = _utente(db_session)
        gara = crea_gara_singola(organizzatore.id, **_dati_servizio())
        _login(client, _utente(db_session))

        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)

        assert pagina.count("data-gara-organizza") == 2  # telefono e computer
        assert "d-none d-lg-flex c7-stack" in pagina

    def test_col_voto_visibile_la_card_compare_e_lo_scrive(self, client, db_session):
        """La seconda condizione (ADR-091): chi organizza ha un voto visibile,
        cioè da cinque giudizi. Con quattro la pagina resta quella di prima."""
        from models.giudizio.models import GiudizioGara

        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        passata = _gara_conclusa(db_session, direttore.id)
        gara = crea_gara_singola(direttore.id, **_dati_servizio())
        _login(client, _utente(db_session))

        def giudica(quanti):
            for _ in range(quanti):
                db_session.add(
                    GiudizioGara(
                        gara_id=passata.id,
                        user_id=_utente(db_session).id,
                        voto=4,
                        non_giocata=False,
                        etichette_json="[]",
                    )
                )
            db_session.commit()

        giudica(4)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert "data-gara-organizza" not in pagina

        giudica(1)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert pagina.count("data-gara-organizza") == 2
        assert pagina.count("data-voto-organizzatore") == 2
        assert "4,0" in pagina
        assert "Prima gara" not in pagina.split("data-gara-organizza", 1)[1][:600]


# ── Il campionato dopo tre gare, lato server ────────────────────────────────

_ROUTE_DEL_CAMPIONATO = [
    ("get", "/admin/campionato/wizard"),
    ("post", "/admin/campionato/wizard/step2"),
    ("post", "/admin/campionato/wizard/create"),
    ("post", "/admin/campionato/create"),
]


def _direttore_da_se(db_session) -> User:
    """Un giocatore che il ruolo l'ha preso creando la sua prima gara."""
    giocatore = _utente(db_session)
    crea_gara_singola(giocatore.id, **_dati_servizio())
    utente = db_session.get(User, giocatore.id)
    assert utente.role == UserRole.DIRECTOR.value
    assert utente.self_promoted_director_at is not None
    return utente


def _gara_conclusa(db_session, director_id: int, **altro) -> Gara:
    gara = Gara(
        number=1,
        name=f"Gara {_uid()}",
        date=date.today() - timedelta(days=30),
        discipline=Discipline.NINE_BALL.value,
        distance=3,
        director_id=director_id,
        status=GaraStatus.COMPLETED.value,
        **altro,
    )
    db_session.add(gara)
    db_session.commit()
    return gara


class TestIlCampionatoDopoTreGare:
    @pytest.mark.parametrize("metodo,url", _ROUTE_DEL_CAMPIONATO)
    def test_il_direttore_da_se_senza_gare_e_rifiutato(
        self, client, db_session, metodo, url
    ):
        from models.campionato.models import Campionato

        _login(client, _direttore_da_se(db_session))
        nome = f"Campionato {_uid()}"

        risposta = getattr(client, metodo)(url, data={"name": nome})

        assert risposta.status_code == 302
        assert risposta.headers["Location"].endswith("/dashboard")
        assert Campionato.query.filter_by(name=nome).count() == 0

    def test_il_direttore_di_oggi_entra_come_prima(self, client, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        _login(client, direttore)

        assert client.get("/admin/campionato/wizard").status_code == 200
        assert prima_gara.puo_creare_un_campionato(direttore)

    def test_dopo_tre_gare_organizzate_entra(self, client, db_session):
        direttore = _direttore_da_se(db_session)
        for _ in range(2):
            _gara_conclusa(db_session, direttore.id)
        assert prima_gara.gare_organizzate(direttore.id) == 3
        _login(client, direttore)

        assert client.get("/admin/campionato/wizard").status_code == 200

    def test_il_pulsante_segue_il_server(self, db_session):
        from models.dashboard.item_builders import caps_for

        assert not caps_for(_direttore_da_se(db_session)).can_create_campionato
        assert caps_for(
            _utente(db_session, role=UserRole.DIRECTOR.value)
        ).can_create_campionato


class TestLaGaraAnnullataNonConta:
    """Una gara annullata o cancellata non è «organizzata» né «portata a
    termine»: né per uscire dalla prima gara né per la soglia del campionato."""

    def test_annullata_cancellata_e_prova_non_sono_gare_organizzate(self, db_session):
        direttore = _direttore_da_se(db_session)  # una gara vera, aperta
        annullata = _gara_conclusa(db_session, direttore.id)
        annullata.status = GaraStatus.CANCELLED.value
        cancellata = _gara_conclusa(db_session, direttore.id)
        cancellata.soft_delete()
        _gara_conclusa(db_session, direttore.id, is_prova=True)
        db_session.commit()

        assert prima_gara.gare_organizzate(direttore.id) == 1
        assert not prima_gara.puo_creare_un_campionato(
            db_session.get(User, direttore.id)
        )

    def test_annullata_o_cancellata_non_fa_uscire_dalla_prima_gara(self, db_session):
        giocatore = _utente(db_session)
        annullata = _gara_conclusa(db_session, giocatore.id)
        annullata.status = GaraStatus.CANCELLED.value
        cancellata = _gara_conclusa(db_session, giocatore.id)
        cancellata.soft_delete()
        db_session.commit()

        assert prima_gara.e_alla_prima_gara(db_session.get(User, giocatore.id))

    def test_la_metrica_della_regola_usa_lo_stesso_conto(self, db_session):
        from models.kpi.user_metrics import UserMetricService

        direttore = _direttore_da_se(db_session)
        annullata = _gara_conclusa(db_session, direttore.id)
        annullata.status = GaraStatus.CANCELLED.value
        db_session.commit()

        assert UserMetricService.get_metric(direttore.id, "tournaments_organized") == 1
