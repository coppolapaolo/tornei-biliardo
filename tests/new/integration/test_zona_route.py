"""Le route della zona (ADR-088), per chi è registrato e per chi non lo è.

* la ricerca e la città più vicina rispondono JSON anche all'anonimo;
* la posizione non finisce da nessuna parte: si risponde con una città;
* la scelta della zona va nel cookie per l'anonimo, nel profilo per chi è
  registrato;
* il campo città di onboarding e profilo manda nome e id, e un nome scritto a
  mano prima resta com'era.
"""

import uuid

import pytest

from models import db, User
from models.location.citta import Citta
from models.location.zona import NOME_COOKIE
from models.user.role_enum import UserRole
from utils.feature_flags import ENDPOINT_ROLES
from utils.geo import normalizza_nome_citta
from utils.onboarding import needs_onboarding_redirect


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    with app.app_context():
        yield


@pytest.fixture
def citta():
    righe = [
        (980001, "Borgoprova", "BP", 44.4938, 11.3387, 390000),
        (980002, "Borgoprovano", "AQ", 42.2181, 13.9601, 227),
    ]
    for cid, nome, prov, lat, lng, pop in righe:
        db.session.add(
            Citta(
                id=cid,
                nome=nome,
                chiave=normalizza_nome_citta(nome),
                provincia=prov,
                regione="Prova",
                latitude=lat,
                longitude=lng,
                popolazione=pop,
            )
        )
    db.session.commit()


def _user(**campi):
    uid = str(uuid.uuid4())[:8]
    user = User(
        username=f"zr_{uid}",
        email=f"zr_{uid}@test.com",
        role=UserRole.PLAYER.value,
        **{"onboarding_completed": True, **campi},
    )
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    return user


def _login(client, user):
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True


@pytest.mark.integration
class TestVisibilita:
    def test_le_route_sono_aperte_anche_all_anonimo(self):
        for endpoint in ("zona.cerca_citta", "zona.citta_vicina", "zona.scegli_zona"):
            assert "anonimo" in ENDPOINT_ROLES[endpoint]

    def test_l_onboarding_non_blocca_la_ricerca(self):
        class Nuovo:
            is_authenticated = True
            is_admin = False
            onboarding_completed = False

        assert not needs_onboarding_redirect(Nuovo(), "zona.cerca_citta")
        assert not needs_onboarding_redirect(Nuovo(), "zona.citta_vicina")


@pytest.mark.integration
class TestRicerca:
    def test_cerca_mentre_si_scrive(self, app, citta):
        risposta = app.test_client().get("/zona/citta?q=bolo")
        assert risposta.status_code == 200
        assert risposta.get_json() == {"citta": []}

        dati = app.test_client().get("/zona/citta?q=Borgop").get_json()["citta"]
        assert [c["nome"] for c in dati] == ["Borgoprova", "Borgoprovano"]
        assert dati[0]["provincia"] == "BP"

    def test_vicina(self, app, citta):
        client = app.test_client()
        risposta = client.post("/zona/vicina", json={"lat": 44.49, "lng": 11.34})
        assert risposta.status_code == 200
        assert risposta.get_json()["citta"]["id"] == 980001
        # Non ha scritto niente: nessun cookie della zona.
        assert client.get_cookie(NOME_COOKIE) is None

    def test_vicina_lontano_o_senza_coordinate(self, app, citta):
        client = app.test_client()
        assert client.post("/zona/vicina", json={"lat": 0, "lng": 0}).status_code == 404
        assert client.post("/zona/vicina", json={}).status_code == 404

    def test_vicina_non_si_chiede_in_get(self, app, citta):
        """In GET le coordinate finirebbero nell'access log."""
        assert app.test_client().get("/zona/vicina?lat=44&lng=11").status_code == 405


@pytest.mark.integration
class TestSceltaAnonimo:
    def test_la_zona_va_nel_cookie(self, app, citta):
        client = app.test_client()
        risposta = client.post("/zona", json={"citta_id": 980001})
        assert risposta.status_code == 200
        assert risposta.get_json()["zona"]["nome"] == "Borgoprova"
        cookie = client.get_cookie(NOME_COOKIE)
        assert cookie is not None and cookie.value == "980001:30"

        # Solo il raggio: la città resta.
        client.post("/zona", json={"raggio": 100})
        assert client.get_cookie(NOME_COOKIE).value == "980001:100"

    def test_solo_raggio_senza_zona_rifiutato(self, app, citta):
        risposta = app.test_client().post("/zona", json={"raggio": 50})
        assert risposta.status_code == 400

    def test_citta_sconosciuta_rifiutata(self, app, citta):
        client = app.test_client()
        assert client.post("/zona", json={"citta_id": 1}).status_code == 400
        assert client.post("/zona", json={"citta_id": "x"}).status_code == 400
        assert client.get_cookie(NOME_COOKIE) is None

    def test_da_modulo_torna_a_next_interno(self, app, citta):
        client = app.test_client()
        risposta = client.post(
            "/zona", data={"citta_id": "980002", "next": "https://altrove.example"}
        )
        assert risposta.status_code == 302
        assert risposta.headers["Location"] == "/"
        risposta = client.post("/zona", data={"raggio": "50", "next": "/gare"})
        assert risposta.headers["Location"] == "/gare"
        assert client.get_cookie(NOME_COOKIE).value == "980002:50"


@pytest.mark.integration
class TestSceltaRegistrato:
    def test_la_zona_va_nel_profilo(self, app, citta):
        user = _user(home_city="scritta a mano")
        client = app.test_client()
        _login(client, user)

        risposta = client.post("/zona", json={"citta_id": 980002, "raggio": 50})
        assert risposta.status_code == 200
        assert risposta.get_json()["zona"] == {
            "nome": "Borgoprovano",
            "citta_id": 980002,
            "provincia": "AQ",
            "regione": "Prova",
            "raggio_km": 50,
        }
        dopo = db.session.get(User, user.id)
        assert (dopo.home_city, dopo.home_city_id, dopo.home_radius_km) == (
            "Borgoprovano",
            980002,
            50,
        )
        assert client.get_cookie(NOME_COOKIE) is None

    def test_solo_raggio_porta_nel_profilo_la_citta_del_cookie(self, app, citta):
        """Registrato senza città, zona scelta prima nel cookie: cambiare il
        raggio non deve lasciare il profilo con un raggio e nessuna città."""
        user = _user()
        client = app.test_client()
        client.set_cookie(NOME_COOKIE, "980001:30")
        _login(client, user)

        risposta = client.post("/zona", json={"raggio": 50})
        assert risposta.status_code == 200
        zona = risposta.get_json()["zona"]
        assert (zona["citta_id"], zona["raggio_km"]) == (980001, 50)
        dopo = db.session.get(User, user.id)
        assert (dopo.home_city, dopo.home_city_id, dopo.home_radius_km) == (
            "Borgoprova",
            980001,
            50,
        )


@pytest.mark.integration
class TestCampoCitta:
    def test_onboarding_propone_la_zona_scelta_prima(self, app, citta):
        user = _user(onboarding_completed=False)
        client = app.test_client()
        client.set_cookie(NOME_COOKIE, "980001:30")
        _login(client, user)
        corpo = client.get("/onboarding").get_data(as_text=True)
        assert 'name="home_city" value="Borgoprova"' in corpo
        assert 'name="home_city_id" value="980001"' in corpo
        assert 'id="doveGiochi"' in corpo
        assert "js/dove_giochi.js" in corpo

    def test_onboarding_salva_la_citta_dell_elenco(self, app, citta):
        user = _user(onboarding_completed=False)
        client = app.test_client()
        _login(client, user)
        client.post("/onboarding", data={"home_city": "x", "home_city_id": "980002"})
        dopo = db.session.get(User, user.id)
        assert (dopo.home_city, dopo.home_city_id) == ("Borgoprovano", 980002)

    def test_profilo_mostra_la_citta_scritta_a_mano(self, app, citta):
        user = _user(home_city="Frazione Ignota")
        client = app.test_client()
        _login(client, user)
        corpo = client.get("/player/profile/edit").get_data(as_text=True)
        assert 'name="home_city" value="Frazione Ignota"' in corpo
        assert (
            "l&#39;avevi scritta a mano" in corpo or "l'avevi scritta a mano" in corpo
        )

    def test_profilo_senza_toccare_la_citta_la_lascia_com_era(self, app, citta):
        user = _user(home_city="Frazione Ignota")
        client = app.test_client()
        _login(client, user)
        client.post(
            "/player/profile/edit",
            data={
                "username": user.username,
                "email": user.email,
                "home_city": "Frazione Ignota",
                "home_city_id": "",
            },
        )
        dopo = db.session.get(User, user.id)
        assert (dopo.home_city, dopo.home_city_id) == ("Frazione Ignota", None)

    def test_profilo_sceglie_dall_elenco_e_toglie(self, app, citta):
        user = _user(home_city="Frazione Ignota")
        client = app.test_client()
        _login(client, user)
        dati = {"username": user.username, "email": user.email}
        client.post(
            "/player/profile/edit",
            data={**dati, "home_city": "Frazione Ignota", "home_city_id": "980001"},
        )
        dopo = db.session.get(User, user.id)
        assert (dopo.home_city, dopo.home_city_id) == ("Borgoprova", 980001)

        client.post(
            "/player/profile/edit", data={**dati, "home_city": "", "home_city_id": ""}
        )
        dopo = db.session.get(User, user.id)
        assert (dopo.home_city, dopo.home_city_id) == (None, None)

    def test_profilo_collega_il_nome_a_mano_se_indica_un_comune_solo(self, app, citta):
        user = _user(home_city="borgoprova")
        client = app.test_client()
        _login(client, user)
        corpo = client.get("/player/profile/edit").get_data(as_text=True)
        assert 'name="home_city_id" value="980001"' in corpo
        assert "data-campo-a-mano hidden" in corpo

    def test_onboarding_nome_a_mano_ambiguo_non_si_collega_a_un_omonimo(
        self, app, citta
    ):
        """Un nome con più comuni non diventa il più popoloso solo salvando.

        Prima il modulo riceveva l'id del più popoloso dalla zona, e salvando
        senza toccare il campo il profilo finiva su un comune mai scelto.
        """
        for cid, prov, pop in ((980011, "AA", 5000), (980012, "BB", 300)):
            db.session.add(
                Citta(
                    id=cid,
                    nome="Castelprova",
                    chiave="castelprova",
                    provincia=prov,
                    regione="Prova",
                    latitude=41.0,
                    longitude=14.0,
                    popolazione=pop,
                )
            )
        db.session.commit()
        user = _user(onboarding_completed=False, home_city="Castelprova")
        client = app.test_client()
        client.set_cookie(NOME_COOKIE, "980001:30")  # il profilo ha già una città
        _login(client, user)
        corpo = client.get("/onboarding").get_data(as_text=True)
        assert 'name="home_city" value="Castelprova"' in corpo
        assert 'name="home_city_id" value=""' in corpo
        assert "980011" not in corpo and 'value="980001"' not in corpo

    def test_ricerca_conta_sale_e_giocatori_delle_citta_trovate(self, app, citta):
        from models.location.models import BilliardHall

        for _ in range(3):
            _user(home_city="borgoprova")
        db.session.add(BilliardHall(name="Sala", city="Borgoprova", is_active=True))
        db.session.commit()
        voci = {
            v["id"]: v
            for v in app.test_client()
            .get("/zona/citta?q=borgoprova")
            .get_json()["citta"]
        }
        assert (voci[980001]["giocatori"], voci[980001]["sale"]) == (3, 1)
        assert (voci[980002]["giocatori"], voci[980002]["sale"]) == (None, 0)
