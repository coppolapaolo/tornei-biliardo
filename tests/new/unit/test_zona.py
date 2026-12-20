"""La zona di chi guarda: città più raggio (ADR-088).

Coprono `ZonaService`: ricerca mentre si scrive, città più vicina alla
posizione, la zona dal profilo e dal cookie, il campo città dei moduli e le
città «dove si gioca già». Le città sono inventate e con id alti, per non
scontrarsi con i dati di altri test.
"""

import uuid

import pytest

from models.base import db
from models.location.citta import Citta
from models.location.zona import (
    MINIMO_GIOCATORI_MOSTRATI,
    RAGGIO_INIZIALE_KM,
    Zona,
    ZonaService,
    raggio_valido,
)
from models.user.role_enum import UserRole
from utils.geo import normalizza_nome_citta


def _citta(cid, nome, lat, lng, popolazione=1000, provincia="ZZ", regione="Prova"):
    c = Citta(
        id=cid,
        nome=nome,
        chiave=normalizza_nome_citta(nome),
        provincia=provincia,
        regione=regione,
        latitude=lat,
        longitude=lng,
        popolazione=popolazione,
    )
    db.session.add(c)
    db.session.commit()
    return c


def _user(**campi):
    from models import User

    uid = str(uuid.uuid4())[:8]
    u = User(
        username=f"z_{uid}",
        email=f"z_{uid}@test.com",
        role=UserRole.PLAYER.value,
        **campi,
    )
    u.set_password("pw123456")
    db.session.add(u)
    db.session.commit()
    return u


@pytest.fixture
def citta(db_session):
    return {
        "grande": _citta(
            990001, "Borgoprova", 44.4938, 11.3387, popolazione=390000, provincia="BP"
        ),
        "piccola": _citta(990002, "Borgoprovano", 42.2181, 13.9601, popolazione=227),
        "parola": _citta(
            990003, "San Lazzaro di Borgoprova", 44.4700, 11.4000, popolazione=31000
        ),
        "omonima_a": _citta(990004, "Castroprova", 40.0, 18.4, popolazione=2400),
        "omonima_b": _citta(990005, "Castroprova", 45.8, 10.1, popolazione=500),
        "accento": _citta(990006, "Sant'Agàta Pròva", 41.0, 14.5, popolazione=7000),
    }


# ── la chiave di ricerca ─────────────────────────────────────────────────────


def test_chiave_senza_accenti_apostrofi_e_maiuscole():
    assert normalizza_nome_citta("Sant'Agata de' Goti") == "sant agata de goti"
    assert normalizza_nome_citta("  SANT’AGATA   de GOTI ") == "sant agata de goti"
    assert normalizza_nome_citta("Forlì-Cesena") == "forli cesena"
    assert normalizza_nome_citta(None) == ""


def test_raggio_solo_fra_quelli_ammessi():
    assert raggio_valido(50) == 50
    assert raggio_valido("100") == 100
    assert raggio_valido(30) == 30
    assert raggio_valido(20) == RAGGIO_INIZIALE_KM
    assert raggio_valido("tanto") == RAGGIO_INIZIALE_KM
    assert raggio_valido(None) == 30


# ── ricerca mentre si scrive ─────────────────────────────────────────────────


def test_cerca_prima_chi_comincia_cosi_poi_i_piu_popolosi(citta):
    nomi = [c.nome for c in ZonaService.cerca_citta("borgoprov")]
    # Borgoprova (390k) prima di Borgoprovano (227); poi chi ha la parola
    # dentro il nome.
    assert nomi[:3] == ["Borgoprova", "Borgoprovano", "San Lazzaro di Borgoprova"]


def test_cerca_ignora_accenti_e_apostrofi(citta):
    assert [c.id for c in ZonaService.cerca_citta("sant agata pro")] == [990006]
    assert [c.id for c in ZonaService.cerca_citta("SANT'AGATA")] == [990006]


def test_cerca_meno_di_due_lettere_non_cerca(citta):
    assert ZonaService.cerca_citta("b") == []
    assert ZonaService.cerca_citta("  ") == []


def test_cerca_caratteri_jolly_non_sono_jolly(citta):
    assert ZonaService.cerca_citta("%%") == []
    assert ZonaService.cerca_citta("b_r") == []


# ── posizione → città più vicina ─────────────────────────────────────────────


def test_citta_piu_vicina(citta):
    vicina = ZonaService.citta_piu_vicina(44.49, 11.34)
    assert vicina is not None and vicina.id == 990001


def test_citta_piu_vicina_troppo_lontano_nessuna(citta):
    # In mezzo al Tirreno: nessun comune entro la distanza massima.
    assert ZonaService.citta_piu_vicina(40.0, 11.0) is None


@pytest.mark.parametrize(
    "lat,lng", [(None, None), ("x", "y"), (95, 10), (40, 200), (float("nan"), 1)]
)
def test_citta_piu_vicina_coordinate_non_valide(citta, lat, lng):
    assert ZonaService.citta_piu_vicina(lat, lng) is None


# ── nomi scritti a mano ──────────────────────────────────────────────────────


def test_citta_per_nome_omonimi(citta):
    assert ZonaService.citta_per_nome("castroprova").id == 990004
    assert ZonaService.citta_per_nome("Castroprova", solo_se_unica=True) is None
    assert ZonaService.citta_per_nome("borgoprova", solo_se_unica=True).id == 990001


def test_campo_citta_scelta_dall_elenco(citta):
    assert ZonaService.citta_dal_modulo("qualunque cosa", "990001") == (
        "Borgoprova",
        990001,
    )


def test_campo_citta_scritta_a_mano_resta_com_e(citta):
    # Nome che indica un comune solo: si collega, ma il testo resta quello.
    assert ZonaService.citta_dal_modulo(" borgoprova ", "") == ("borgoprova", 990001)
    # Omonimi: niente collegamento.
    assert ZonaService.citta_dal_modulo("Castroprova", None) == ("Castroprova", None)
    # Fuori elenco: il nome resta, senza id.
    assert ZonaService.citta_dal_modulo("Frazione Ignota", None) == (
        "Frazione Ignota",
        None,
    )


def test_campo_citta_vuoto_toglie(citta):
    assert ZonaService.citta_dal_modulo("", "") == (None, None)
    assert ZonaService.citta_dal_modulo("  ", "non-un-numero") == (None, None)


# ── la zona di chi guarda ────────────────────────────────────────────────────


class _Anonimo:
    is_authenticated = False


def test_zona_dal_profilo_con_citta_dell_elenco(citta):
    u = _user(home_city="Borgoprova", home_city_id=990001, home_radius_km=50)
    zona = ZonaService.zona_di(u, cookie="990002:100")
    assert zona == Zona.da_citta(citta["grande"], 50, da_profilo=True)
    assert zona.centro == (44.4938, 11.3387)


def test_zona_dal_profilo_scritta_a_mano_si_ritrova_per_nome(citta):
    u = _user(home_city="  borgoprova ")
    zona = ZonaService.zona_di(u)
    assert zona.citta_id == 990001
    assert zona.nome == "Borgoprova"
    assert zona.raggio_km == RAGGIO_INIZIALE_KM


def test_zona_dal_profilo_fuori_elenco_tiene_il_nome(citta):
    u = _user(home_city="Frazione Ignota")
    zona = ZonaService.zona_di(u)
    assert zona.nome == "Frazione Ignota"
    assert zona.citta_id is None
    assert zona.centro is None


def test_registrato_senza_citta_usa_il_cookie(citta):
    u = _user()
    zona = ZonaService.zona_di(u, cookie="990001:50")
    assert zona.citta_id == 990001 and zona.da_profilo is False


def test_anonimo_dal_cookie(citta):
    zona = ZonaService.zona_di(_Anonimo(), cookie="990002:100")
    assert zona.citta_id == 990002 and zona.raggio_km == 100


@pytest.mark.parametrize("valore", [None, "", "abc", "999999999:30", ":"])
def test_cookie_illeggibile_nessuna_zona(citta, valore):
    assert ZonaService.zona_di(_Anonimo(), cookie=valore) is None


def test_cookie_con_raggio_sbagliato_prende_quello_di_partenza(citta):
    assert ZonaService.zona_da_cookie("990001:77").raggio_km == RAGGIO_INIZIALE_KM


def test_salva_zona_utente(citta):
    u = _user(home_city="scritta a mano")
    ZonaService.salva_zona_utente(u.id, citta_id=990002, raggio_km=100)
    dopo = db.session.get(type(u), u.id)
    assert (dopo.home_city, dopo.home_city_id, dopo.home_radius_km) == (
        "Borgoprovano",
        990002,
        100,
    )
    ZonaService.salva_zona_utente(u.id, raggio_km=50)
    dopo = db.session.get(type(u), u.id)
    assert (dopo.home_city_id, dopo.home_radius_km) == (990002, 50)


def test_salva_zona_utente_citta_sconosciuta(citta):
    u = _user()
    with pytest.raises(ValueError):
        ZonaService.salva_zona_utente(u.id, citta_id=123456789)


def test_anonimizzare_toglie_la_citta(citta):
    u = _user(home_city="Borgoprova", home_city_id=990001, home_radius_km=50)
    u.anonymize()
    assert (u.home_city, u.home_city_id, u.home_radius_km) == (None, None, None)


# ── dove si gioca già ────────────────────────────────────────────────────────


def test_dove_si_gioca_conta_giocatori_e_sale(citta):
    from models.location.models import BilliardHall

    for _ in range(MINIMO_GIOCATORI_MOSTRATI):
        _user(home_city_id=990001, home_city="Borgoprova")
    _user(home_city="BORGOPROVA")  # scritta a mano, ritrovata per nome
    _user(home_city="Borgoprovano")  # uno solo: non si mostra il conto
    db.session.add(BilliardHall(name="Sala Prova", city="Borgoprovano", is_active=True))
    db.session.add(BilliardHall(name="Sala Spenta", city="Borgoprova", is_active=False))
    db.session.commit()

    voci = {v["id"]: v for v in ZonaService.citta_dove_si_gioca(limite=50)}
    assert voci[990001]["giocatori"] == MINIMO_GIOCATORI_MOSTRATI + 1
    assert voci[990001]["sale"] == 0
    assert voci[990002]["sale"] == 1
    assert voci[990002]["giocatori"] is None
    # Nessun giocatore e nessuna sala: non c'è.
    assert 990003 not in voci


def test_dove_si_gioca_ignora_i_non_registrati(citta):
    for _ in range(MINIMO_GIOCATORI_MOSTRATI):
        _user(home_city="San Lazzaro di Borgoprova", is_placeholder=True)
    voci = {v["id"] for v in ZonaService.citta_dove_si_gioca(limite=50)}
    assert 990003 not in voci


def test_statistiche_solo_le_citta_chieste(citta):
    """La ricerca conta solo le città che restituisce: niente conti per le altre."""
    from models.location.models import BilliardHall

    _user(home_city_id=990001, home_city="Borgoprova")
    _user(home_city="borgoprovano")  # scritta a mano
    _user(home_city="Borgoprovano", is_placeholder=True)  # non registrato: fuori
    db.session.add(BilliardHall(name="Sala Prova", city="Borgoprovano", is_active=True))
    db.session.commit()

    conti = ZonaService.statistiche_citta([citta["piccola"]])
    assert conti == {990002: {"giocatori": 1, "sale": 1, "gare": 0}}


def test_statistiche_solo_il_nome_a_mano_va_al_piu_popoloso_degli_omonimi(citta):
    """Cercando il comune piccolo, un «Castroprova» scritto a mano resta del grande."""
    for _ in range(2):
        _user(home_city="Castroprova")

    assert ZonaService.statistiche_citta([citta["omonima_b"]]) == {}
    assert ZonaService.statistiche_citta([citta["omonima_a"], citta["omonima_b"]]) == {
        990004: {"giocatori": 2, "sale": 0, "gare": 0}
    }
    # Stesso risultato del conto completo, ristretto a quelle città.
    tutte = ZonaService.statistiche_citta()
    assert tutte[990004] == {"giocatori": 2, "sale": 0, "gare": 0}
    assert 990005 not in tutte
