"""Il pool vicino a te: i numeri e i quattro casi della zona (ADR-092).

Coprono `VicinoATeService.vista`: quali sale, giocatori e gare cadono nel
raggio, quale caso delle tavole Home B si disegna, «più lontano», la diretta,
le richieste di gara, la soglia di privacy dei conti e lo schema della mappa.
Le città sono inventate e con id alti; il DB si ricrea a ogni test.
"""

import uuid
from datetime import date, timedelta

import pytest

from models.base import db, utc_now
from models.location.citta import Citta
from models.location.vicino import (
    DISTANZA_PIU_LONTANO_KM,
    CasoZona,
    VicinoATeService,
    punti_della_mappa,
)
from models.location.zona import Zona, ZonaService
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.role_enum import UserRole
from utils.geo import normalizza_nome_citta

# Borgo al centro, Vicino a ~10 km, Lontano a ~60 km, Lontanissimo a ~330 km.
CENTRO = (44.0, 11.0)


def _uid():
    return str(uuid.uuid4())[:8]


def _citta(cid, nome, lat, lng, popolazione=1000):
    c = Citta(
        id=cid,
        nome=nome,
        chiave=normalizza_nome_citta(nome),
        provincia="ZZ",
        regione="Prova",
        latitude=lat,
        longitude=lng,
        popolazione=popolazione,
    )
    db.session.add(c)
    db.session.commit()
    return c


@pytest.fixture
def citta(db_session):
    return {
        "borgo": _citta(990101, "Borgoprova", CENTRO[0], CENTRO[1]),
        "vicino": _citta(990102, "Vicinprova", 44.09, 11.0),
        "lontano": _citta(990103, "Lontanprova", 44.54, 11.0),
        "lontanissimo": _citta(990104, "Remotaprova", 47.0, 11.0),
    }


def _zona(c, raggio=30):
    return Zona.da_citta(c, raggio, da_profilo=False)


def _sala(nome, citta=None, lat=None, lng=None, tavoli=None, attiva=True):
    from models.location.models import BilliardHall

    s = BilliardHall(
        name=nome,
        city=citta,
        latitude=lat,
        longitude=lng,
        number_of_tables=tavoli,
        is_active=attiva,
    )
    db.session.add(s)
    db.session.commit()
    return s


def _utente(citta_id=None, home_city=None, placeholder=False):
    from models import User

    uid = _uid()
    u = User(
        username=f"v_{uid}",
        email=f"v_{uid}@test.com",
        role=UserRole.PLAYER.value,
        home_city=home_city,
        home_city_id=citta_id,
        is_placeholder=placeholder,
    )
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


def _gioca_qui(utente, sala):
    from models.location.models import UserLocationAvailability

    db.session.add(
        UserLocationAvailability(
            user_id=utente.id, billiard_hall_id=sala.id, is_available=True
        )
    )
    db.session.commit()


def _gara(sala=None, status=GaraStatus.INSCRIPTION.value, giorni=7, **campi):
    from models.competition.models import Gara

    g = Gara(
        name=campi.pop("name", f"Gara {_uid()}"),
        number=1,
        date=date.today() + timedelta(days=giorni),
        discipline=Discipline.NINE_BALL.value,
        status=status,
        distance=5,
        is_race_to=True,
        max_participants=campi.pop("max_participants", 8),
        billiard_hall_id=sala.id if sala else None,
        **campi,
    )
    db.session.add(g)
    db.session.commit()
    return g


# ── i quattro casi ───────────────────────────────────────────────────────────


def test_caso_1_zona_senza_niente(citta):
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista is not None
    assert vista.caso is CasoZona.VUOTA and vista.vuota
    assert vista.sale == [] and vista.giocatori == 0 and vista.gare == 0
    assert vista.diretta is None and vista.prossima is None


def test_caso_2_sale_e_giocatori_ma_nessuna_gara(citta):
    _sala("Accademia", lat=44.02, lng=11.01, tavoli=8)
    for _ in range(3):
        _utente(citta_id=citta["vicino"].id)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.caso is CasoZona.SENZA_GARE and vista.senza_gare
    assert len(vista.sale) == 1
    assert vista.giocatori == 3 and vista.giocatori_mostrati == 3


def test_caso_2_bastano_i_giocatori_anche_senza_sale(citta):
    _utente(citta_id=citta["borgo"].id)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.caso is CasoZona.SENZA_GARE
    # Uno solo: c'è, ma il conto non si mostra.
    assert vista.giocatori == 1 and vista.giocatori_mostrati is None


def test_caso_3_gara_in_programma(citta):
    sala = _sala("Accademia", lat=44.02, lng=11.01)
    gara = _gara(sala)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.caso is CasoZona.IN_PROGRAMMA and vista.con_gara_in_programma
    assert vista.prossima.gara.id == gara.id
    assert vista.gare == 1


def test_caso_4_gara_in_corso_vince_sulla_gara_in_programma(citta):
    from models.match.models import Match

    sala = _sala("Accademia", lat=44.02, lng=11.01)
    _gara(sala)
    in_corso = _gara(sala, status=GaraStatus.PLAYING.value, giorni=0, rounds_count=3)
    a, b = _utente(), _utente()
    db.session.add(
        Match(
            gara_id=in_corso.id,
            round_number=1,
            player1_id=a.id,
            player2_id=b.id,
            player1_score=4,
            player2_score=3,
            status=MatchStatus.IN_PROGRESS.value,
        )
    )
    db.session.commit()
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.caso is CasoZona.IN_CORSO and vista.con_gara_in_corso
    assert vista.diretta.vicina.gara.id == in_corso.id
    assert vista.diretta.turni == 3
    assert vista.diretta.partita.punti1 == 4 and vista.diretta.partita.punti2 == 3
    assert vista.diretta.partita.nome1 == a.username
    assert vista.gare == 2
    # Nel caso 4 le gare in programma si elencano tutte.
    assert len(vista.prossime_gare) == 1


def test_gara_in_corso_vecchia_di_giorni_non_e_una_diretta(citta):
    sala = _sala("Accademia", lat=44.02, lng=11.01)
    _gara(sala, status=GaraStatus.PLAYING.value, giorni=-10)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.caso is CasoZona.SENZA_GARE


def test_gara_in_programma_con_data_passata_non_conta(citta):
    sala = _sala("Accademia", lat=44.02, lng=11.01)
    _gara(sala, status=GaraStatus.SETUP.value, giorni=-1)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.in_programma == []


def test_le_prove_e_le_gare_concluse_non_contano(citta):
    sala = _sala("Accademia", lat=44.02, lng=11.01)
    _gara(sala, is_prova=True)
    _gara(sala, status=GaraStatus.COMPLETED.value)
    _gara(sala, status=GaraStatus.CANCELLED.value)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.gare == 0


def test_la_gara_senza_sala_usa_la_sala_del_campionato(citta):
    from models.campionato.models import Campionato

    sala = _sala("Accademia", lat=44.02, lng=11.01)
    camp = Campionato(name=f"C {_uid()}", default_venue_id=sala.id)
    db.session.add(camp)
    db.session.commit()
    gara = _gara(None, campionato_id=camp.id)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert [g.gara.id for g in vista.in_programma] == [gara.id]


# ── il raggio ────────────────────────────────────────────────────────────────


def test_il_raggio_decide_cosa_e_nella_zona(citta):
    _sala("Lontana", lat=44.54, lng=11.0)  # ~60 km
    a30 = VicinoATeService.vista(_zona(citta["borgo"], 30))
    a100 = VicinoATeService.vista(_zona(citta["borgo"], 100))
    assert a30.sale == [] and a30.sala_lontana is not None
    assert round(a30.sala_lontana.distanza_km) == 60
    assert len(a100.sale) == 1 and a100.sala_lontana is None


def test_piu_lontano_ha_un_limite(citta):
    _sala("Remota", lat=47.0, lng=11.0)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.sala_lontana is None
    assert DISTANZA_PIU_LONTANO_KM < 330


def test_la_gara_lontana_e_la_piu_vicina_fuori_dal_raggio(citta):
    lontana = _sala("Lontana", lat=44.54, lng=11.0)
    remota = _sala("Remota", lat=47.0, lng=11.0)
    g = _gara(lontana)
    _gara(remota)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.in_programma == []
    assert vista.gara_lontana.gara.id == g.id


def test_sala_senza_coordinate_usa_il_centro_della_sua_citta(citta):
    _sala("Sala del borgo", citta="Vicinprova")
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert len(vista.sale) == 1
    assert round(vista.sale[0].distanza_km) == 10


def test_sala_spenta_non_conta(citta):
    _sala("Chiusa", lat=44.02, lng=11.01, attiva=False)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.sale == []


def test_zona_senza_centro_non_ha_vista():
    assert VicinoATeService.vista(Zona(nome="Nessunluogo", raggio_km=30)) is None


# ── i giocatori ──────────────────────────────────────────────────────────────


def test_giocatori_per_sala_e_soglia_di_privacy(citta):
    piena = _sala("Piena", lat=44.02, lng=11.01)
    poca = _sala("Poca", lat=44.03, lng=11.02)
    for _ in range(3):
        _gioca_qui(_utente(), piena)
    _gioca_qui(_utente(), poca)
    _gioca_qui(_utente(placeholder=True), poca)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    per_nome = {s.luogo.nome: s for s in vista.sale}
    assert per_nome["Piena"].giocatori_mostrati == 3
    assert per_nome["Poca"].giocatori == 1  # il non registrato non conta
    assert per_nome["Poca"].giocatori_mostrati is None
    assert per_nome["Poca"].si_gioca
    # Prima le sale dove si gioca di più.
    assert vista.sale[0].luogo.nome == "Piena"


def test_giocatori_con_la_citta_scritta_a_mano(citta):
    for _ in range(2):
        _utente(home_city="vicinprova")
    _utente(citta_id=citta["borgo"].id)
    _utente(citta_id=citta["lontano"].id)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.giocatori == 3


# ── richieste di gara ────────────────────────────────────────────────────────


def test_le_richieste_di_gara_si_contano_nel_raggio(citta):
    from models.demand.models import DemandSignal, DemandSignalStatus

    u = _utente()
    for lat in (44.01, 44.02, 44.54):
        db.session.add(
            DemandSignal(
                user_id=u.id,
                latitude=lat,
                longitude=11.0,
                status=DemandSignalStatus.ACTIVE,
                expires_at=utc_now() + timedelta(days=10),
            )
        )
    db.session.commit()
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    assert vista.richieste == 2
    assert vista.soglia_richieste == 6


# ── la mappa ─────────────────────────────────────────────────────────────────


def test_i_segnaposto_non_portano_dati_personali(citta):
    sala = _sala("Accademia", lat=44.02, lng=11.01)
    _gioca_qui(_utente(), sala)
    _gara(sala)
    vista = VicinoATeService.vista(_zona(citta["borgo"]))
    punti = punti_della_mappa(vista)
    assert len(punti) == 1
    p = punti[0]
    assert set(p) == {
        "lat",
        "lng",
        "x",
        "y",
        "nello_schema",
        "nome",
        "si_gioca",
        "giocatori",
        "etichetta",
    }
    assert p["giocatori"] is None  # uno solo: non si mostra
    assert p["etichetta"]  # la data della gara in programma
    assert p["nello_schema"]


def test_le_citta_vive_contano_le_gare_in_programma(citta):
    sala = _sala("Accademia", citta="Borgoprova", lat=44.02, lng=11.01)
    _gara(sala)
    _gara(sala, status=GaraStatus.SETUP.value)
    voci = {v["id"]: v for v in ZonaService.citta_dove_si_gioca(limite=50)}
    assert voci[citta["borgo"].id]["gare"] == 2
    assert voci[citta["borgo"].id]["sale"] == 1
