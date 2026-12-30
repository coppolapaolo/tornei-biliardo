"""«Persone» e la storia di ognuna, dai fatti alla pagina (ADR-125)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta

import pytest

from models import db
from models.challenge.models import Challenge, ChallengeAttempt
from models.kpi.attivita import Funzione
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.persona import storia_di
from models.kpi.persone import Segmento, leggi_persone, pagina_persone, segmento_di
from models.user.models import User
from models.user.role_enum import UserRole
from models.user.session_models import UserSession

pytestmark = pytest.mark.integration

OGGI = date(2026, 12, 2)


def _salva(riga):
    db.session.add(riga)
    db.session.flush()
    return riga


def _giorni_fa(n: int, oggi=OGGI) -> datetime:
    return datetime.combine(oggi - timedelta(days=n), time(12))


def _utente(ruolo=UserRole.PLAYER, iscritto=200, **campi) -> User:
    sigla = uuid.uuid4().hex[:8]
    valori = {"is_verified": True, "created_at": _giorni_fa(iscritto), **campi}
    user = User(
        username=f"p{sigla}",
        email=f"{sigla}@test.com",
        role=ruolo.value,
        onboarding_completed=True,
        **valori,
    )
    user.set_password("pw123456")
    return _salva(user)


def _prova(user, *giorni_fa, oggi=OGGI, **campi) -> None:
    esercizio = _salva(Challenge(description="x", image_path="/x.png"))
    for n in giorni_fa:
        _salva(
            ChallengeAttempt(
                user_id=user.id,
                challenge_id=esercizio.id,
                attempted_at=_giorni_fa(n, oggi),
                **campi,
            )
        )


@pytest.mark.parametrize(
    "iscritto,ultimo,segmento",
    [
        (30, None, Segmento.NUOVI),
        (30, 0, Segmento.NUOVI),
        (31, None, Segmento.MAI_PARTITI),
        (31, 14, Segmento.ATTIVI),
        (90, 15, Segmento.SI_ALLONTANANO),
        (90, 45, Segmento.SI_ALLONTANANO),
        (90, 46, Segmento.PERSI),
    ],
)
def test_i_confini_dei_segmenti(iscritto, ultimo, segmento):
    fatto = None if ultimo is None else OGGI - timedelta(days=ultimo)
    assert segmento_di(OGGI - timedelta(days=iscritto), fatto, OGGI) is segmento


class TestPersone:
    def test_l_imbuto_conta_solo_chi_ha_fatto_tutti_i_passi(self, db_session):
        _prova(_utente(), 40, 3)
        _prova(_utente(), 40, 41)
        _prova(_utente(), 3)
        # Attivo, ma senza conferma dell'email: esce al secondo passo.
        _prova(_utente(is_verified=False), 40, 3)
        _utente()
        pagina = pagina_persone(Segmento.ATTIVI, OGGI)
        assert pagina.imbuto.quanti == [5, 4, 3, 2, 1]

    def test_ognuno_sta_in_un_segmento_e_ha_un_punto(self, db_session):
        fermo, mai = _utente(), _utente()
        _prova(fermo, 20)
        _utente(iscritto=2)
        _utente(is_placeholder=True)
        pagina = pagina_persone(Segmento.SI_ALLONTANANO, OGGI)
        assert sum(pagina.quante.values()) == len(pagina.cielo.punti) == 3
        assert [r.user for r in pagina.righe] == [fermo]
        [riga] = pagina_persone(Segmento.MAI_PARTITI, OGGI).righe
        assert riga.user == mai

    def test_chi_entra_senza_fare_niente_si_vede(self, db_session):
        a = _utente()
        _salva(
            UserSession(
                user_id=a.id, started_at=_giorni_fa(5), last_seen_at=_giorni_fa(5)
            )
        )
        [persona] = leggi_persone(OGGI)
        assert persona.segmento is Segmento.MAI_PARTITI
        assert persona.ultimo_accesso == OGGI - timedelta(days=5)

    def test_su_un_database_vuoto(self, db_session):
        pagina = pagina_persone(Segmento.NUOVI, OGGI)
        assert (pagina.righe, pagina.imbuto.quanti) == ([], [0] * 5)


class TestStoria:
    def test_una_fila_per_funzione_usata_nell_anno(self, db_session):
        a, altro = _utente(iscritto=600), _utente()
        _prova(a, 1, 2, 500)
        _prova(altro, 1)
        storia = storia_di(a.id, OGGI)
        assert storia is not None
        assert (storia.giorni, storia.segmento) == (3, Segmento.ATTIVI)
        assert [f.cosa for f in storia.anno.file] == [Funzione.ALLENAMENTO]
        assert len(storia.ultime) == 2

    def test_chi_non_conta_non_ha_storia(self, db_session):
        assert storia_di(_utente(UserRole.ADMIN).id) is None
        assert storia_di(_utente(is_placeholder=True).id) is None


class TestPagine:
    def _apri(self, app, ruolo, indirizzo):
        utente = _utente(ruolo)
        db.session.commit()
        client = app.test_client()
        client.post(
            "/auth/login", data={"username": utente.username, "password": "pw123456"}
        )
        return client.get(indirizzo)

    @pytest.mark.parametrize("segmento", [*(s.value for s in Segmento), "boh"])
    def test_ogni_segmento_si_apre(self, app, db_session, segmento):
        a = _utente()
        testo = self._apri(
            app, UserRole.ADMIN, f"/admin/kpi/persone?segmento={segmento}"
        ).get_data(as_text=True)
        # Nel cielo ci sono tutti, qualunque sia l'elenco.
        assert a.username in testo

    def test_solo_l_amministratore(self, app, db_session):
        for ruolo in (UserRole.PLAYER, UserRole.DIRECTOR):
            assert self._apri(app, ruolo, "/admin/kpi/persone").status_code != 200

    def test_la_scheda_dice_che_cosa_fa_ma_non_quanto_ha_fatto(self, app, db_session):
        a = _utente()
        _prova(a, 1, oggi=oggi_in_italia(), score=8731)
        testo = self._apri(app, UserRole.ADMIN, f"/admin/user/{a.id}").get_data(
            as_text=True
        )
        assert "Allenamento con gli esercizi" in testo
        assert "8731" not in testo

    def test_la_scheda_di_un_non_registrato_si_apre(self, app, db_session):
        ospite = _utente(is_placeholder=True)
        risposta = self._apri(app, UserRole.ADMIN, f"/admin/user/{ospite.id}")
        assert risposta.status_code == 200
