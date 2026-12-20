"""Il giudizio dopo la gara: chi giudica, che cosa si salva, cosa si calcola.

ADR-091. Le regole numeriche (1–5, cinque giudizi, due segnalazioni, 24 ore)
sono anche in `test_specifiche_conformita.py`, con la citazione: qui ci sono
i casi intorno.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from models.competition.models import Gara, Inscription
from models.exceptions import ConflictError, PermissionDeniedError, ValidationError
from models.giudizio.models import EtichettaGiudizio, GiudizioGara
from models.giudizio.service import (
    GiudizioService,
    avvisa_chi_puo_giudicare,
    chi_puo_giudicare,
    conto_di_chi_organizza,
    da_giudicare,
    gara_non_disputata,
    organizzatori_della_gara,
    puo_giudicare,
    voto_di_chi_organizza,
)
from models.base import utc_now
from models.match.models import Match
from models.notification.models import Notification, NotificationType
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.models import User
from models.user.role_enum import UserRole


def _utente(db_session, ruolo=UserRole.PLAYER, **extra) -> User:
    sigla = uuid.uuid4().hex[:8]
    u = User(
        username=f"g_{sigla}",
        email=f"g_{sigla}@test.local",
        role=ruolo.value,
        **extra,
    )
    u.set_password("prova1234")
    db_session.add(u)
    db_session.flush()
    return u


def _gara(db_session, direttore, *, stato=GaraStatus.COMPLETED, **extra) -> Gara:
    valori = dict(
        name=f"Gara {uuid.uuid4().hex[:6]}",
        number=1,
        date=date(2026, 12, 1),
        discipline=Discipline.NINE_BALL.value,
        distance=5,
        status=stato.value,
        director_id=direttore.id,
        matchmaking_strategy="amalfi",
        # Conclusa adesso, cioè dopo l'arrivo del giudizio (ADR-091).
        completed_at=utc_now() if stato == GaraStatus.COMPLETED else None,
    )
    valori.update(extra)
    g = Gara(**valori)
    db_session.add(g)
    db_session.flush()
    return g


def _partita(db_session, gara, a, b, stato=MatchStatus.CLOSED_UNILATERALLY, **x):
    for u in (a, b):
        if (
            u is not None
            and not Inscription.query.filter_by(gara_id=gara.id, user_id=u.id).first()
        ):
            db_session.add(Inscription(gara_id=gara.id, user_id=u.id))
    m = Match(
        gara_id=gara.id,
        round_number=1,
        player1_id=a.id,
        player2_id=b.id if b is not None else None,
        player1_score=5,
        player2_score=3,
        status=stato.value,
        **x,
    )
    db_session.add(m)
    db_session.flush()
    return m


@pytest.fixture
def scena(db_session):
    """Una gara conclusa di `org`, giocata da tre giocatori."""
    org = _utente(db_session, UserRole.DIRECTOR)
    a, b, c = (_utente(db_session) for _ in range(3))
    gara = _gara(db_session, org)
    _partita(db_session, gara, a, b)
    _partita(db_session, gara, b, c, stato=MatchStatus.CONFIRMED_BY_BOTH)
    db_session.commit()
    return gara, org, (a, b, c)


# ── Chi giudica ──────────────────────────────────────────────────────────────


def test_chi_ha_giocato_una_partita_finita_giudica(scena):
    gara, _org, giocatori = scena
    assert all(puo_giudicare(gara, g) for g in giocatori)
    assert chi_puo_giudicare(gara) == sorted(g.id for g in giocatori)


def test_chi_organizza_non_giudica_la_propria_gara(scena):
    gara, org, _ = scena
    assert not puo_giudicare(gara, org)
    with pytest.raises(PermissionDeniedError):
        GiudizioService.giudica(gara.id, org.id, 5)


def test_il_co_direttore_che_ha_giocato_non_giudica(db_session, scena):
    from models.user.models import DirectorAssignment

    gara, org, (a, _b, _c) = scena
    db_session.add(
        DirectorAssignment(
            user_id=a.id, entity_type="gara", entity_id=gara.id, assigned_by_id=org.id
        )
    )
    db_session.commit()
    assert not puo_giudicare(gara, a)


def test_solo_iscritto_senza_partite_non_giudica(db_session, scena):
    gara, _org, _ = scena
    spettatore = _utente(db_session)
    db_session.add(Inscription(gara_id=gara.id, user_id=spettatore.id))
    db_session.commit()
    assert not puo_giudicare(gara, spettatore)


def test_la_x_non_e_una_partita_giocata(db_session):
    org, solo = _utente(db_session, UserRole.DIRECTOR), _utente(db_session)
    gara = _gara(db_session, org)
    _partita(db_session, gara, solo, None, is_bye=True)
    db_session.commit()
    assert not puo_giudicare(gara, solo)


def test_una_partita_non_finita_non_basta(db_session):
    org, a, b = (_utente(db_session) for _ in range(3))
    gara = _gara(db_session, org)
    _partita(db_session, gara, a, b, stato=MatchStatus.PENDING)
    db_session.commit()
    assert not puo_giudicare(gara, a)


def test_gara_non_conclusa_non_si_giudica(db_session):
    org, a, b = (_utente(db_session) for _ in range(3))
    gara = _gara(db_session, org, stato=GaraStatus.PLAYING)
    _partita(db_session, gara, a, b)
    db_session.commit()
    assert not puo_giudicare(gara, a)


def test_gara_di_prova_non_si_giudica(db_session):
    org, a, b = (_utente(db_session) for _ in range(3))
    gara = _gara(db_session, org, is_prova=True)
    _partita(db_session, gara, a, b)
    db_session.commit()
    assert not puo_giudicare(gara, a)
    assert chi_puo_giudicare(gara) == []


def test_il_giocatore_non_registrato_non_giudica(db_session):
    org, a = _utente(db_session), _utente(db_session)
    ombra = _utente(db_session, is_placeholder=True)
    gara = _gara(db_session, org)
    _partita(db_session, gara, a, ombra)
    db_session.commit()
    assert not puo_giudicare(gara, ombra)
    assert chi_puo_giudicare(gara) == [a.id]


# ── Cosa si salva ────────────────────────────────────────────────────────────


def test_voto_ed_etichette_si_salvano(scena):
    gara, _org, (a, _b, _c) = scena
    g = GiudizioService.giudica(gara.id, a.id, 4, ["bel_clima", "puntuale", "puntuale"])
    assert g.voto == 4 and not g.non_giocata
    # Nell'ordine del vocabolario, senza doppioni.
    assert g.etichette == [EtichettaGiudizio.PUNTUALE, EtichettaGiudizio.BEL_CLIMA]
    assert not da_giudicare(gara, a)


@pytest.mark.parametrize("voto", [0, 6, "x", None, True])
def test_voto_fuori_scala_rifiutato(scena, voto):
    gara, _org, (a, _b, _c) = scena
    with pytest.raises(ValidationError):
        GiudizioService.giudica(gara.id, a.id, voto)


def test_etichetta_fuori_vocabolario_rifiutata(scena):
    gara, _org, (a, _b, _c) = scena
    with pytest.raises(ValidationError):
        GiudizioService.giudica(gara.id, a.id, 3, ["simpatico"])


def test_un_giudizio_per_gara_anche_nel_servizio(scena):
    gara, _org, (a, _b, _c) = scena
    GiudizioService.giudica(gara.id, a.id, 4)
    with pytest.raises(ConflictError):
        GiudizioService.giudica(gara.id, a.id, 2)
    with pytest.raises(ConflictError):
        GiudizioService.segnala_non_giocata(gara.id, a.id)


def test_un_giudizio_per_gara_sta_nello_schema(db_session, scena):
    """L'unicità è un `UniqueConstraint`: `UserMergeService` la vede."""
    gara, _org, (a, _b, _c) = scena
    db_session.add(GiudizioGara(gara_id=gara.id, user_id=a.id, voto=3))
    db_session.flush()
    db_session.add(GiudizioGara(gara_id=gara.id, user_id=a.id, voto=4))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_la_forma_sta_nello_schema(db_session, scena):
    """Una segnalazione con un voto, o un voto fuori scala, li rifiuta il DB."""
    gara, _org, (a, b, _c) = scena
    db_session.add(
        GiudizioGara(gara_id=gara.id, user_id=a.id, voto=4, non_giocata=True)
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
    db_session.add(GiudizioGara(gara_id=gara.id, user_id=b.id, voto=9))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_unicita_dichiarata_nello_schema():
    vincoli = {
        tuple(c.name for c in v.columns)
        for v in GiudizioGara.__table__.constraints
        if v.__class__.__name__ == "UniqueConstraint"
    }
    assert ("gara_id", "user_id") in vincoli


# ── Le contese ───────────────────────────────────────────────────────────────


def _notifiche(tipo, user_id=None):
    q = Notification.query.filter_by(notification_type=tipo)
    if user_id is not None:
        q = q.filter_by(user_id=user_id)
    return q.all()


def test_una_segnalazione_sola_non_disturba_l_amministratore(db_session, scena):
    admin = _utente(db_session, UserRole.ADMIN)
    db_session.commit()
    gara, _org, (a, _b, _c) = scena
    GiudizioService.segnala_non_giocata(gara.id, a.id)
    assert _notifiche(NotificationType.GARA_CONTESTATA, admin.id) == []


def test_alla_seconda_segnalazione_l_amministratore_e_avvisato_una_volta(
    db_session, scena
):
    admin = _utente(db_session, UserRole.ADMIN)
    db_session.commit()
    gara, _org, (a, b, c) = scena
    GiudizioService.segnala_non_giocata(gara.id, a.id)
    GiudizioService.segnala_non_giocata(gara.id, b.id)
    notifiche = _notifiche(NotificationType.GARA_CONTESTATA, admin.id)
    assert len(notifiche) == 1
    assert str(gara.id) in (notifiche[0].action_url or "")
    GiudizioService.segnala_non_giocata(gara.id, c.id)
    assert len(_notifiche(NotificationType.GARA_CONTESTATA, admin.id)) == 1


def test_la_contesa_non_tocca_la_gara(db_session, scena):
    gara, _org, (a, b, _c) = scena
    GiudizioService.segnala_non_giocata(gara.id, a.id)
    GiudizioService.segnala_non_giocata(gara.id, b.id)
    assert db_session.get(Gara, gara.id).status == GaraStatus.COMPLETED.value
    assert all(
        MatchStatus.is_finished(m.status)
        for m in Match.query.filter_by(gara_id=gara.id)
    )


# ── Il voto di chi organizza ─────────────────────────────────────────────────


def _gara_giocata(db_session, org, giocatori):
    gara = _gara(db_session, org)
    for i in range(0, len(giocatori) - 1, 2):
        _partita(db_session, gara, giocatori[i], giocatori[i + 1])
    db_session.commit()
    return gara


def test_il_voto_si_vede_da_cinque_giudizi_sulle_sue_gare(db_session):
    org = _utente(db_session, UserRole.DIRECTOR)
    giocatori = [_utente(db_session) for _ in range(6)]
    prima = _gara_giocata(db_session, org, giocatori[:4])
    seconda = _gara_giocata(db_session, org, giocatori[2:6])

    for g, voto in zip(giocatori[:4], (5, 4, 4, 3)):
        GiudizioService.giudica(prima.id, g.id, voto)
    v = voto_di_chi_organizza(org.id)
    assert (v.giudizi, v.mostrabile, v.mancano) == (4, False, 1)

    GiudizioService.giudica(seconda.id, giocatori[5].id, 2)
    # La segnalazione non è un voto: non entra nella media né nel conto.
    GiudizioService.segnala_non_giocata(seconda.id, giocatori[4].id)
    v = voto_di_chi_organizza(org.id)
    assert v.giudizi == 5 and v.mostrabile and v.mancano == 0
    assert v.media == pytest.approx(18 / 5)


def test_il_voto_e_di_chi_organizza_non_degli_altri(db_session):
    org, altro = _utente(db_session), _utente(db_session)
    a, b = _utente(db_session), _utente(db_session)
    gara = _gara_giocata(db_session, org, [a, b])
    GiudizioService.giudica(gara.id, a.id, 5)
    assert voto_di_chi_organizza(org.id).giudizi == 1
    assert voto_di_chi_organizza(altro.id).giudizi == 0
    assert voto_di_chi_organizza(altro.id).media is None


def test_organizzatore_della_gara_di_campionato_e_il_direttore_del_campionato(
    db_session,
):
    from models.campionato.models import Campionato
    from models.user.models import DirectorAssignment

    org = _utente(db_session, UserRole.DIRECTOR)
    camp = Campionato(name=f"Camp {uuid.uuid4().hex[:6]}")
    db_session.add(camp)
    db_session.flush()
    db_session.add(
        DirectorAssignment(
            user_id=org.id,
            entity_type="campionato",
            entity_id=camp.id,
            assigned_by_id=org.id,
        )
    )
    a, b = _utente(db_session), _utente(db_session)
    gara = _gara(db_session, org, campionato_id=camp.id, director_id=None)
    _partita(db_session, gara, a, b)
    db_session.commit()
    assert organizzatori_della_gara(gara) == [org]
    assert not puo_giudicare(gara, org)
    GiudizioService.giudica(gara.id, a.id, 3)
    assert voto_di_chi_organizza(org.id).giudizi == 1


# ── Le gare non disputate ────────────────────────────────────────────────────


def test_gara_mai_avviata_dopo_ventiquattro_ore_e_non_disputata(db_session):
    org = _utente(db_session, UserRole.DIRECTOR)
    adesso = datetime(2026, 12, 20, 12, 0)
    vecchia = _gara(
        db_session, org, stato=GaraStatus.INSCRIPTION, date=date(2026, 12, 18)
    )
    ieri = _gara(
        db_session,
        org,
        stato=GaraStatus.SETUP,
        date=date(2026, 12, 19),
        time=time(13, 0),
    )
    annullata = _gara(
        db_session, org, stato=GaraStatus.CANCELLED, date=date(2026, 12, 1)
    )
    conclusa = _gara(db_session, org, date=date(2026, 12, 1))
    db_session.commit()
    assert gara_non_disputata(vecchia, adesso)
    assert not gara_non_disputata(ieri, adesso)  # 23 ore fa
    assert gara_non_disputata(ieri, adesso + timedelta(hours=2))
    assert not gara_non_disputata(annullata, adesso)
    assert not gara_non_disputata(conclusa, adesso)

    conto = conto_di_chi_organizza(org.id, adesso)
    assert (conto.gare_dirette, conto.non_disputate) == (1, 1)
    assert conto.ha_organizzato


def test_la_gara_di_prova_non_conta_fra_le_non_disputate(db_session):
    org = _utente(db_session, UserRole.DIRECTOR)
    _gara(db_session, org, stato=GaraStatus.SETUP, date=date(2026, 1, 1), is_prova=True)
    db_session.commit()
    conto = conto_di_chi_organizza(org.id, datetime(2026, 12, 20))
    assert (conto.gare_dirette, conto.non_disputate) == (0, 0)
    assert not conto.ha_organizzato


# ── Il richiamo alla conclusione ─────────────────────────────────────────────


def test_alla_conclusione_l_avviso_va_a_chi_puo_giudicare(db_session, scena):
    gara, org, giocatori = scena
    assert avvisa_chi_puo_giudicare(gara.id) == 3
    destinatari = {n.user_id for n in _notifiche(NotificationType.GARA_DA_GIUDICARE)}
    assert destinatari == {g.id for g in giocatori}
    assert org.id not in destinatari


def test_chi_ha_gia_giudicato_non_riceve_un_secondo_avviso(scena):
    gara, _org, (a, _b, _c) = scena
    GiudizioService.giudica(gara.id, a.id, 5)
    assert avvisa_chi_puo_giudicare(gara.id) == 2


def test_la_conclusione_della_gara_manda_l_avviso(db_session, scena):
    """Il giunto con l'evento: `CompetitionCompletedEvent` → notifica."""
    from models.events.base import EventBus
    from models.events.competition_events import CompetitionCompletedEvent

    import models.events.notification_handlers  # noqa: F401 - registra i gestori

    gara, _org, giocatori = scena
    EventBus.publish(CompetitionCompletedEvent(gara_id=gara.id, name=gara.display_name))
    destinatari = {n.user_id for n in _notifiche(NotificationType.GARA_DA_GIUDICARE)}
    assert destinatari == {g.id for g in giocatori}


def test_niente_xp_per_un_giudizio(db_session, scena):
    from models.gamification.models import XPTransaction

    gara, _org, (a, _b, _c) = scena
    prima = XPTransaction.query.filter_by(user_id=a.id).count()
    GiudizioService.giudica(gara.id, a.id, 5)
    GiudizioService.segnala_non_giocata(gara.id, scena[2][1].id)
    assert XPTransaction.query.filter_by(user_id=a.id).count() == prima
