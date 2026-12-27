"""La gara di chi organizza da sé e non è ancora un garante (ADR-093).

Regola decisa dal committente il 2026-12-20 (SPECIFICHE.md, «La gara di chi
non è ancora garante»):

1. chi organizza da sé è garante da 5 giudizi; prima, la sua gara attende la
   garanzia, e lo si fissa all'avvio;
2. le partite di una gara in attesa non muovono l'ELO per 7 giorni dalla
   conclusione, poi diventano definitive da sole — e il ricalcolo da zero dà
   lo stesso ELO del vivo;
3. «non ho giocato» toglie le partite di chi lo dice dal suo profilo e
   dall'ELO, anche dei suoi avversari;
4. quando contesta più della metà degli iscritti registrati, e almeno due, la
   gara è contestata: fuori dall'ELO di tutti e dai
   conti di chi organizza;
5. classifica e podio non si toccano;
6. per i direttori di oggi e per l'amministratore non cambia niente.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest

from models.base import db, utc_now
from models.competition.models import Gara, Inscription
from models.giudizio.models import GiudizioGara
from models.giudizio.service import GiudizioService, voto_di_chi_organizza
from models.match.models import Match
from models.organizzatore import garanzia, prima_gara
from models.organizzatore.garanzia import StatoGaranzia
from models.rating.calculation_service import RatingCalculationService
from models.rating.eligibility import RatingEligibility, RatingExclusion
from models.rating.event_handlers import RatingEventHandlers
from models.rating.models import MatchRatingHistory, PlayerRating, RatingSystem
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole

pytestmark = pytest.mark.integration

PASSWORD = "garanzia123"
POOL = (RatingSystem.ELO, RatingSystem.ELO_GLOBAL, RatingSystem.ELO_ALL)


def _uid() -> str:
    return uuid.uuid4().hex[:8]


def _utente(db_session, role=UserRole.PLAYER.value, **campi) -> User:
    sigla = _uid()
    campi.setdefault("onboarding_completed", True)
    user = User(
        username=f"gar_{sigla}", email=f"gar_{sigla}@test.com", role=role, **campi
    )
    user.set_password(PASSWORD)
    db_session.add(user)
    db_session.commit()
    return user


def _da_se(db_session) -> User:
    """Un direttore che il ruolo l'ha preso da sé (ADR-089)."""
    return _utente(
        db_session,
        role=UserRole.DIRECTOR.value,
        self_promoted_director_at=utc_now() - timedelta(days=60),
    )


def _login(client, user: User) -> None:
    client.post(
        "/auth/login",
        data={"username": user.username, "password": PASSWORD},
        follow_redirects=True,
    )


def _gara(db_session, organizzatore, *, attende=True, conclusa_da=None, **altro):
    """Una gara singola conclusa ``conclusa_da`` fa (None = ancora in corso)."""
    adesso = utc_now()
    concl = adesso - conclusa_da if conclusa_da is not None else None
    gara = Gara(
        number=1,
        name=f"Garanzia {_uid()}",
        date=date.today() - timedelta(days=30),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        rounds_count=2,
        current_round=2,
        matchmaking_strategy="amalfi",
        director_id=organizzatore.id,
        status=(
            GaraStatus.COMPLETED.value
            if concl is not None
            else GaraStatus.PLAYING.value
        ),
        completed_at=concl,
        attende_garanzia=attende,
        **altro,
    )
    db_session.add(gara)
    db_session.commit()
    if attende and concl is not None:
        garanzia.fissa_alla_conclusione(gara)
        db_session.commit()
    return gara


def _iscrivi(db_session, gara, *giocatori):
    for g in giocatori:
        db_session.add(Inscription(gara_id=gara.id, user_id=g.id))
    db_session.commit()


def _partita(db_session, gara, a, b, *, finita, punti=(5, 2), turno=1):
    m = Match(
        gara_id=gara.id,
        round_number=turno,
        player1_id=a.id,
        player2_id=b.id,
        player1_score=punti[0],
        player2_score=punti[1],
        winner_id=a.id if punti[0] > punti[1] else b.id,
        # Chiusa dai due giocatori: non è un tavolino anche senza triangoli.
        status=MatchStatus.CONFIRMED_BY_BOTH.value,
        ended_at=finita,
    )
    db_session.add(m)
    db_session.commit()
    return m


def _vivo(match) -> None:
    """Come la chiusura dal vivo: l'handler dell'evento della partita."""
    from models.events import MatchCompletedEvent

    RatingEventHandlers.handle_match_completed(
        MatchCompletedEvent(
            match_id=match.id,
            player1_id=match.player1_id,
            player1_name="a",
            player2_id=match.player2_id,
            player2_name="b",
        )
    )
    db.session.commit()


def _storia(match) -> int:
    return MatchRatingHistory.query.filter_by(match_id=match.id).count()


def _fotografia(utenti) -> dict:
    ids = [u.id for u in utenti]
    return {
        (r.user_id, r.rating_system): (r.rating_value, r.robustness)
        for r in PlayerRating.query.filter(PlayerRating.user_id.in_(ids)).all()
        if r.rating_system in POOL
    }


def _gare_vere_di(db_session):
    """Un direttore di oggi, con la gara e le partite di sempre."""
    direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
    return direttore


# ── 1. Chi è garante, e quando si decide ────────────────────────────────────


class TestChiEGarante:
    def test_i_direttori_di_oggi_e_l_amministratore_sono_garanti(self, db_session):
        assert garanzia.e_garante(_utente(db_session, role=UserRole.DIRECTOR.value))
        assert garanzia.e_garante(_utente(db_session, role=UserRole.ADMIN.value))

    def test_chi_organizza_da_se_lo_diventa_da_cinque_giudizi(self, db_session):
        org = _da_se(db_session)
        passata = _gara(db_session, org, attende=False, conclusa_da=timedelta(days=20))
        assert not garanzia.e_garante(org)
        for i in range(5):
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
            assert garanzia.e_garante(org) is (i == 4)

    def test_l_avvio_fissa_l_attesa_per_chi_non_e_garante(self, db_session):
        from models.competition.inscription_service import InscriptionService
        from models.competition.round_service import RoundService
        from models.organizzatore.service import crea_gara_singola

        def avvia(user_id):
            gara = crea_gara_singola(
                user_id,
                name=f"Avvio {_uid()}",
                date=date.today() + timedelta(days=3),
                discipline=Discipline.NINE_BALL.value,
                distance=3,
                rounds_count=2,
                min_participants=2,
                max_participants=8,
            )
            InscriptionService.open_inscriptions(
                gara.id, utc_now() - timedelta(hours=1), utc_now() + timedelta(hours=1)
            )
            _iscrivi(db_session, gara, *[_utente(db_session) for _ in range(3)])
            RoundService.start_first_round(gara.id)
            return db_session.get(Gara, gara.id)

        giocatore = _utente(db_session)
        assert avvia(giocatore.id).attende_garanzia is True
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        assert avvia(direttore.id).attende_garanzia is False

    def test_la_scadenza_e_sette_giorni_dopo_la_conclusione_e_non_si_sposta(
        self, db_session
    ):
        org = _da_se(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=1))
        assert gara.garanzia_fino_al == gara.completed_at + timedelta(days=7)
        prima = gara.garanzia_fino_al
        gara.completed_at = utc_now()
        garanzia.fissa_alla_conclusione(gara)
        assert gara.garanzia_fino_al == prima


# ── 2. L'ELO aspetta, poi entra da solo ─────────────────────────────────────


class TestLELOAspetta:
    def test_durante_l_attesa_la_partita_non_muove_l_elo(self, db_session):
        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=2))
        m = _partita(db_session, gara, a, b, finita=utc_now() - timedelta(days=2))
        _vivo(m)
        assert _storia(m) == 0
        assert (
            RatingEligibility.exclusion_reason(m) is RatingExclusion.GARANZIA_IN_ATTESA
        )
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.IN_ATTESA

    def test_a_gara_in_corso_neanche(self, db_session):
        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(db_session, org)  # in corso
        m = _partita(db_session, gara, a, b, finita=utc_now())
        _vivo(m)
        assert _storia(m) == 0

    def test_passati_sette_giorni_entra_da_sola_una_volta(self, db_session):
        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=8))
        m = _partita(db_session, gara, a, b, finita=utc_now() - timedelta(days=8))
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.DEFINITIVA

        assert garanzia.rendi_definitive() == 1
        assert _storia(m) == 2 * len(POOL)
        assert db_session.get(Gara, gara.id).elo_definitivo_at is not None
        # Un secondo processo che arriva dopo non la riprende.
        assert garanzia.rendi_definitive() == 0
        assert _storia(m) == 2 * len(POOL)

    def test_basta_una_richiesta_qualunque(self, client, db_session):
        """Niente scheduled task: la prima pagina aperta dopo la scadenza."""
        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=9))
        m = _partita(db_session, gara, a, b, finita=utc_now() - timedelta(days=9))

        client.get("/")

        assert _storia(m) == 2 * len(POOL)

    def test_il_ricalcolo_da_lo_stesso_elo_del_vivo(self, db_session):
        """L'ELO dipende dall'ordine: la gara in attesa entra alla scadenza,
        sia dal vivo sia in `recalc_elo`, fra le partite giocate prima e dopo."""
        adesso = utc_now()
        org = _da_se(db_session)
        direttore = _gare_vere_di(db_session)
        a, b, c, d = (_utente(db_session) for _ in range(4))

        attesa = _gara(db_session, org, conclusa_da=timedelta(days=10))
        normale = _gara(db_session, direttore, attende=False, conclusa_da=timedelta(0))
        m1 = _partita(
            db_session, attesa, a, b, finita=adesso - timedelta(days=10, hours=2)
        )
        m2 = _partita(
            db_session,
            attesa,
            c,
            a,
            finita=adesso - timedelta(days=10, hours=1),
            punti=(5, 4),
        )
        n1 = _partita(
            db_session, normale, a, d, finita=adesso - timedelta(days=5), punti=(2, 5)
        )
        n2 = _partita(
            db_session, normale, a, c, finita=adesso - timedelta(days=1), punti=(5, 0)
        )

        # Dal vivo: m1 e m2 a gara in corso (fuori), n1 prima della scadenza,
        # la scadenza, poi n2.
        fino_al = attesa.garanzia_fino_al
        attesa.garanzia_fino_al = None
        db_session.commit()
        _vivo(m1)
        _vivo(m2)
        attesa.garanzia_fino_al = fino_al
        db_session.commit()
        _vivo(n1)
        assert garanzia.rendi_definitive() == 1
        _vivo(n2)
        dal_vivo = _fotografia([a, b, c, d])
        assert dal_vivo

        RatingCalculationService.recalculate_all_pools()
        db_session.commit()
        assert _fotografia([a, b, c, d]) == dal_vivo


# ── 3. «Non ho giocato» ─────────────────────────────────────────────────────


class TestNonHoGiocato:
    def _scena(self, db_session, giorni):
        org = _da_se(db_session)
        a, b, c, d = (_utente(db_session) for _ in range(4))
        gara = _gara(db_session, org, conclusa_da=timedelta(days=giorni))
        _iscrivi(db_session, gara, a, b, c, d)
        finita = utc_now() - timedelta(days=giorni, hours=1)
        mab = _partita(db_session, gara, a, b, finita=finita)
        mcd = _partita(db_session, gara, c, d, finita=finita)
        return gara, (a, b, c, d), (mab, mcd)

    def test_entro_l_attesa_le_sue_partite_non_entreranno(self, db_session):
        gara, (a, b, c, d), (mab, mcd) = self._scena(db_session, 2)
        GiudizioService.segnala_non_giocata(gara.id, b.id)

        gara.garanzia_fino_al = utc_now() - timedelta(minutes=1)
        db_session.commit()
        garanzia.rendi_definitive()

        assert _storia(mab) == 0  # né per lui né per il suo avversario
        assert _storia(mcd) == 2 * len(POOL)
        assert RatingEligibility.exclusion_reason(mab) is RatingExclusion.NON_GIOCATA

    def test_dopo_l_attesa_l_elo_si_ricalcola_senza_di_lui(self, db_session):
        gara, (a, b, c, d), (mab, mcd) = self._scena(db_session, 9)
        garanzia.rendi_definitive()
        assert _storia(mab) == 2 * len(POOL)

        GiudizioService.segnala_non_giocata(gara.id, b.id)

        assert _storia(mab) == 0
        assert _storia(mcd) == 2 * len(POOL)
        dopo = _fotografia([a, b, c, d])
        RatingCalculationService.recalculate_all_pools()
        db_session.commit()
        assert _fotografia([a, b, c, d]) == dopo

    def test_sparisce_dal_suo_profilo_e_resta_in_quello_dell_avversario(
        self, db_session
    ):
        from models.certificazione import Vista
        from models.player.history_service import HistoryFilters, PlayerHistoryService

        gara, (a, b, c, d), (mab, mcd) = self._scena(db_session, 9)
        GiudizioService.segnala_non_giocata(gara.id, b.id)

        def partite(user):
            pagina, _ = PlayerHistoryService.get_unified_match_history(
                user.id, HistoryFilters(), per_page=1000, vista=Vista.TUTTE
            )
            return [v.match_id for v in pagina.items]

        assert mab.id not in partite(b)
        assert mab.id in partite(a)

    def test_lo_dice_ogni_iscritto_anche_senza_partite(self, db_session):
        gara, (a, b, c, d), _ = self._scena(db_session, 2)
        solo_iscritto = _utente(db_session)
        _iscrivi(db_session, gara, solo_iscritto)
        estraneo = _utente(db_session)

        assert garanzia.puo_contestare(gara, solo_iscritto)
        assert not garanzia.puo_contestare(gara, estraneo)
        assert not garanzia.puo_contestare(gara, db_session.get(User, gara.director_id))
        GiudizioService.segnala_non_giocata(gara.id, solo_iscritto.id)

    def test_la_pagina_del_giudizio_ha_solo_non_ho_giocato_per_chi_non_ha_giocato(
        self, client, db_session
    ):
        gara, _giocatori, _partite = self._scena(db_session, 2)
        solo_iscritto = _utente(db_session)
        _iscrivi(db_session, gara, solo_iscritto)
        _login(client, solo_iscritto)

        pagina = client.get(f"/player/gara/{gara.id}/giudizio")
        assert pagina.status_code == 200
        testo = pagina.get_data(as_text=True)
        assert "Non ho giocato questa gara" in testo
        assert '<form class="c7-card c7-giudizio__voto"' not in testo

        risposta = client.post(f"/player/gara/{gara.id}/non-giocata")
        assert risposta.status_code == 302
        assert garanzia.ha_contestato(gara, solo_iscritto.id)

    def test_la_pagina_della_gara_porta_a_non_ho_giocato(self, client, db_session):
        gara, _giocatori, _partite = self._scena(db_session, 2)
        solo_iscritto = _utente(db_session)
        _iscrivi(db_session, gara, solo_iscritto)
        _login(client, solo_iscritto)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert f"/player/gara/{gara.id}/giudizio" in pagina

    def test_sulla_gara_di_un_direttore_di_oggi_non_cambia_niente(self, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(
            db_session, direttore, attende=False, conclusa_da=timedelta(days=1)
        )
        _iscrivi(db_session, gara, a, b)
        m = _partita(db_session, gara, a, b, finita=utc_now() - timedelta(days=1))
        _vivo(m)
        assert _storia(m) == 2 * len(POOL)

        GiudizioService.segnala_non_giocata(gara.id, b.id)

        assert _storia(m) == 2 * len(POOL)
        assert not garanzia.puo_contestare(gara, b)
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.GARANTITA


# ── 4. La gara contestata ───────────────────────────────────────────────────


class TestLaGaraContestata:
    def test_piu_della_meta_la_toglie_a_tutti(self, db_session):
        org = _da_se(db_session)
        a, b, c, d = (_utente(db_session) for _ in range(4))
        gara = _gara(db_session, org, conclusa_da=timedelta(days=9))
        _iscrivi(db_session, gara, a, b, c, d)
        finita = utc_now() - timedelta(days=9, hours=1)
        mab = _partita(db_session, gara, a, b, finita=finita)
        mcd = _partita(db_session, gara, c, d, finita=finita)
        garanzia.rendi_definitive()

        GiudizioService.segnala_non_giocata(gara.id, a.id)
        GiudizioService.segnala_non_giocata(gara.id, b.id)
        # Due su quattro sono la metà, non di più: la partita degli altri resta.
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.DEFINITIVA
        assert _storia(mab) == 0 and _storia(mcd) > 0

        GiudizioService.segnala_non_giocata(gara.id, c.id)
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.CONTESTATA
        assert _storia(mab) == 0 and _storia(mcd) == 0
        assert (
            RatingEligibility.exclusion_reason(mcd) is RatingExclusion.GARA_CONTESTATA
        )

    def test_la_meta_si_conta_su_chi_puo_contestare(self, db_session):
        """Fuori dal conto chi organizza e i non registrati: con loro dentro,
        due contestazioni su due che possono farle non basterebbero."""
        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        ospiti = [_utente(db_session, is_placeholder=True) for _ in range(3)]
        gara = _gara(db_session, org, conclusa_da=timedelta(days=2))
        _iscrivi(db_session, gara, org, a, b, *ospiti)

        GiudizioService.segnala_non_giocata(gara.id, a.id)
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.IN_ATTESA
        GiudizioService.segnala_non_giocata(gara.id, b.id)
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.CONTESTATA

    def test_chi_era_in_lista_d_attesa_non_spegne_la_gara(self, db_session):
        org = _da_se(db_session)
        a, b, c, d = (_utente(db_session) for _ in range(4))
        gara = _gara(db_session, org, conclusa_da=timedelta(days=2))
        _iscrivi(db_session, gara, a, b)
        for u in (c, d):
            db_session.add(Inscription(gara_id=gara.id, user_id=u.id, is_waitlist=True))
        db_session.commit()

        GiudizioService.segnala_non_giocata(gara.id, c.id)
        GiudizioService.segnala_non_giocata(gara.id, d.id)

        assert garanzia.stato_della_gara(gara) is StatoGaranzia.IN_ATTESA

    def test_non_conta_fra_le_gare_di_chi_organizza(self, db_session):
        org = _da_se(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=2))
        a, b = _utente(db_session), _utente(db_session)
        _iscrivi(db_session, gara, a, b)
        assert prima_gara.gare_organizzate(org.id) == 1
        assert not prima_gara.e_alla_prima_gara(org)

        GiudizioService.segnala_non_giocata(gara.id, a.id)
        GiudizioService.segnala_non_giocata(gara.id, b.id)

        assert prima_gara.gare_organizzate(org.id) == 0
        assert prima_gara.e_alla_prima_gara(org)

    def test_i_suoi_voti_non_fanno_diventare_garanti(self, db_session):
        org = _da_se(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=2))
        amici = [_utente(db_session) for _ in range(5)]
        for u in amici:
            db_session.add(
                GiudizioGara(
                    gara_id=gara.id,
                    user_id=u.id,
                    voto=5,
                    non_giocata=False,
                    etichette_json="[]",
                )
            )
        db_session.commit()
        assert garanzia.e_garante(org)
        a, b = _utente(db_session), _utente(db_session)
        _iscrivi(db_session, gara, a, b)
        GiudizioService.segnala_non_giocata(gara.id, a.id)
        GiudizioService.segnala_non_giocata(gara.id, b.id)

        assert voto_di_chi_organizza(org.id).giudizi == 0
        assert not garanzia.e_garante(org)

    def test_classifica_e_podio_non_si_toccano(self, db_session):
        from models.classification.models import RoundClassification

        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=2))
        _iscrivi(db_session, gara, a, b)
        _partita(db_session, gara, a, b, finita=utc_now() - timedelta(days=2))
        for pos, u in enumerate((a, b), start=1):
            db_session.add(
                RoundClassification(
                    gara_id=gara.id, round_number=2, user_id=u.id, position=pos
                )
            )
        db_session.commit()
        prima = [
            (r.user_id, r.position)
            for r in RoundClassification.query.filter_by(gara_id=gara.id).all()
        ]

        GiudizioService.segnala_non_giocata(gara.id, a.id)
        GiudizioService.segnala_non_giocata(gara.id, b.id)

        dopo = [
            (r.user_id, r.position)
            for r in RoundClassification.query.filter_by(gara_id=gara.id).all()
        ]
        assert dopo == prima
        assert db_session.get(Gara, gara.id).status == GaraStatus.COMPLETED.value


# ── 5. Cosa si vede ─────────────────────────────────────────────────────────


class TestCosaSiVede:
    def test_la_pagina_della_gara_dice_fino_a_quando(self, client, db_session):
        org = _da_se(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=1))
        _login(client, _utente(db_session))
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert 'data-garanzia="attesa"' in pagina

    def test_la_pagina_della_gara_contestata_lo_dice_a_tutti(self, client, db_session):
        org = _da_se(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=1))
        a, b = _utente(db_session), _utente(db_session)
        _iscrivi(db_session, gara, a, b)
        GiudizioService.segnala_non_giocata(gara.id, a.id)
        GiudizioService.segnala_non_giocata(gara.id, b.id)
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert 'data-garanzia="contestata"' in pagina

    def test_la_gara_di_un_direttore_di_oggi_non_ha_niente(self, client, db_session):
        direttore = _utente(db_session, role=UserRole.DIRECTOR.value)
        gara = _gara(
            db_session, direttore, attende=False, conclusa_da=timedelta(days=1)
        )
        pagina = client.get(f"/admin/gara/{gara.id}").get_data(as_text=True)
        assert "data-garanzia" not in pagina

    def test_lo_storico_segna_la_riga(self, client, db_session):
        org = _da_se(db_session)
        a, b = _utente(db_session), _utente(db_session)
        gara = _gara(db_session, org, conclusa_da=timedelta(days=1))
        _partita(db_session, gara, a, b, finita=utc_now() - timedelta(days=1))
        _login(client, a)
        pagina = client.get("/player/history").get_data(as_text=True)
        assert 'data-garanzia="attesa"' in pagina


# ── 7. Una gara di soli giocatori non registrati ────────────────────────────


class TestSoliNonRegistrati:
    """Il committente, 20/12/2026: «deve essere possibile fare gare anche solo
    con non iscritti». Nessuno di loro può giudicarla né contestarla: la gara
    si conclude, aspetta i 7 giorni e diventa definitiva da sola, e le sue
    partite seguono le regole dei non registrati dell'ADR-085 — ELO vero —
    senza eccezioni nuove."""

    def test_si_avvia_si_conclude_e_diventa_definitiva(self, db_session):
        from models.competition.inscription_service import InscriptionService
        from models.competition.round_service import RoundService
        from models.competition.state_service import StateService
        from models.organizzatore.service import crea_gara_singola
        from models.user.services import UserService

        organizzatore = _utente(db_session)
        gara = crea_gara_singola(
            organizzatore.id,
            name=f"Soli ospiti {_uid()}",
            date=date.today() + timedelta(days=3),
            discipline=Discipline.NINE_BALL.value,
            distance=3,
            rounds_count=1,
            min_participants=2,
            max_participants=8,
        )
        InscriptionService.open_inscriptions(
            gara.id, utc_now() - timedelta(hours=1), utc_now() + timedelta(hours=1)
        )
        direttore = db_session.get(User, organizzatore.id)
        ospiti = [
            UserService.create_placeholder(f"Ospite{_uid()}", "Rossi", direttore)
            for _ in range(4)
        ]
        db_session.commit()
        _iscrivi(db_session, gara, *ospiti)

        RoundService.start_first_round(gara.id)
        gara = db_session.get(Gara, gara.id)
        assert gara.attende_garanzia is True

        # Il direttore chiude le partite del turno.
        partite = Match.query.filter_by(gara_id=gara.id).all()
        giocate = [m for m in partite if m.player1_id and m.player2_id]
        assert giocate
        fine = utc_now()
        for m in giocate:
            m.player1_score, m.player2_score = 3, 1
            m.winner_id = m.player1_id
            m.status = MatchStatus.CONFIRMED_BY_BOTH.value
            m.ended_at = fine
        db_session.commit()
        for m in giocate:
            _vivo(m)
            assert _storia(m) == 0  # l'ELO aspetta

        StateService.complete(gara)
        db_session.commit()
        gara = db_session.get(Gara, gara.id)
        assert gara.garanzia_fino_al == gara.completed_at + timedelta(days=7)

        # Nessun ospite può giudicarla né contestarla.
        for ospite in ospiti:
            assert not garanzia.puo_contestare(gara, ospite)
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.IN_ATTESA

        # Passano otto giorni: si spostano indietro i fatti, non l'orologio,
        # così il ricalcolo qui sotto legge la stessa ora del vivo.
        otto = timedelta(days=8)
        gara.completed_at -= otto
        gara.garanzia_fino_al -= otto
        for m in giocate:
            m.ended_at -= otto
        db_session.commit()
        assert garanzia.stato_della_gara(gara) is StatoGaranzia.DEFINITIVA
        assert garanzia.rendi_definitive() == 1
        for m in giocate:
            assert _storia(m) == 2 * len(POOL)  # ELO vero, come ADR-085
            assert RatingEligibility.exclusion_reason(m) is None

        # Il ricalcolo da zero arriva allo stesso ELO.
        vivo = _fotografia(ospiti)
        RatingCalculationService.recalculate_all_pools()
        db_session.commit()
        assert _fotografia(ospiti) == vivo

        # E conta fra le gare organizzate: esce dalla prima gara.
        assert prima_gara.gare_organizzate(organizzatore.id) == 1
        assert not prima_gara.e_alla_prima_gara(db_session.get(User, organizzatore.id))
