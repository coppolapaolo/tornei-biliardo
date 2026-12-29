"""Il profilo, proprio e altrui, dopo le statistiche in una pagina (ADR-111).

Il proprio profilo dice chi sei e porta alle statistiche. Quello di un altro
mostra le stesse carte in forma ridotta, e solo ciò che la persona ha scelto:
quello che è spento non deve comparire in nessun numero, non solo sparire
dall'elenco.
"""

import re
import uuid
from datetime import date, timedelta

import pytest
from flask import g

from models import User, db
from models.base import utc_now
from models.campionato.models import Campionato
from models.competition.models import Gara, Inscription
from models.individual_match.models import IndividualMatch
from models.match.models import Match
from models.player.visibility_service import PlayerVisibilityService
from models.rating.models import MatchRatingHistory, PlayerRating, RatingSystem
from models.status_enum import Discipline, GaraStatus, MatchStatus
from models.user.privacy_models import UserPrivacySetting
from models.user.privacy_service import PrivacyService
from models.user.role_enum import UserRole
from models.user.visibilita import Visibilita


@pytest.fixture(autouse=True)
def _ctx(app, db_session):
    with app.app_context():
        yield


# ──────────────────────────────────────────────────────────────────────────
# Dati
# ──────────────────────────────────────────────────────────────────────────


def _player(**kw):
    uid = str(uuid.uuid4())[:8]
    user = User(
        username=f"v_{uid}",
        email=f"v_{uid}@test.com",
        role=UserRole.PLAYER.value,
        **kw,
    )
    user.set_password("pw123456")
    db.session.add(user)
    db.session.commit()
    return user


def _sfida(p1, p2, ore_fa, **kw):
    valori = dict(
        player1_id=p1.id,
        player2_id=p2.id,
        location="Sala Test",
        scheduled_at=utc_now() - timedelta(hours=ore_fa),
        discipline=Discipline.EIGHT_BALL.value,
        distance=3,
        is_race_to=True,
    )
    valori.update(kw)
    sfida = IndividualMatch(**valori)
    db.session.add(sfida)
    db.session.commit()
    return sfida


def _confermata(p1, p2, ore_fa=30):
    return _sfida(
        p1,
        p2,
        ore_fa,
        status=MatchStatus.CONFIRMED_BY_BOTH,
        player1_confirmed=True,
        player2_confirmed=True,
        player1_score=3,
        player2_score=1,
        winner_id=p1.id,
    )


def _in_attesa(p1, p2, ore_fa=2):
    """Firmata da ``p1`` soltanto: il risultato è quello che ha dichiarato."""
    return _sfida(
        p1,
        p2,
        ore_fa,
        status=MatchStatus.IN_PROGRESS,
        player1_confirmed=True,
        player2_confirmed=False,
        player1_score=3,
        player2_score=2,
    )


def _forfait_perso(p1, p2, ore_fa=20):
    """``p1`` abbandona: vince ``p2``. È confermata, ma non muove l'ELO."""
    return _sfida(
        p1,
        p2,
        ore_fa,
        status=MatchStatus.CLOSED_UNILATERALLY,
        player1_score=1,
        player2_score=2,
        winner_id=p2.id,
    )


def _partita_di_torneo(p1, p2, giorni_fa=3):
    campionato = Campionato(name=f"Camp {uuid.uuid4().hex[:6]}")
    db.session.add(campionato)
    db.session.commit()
    gara = Gara(
        campionato_id=campionato.id,
        name="Gara 1",
        number=1,
        date=date.today() - timedelta(days=giorni_fa),
        status=GaraStatus.COMPLETED.value,
        discipline=Discipline.EIGHT_BALL.value,
        distance=5,
    )
    db.session.add(gara)
    db.session.commit()
    match = Match(
        gara_id=gara.id,
        player1_id=p1.id,
        player2_id=p2.id,
        round_number=1,
        status=MatchStatus.CLOSED_UNILATERALLY.value,
        player1_score=5,
        player2_score=1,
        winner_id=p1.id,
    )
    db.session.add(match)
    db.session.commit()
    return match


def _client_for(app, user):
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["_user_id"] = user.get_id()
        sess["_fresh"] = True
    return client


def _get(client, url):
    g.pop("_login_user", None)
    risposta = client.get(url)
    assert risposta.status_code == 200
    return risposta.get_data(as_text=True)


@pytest.fixture
def paolo_e_pietro(app):
    """Paolo: un torneo vinto, una sfida confermata vinta, un forfait perso,
    una sfida vinta e firmata solo da lui."""
    paolo, pietro, gianni = _player(), _player(), _player()
    torneo = _partita_di_torneo(paolo, gianni)
    confermata = _confermata(paolo, pietro)
    forfait = _forfait_perso(paolo, gianni)
    attesa = _in_attesa(paolo, pietro)
    return {
        "paolo": paolo,
        "pietro": pietro,
        "gianni": gianni,
        "torneo": torneo,
        "confermata": confermata,
        "forfait": forfait,
        "attesa": attesa,
    }


def _link_sfida(sfida):
    return f"/match/matches/{sfida.id}"


def _link_partita(match):
    return f"/admin/match/{match.id}"


def _mostra(user, **scelte):
    PrivacyService.aggiorna_livelli(user.id, scelte)


def _esiti(pagina):
    trovati = re.search(r'data-esiti="(\d+) (\d+) (\d+)"', pagina)
    return tuple(int(n) for n in trovati.groups()) if trovati else None


@pytest.fixture
def guarda(app, paolo_e_pietro):
    """Apre il profilo di Paolo come lo vede Gianni."""

    def _guarda(**parametri):
        query = "&".join(f"{k}={v}" for k, v in parametri.items())
        return _get(
            _client_for(app, paolo_e_pietro["gianni"]),
            f"/player/profile/{paolo_e_pietro['paolo'].id}?{query}",
        )

    return _guarda


@pytest.mark.integration
class TestIlProprioProfilo:
    def test_riassume_e_porta_alle_statistiche(self, app, paolo_e_pietro):
        pagina = _get(_client_for(app, paolo_e_pietro["paolo"]), "/player/profile")

        assert ">2–1<" in pagina, "tornei e sfide confermate, come le statistiche"
        for sezione in ("partite", "gare", "allenamento"):
            assert f'/player/statistiche?sezione={sezione}"' in pagina
        assert _link_sfida(paolo_e_pietro["confermata"]) not in pagina

    def test_elenca_solo_le_gare_non_finite(self, app, paolo_e_pietro):
        paolo, finita = paolo_e_pietro["paolo"], paolo_e_pietro["torneo"].gara
        aperta = Gara(
            name="Gara che viene",
            number=1,
            date=date.today() + timedelta(days=3),
            status=GaraStatus.INSCRIPTION.value,
            discipline=Discipline.EIGHT_BALL.value,
            distance=5,
        )
        db.session.add(aperta)
        db.session.flush()
        for gara in (finita, aperta):
            db.session.add(Inscription(gara_id=gara.id, user_id=paolo.id))
        db.session.commit()

        pagina = _get(_client_for(app, paolo), "/player/profile")

        assert f'/gara/{aperta.id}"' in pagina
        assert f'/gara/{finita.id}"' not in pagina

    def test_aprendo_il_proprio_indirizzo_pubblico_si_torna_al_profilo(
        self, app, paolo_e_pietro
    ):
        paolo = paolo_e_pietro["paolo"]
        g.pop("_login_user", None)
        risposta = _client_for(app, paolo).get(f"/player/profile/{paolo.id}")
        assert risposta.status_code == 302
        assert risposta.location.endswith("/player/profile")


@pytest.mark.integration
class TestIlProfiloDiUnAltro:
    def test_chi_non_ha_scelto_niente_e_privato(self, guarda):
        pagina = guarda()
        assert "Profilo privato" in pagina
        assert _esiti(pagina) is None

    def test_i_numeri_seguono_la_vista(self, guarda, paolo_e_pietro):
        _mostra(paolo_e_pietro["paolo"], statistics=Visibilita.REGISTRATI)
        assert _esiti(guarda(vista="tornei")) == (1, 0, 0)
        assert _esiti(guarda()) == (2, 1, 0)
        assert _esiti(guarda(vista="tutte")) == (3, 1, 0)

    def test_i_numeri_non_portano_l_elenco_delle_partite(self, guarda, paolo_e_pietro):
        _mostra(paolo_e_pietro["paolo"], statistics=Visibilita.REGISTRATI)
        pagina = guarda()
        assert _link_sfida(paolo_e_pietro["confermata"]) not in pagina
        assert _link_partita(paolo_e_pietro["torneo"]) not in pagina

    def test_l_elenco_ha_gare_e_sfide_e_non_i_numeri(self, guarda, paolo_e_pietro):
        _mostra(paolo_e_pietro["paolo"], recent_matches=Visibilita.REGISTRATI)
        pagina = guarda()
        assert _link_sfida(paolo_e_pietro["confermata"]) in pagina
        assert _link_partita(paolo_e_pietro["torneo"]) in pagina
        assert _esiti(pagina) is None

    def test_la_sfida_in_attesa_compare_solo_in_tutte_e_col_suo_segno(
        self, guarda, paolo_e_pietro
    ):
        _mostra(paolo_e_pietro["paolo"], recent_matches=Visibilita.REGISTRATI)
        attesa = _link_sfida(paolo_e_pietro["attesa"])
        assert attesa not in guarda()
        pagina = guarda(vista="tutte")
        assert attesa in pagina
        assert pagina.count("data-in-attesa") == 1

    def test_una_partita_nascosta_esce_anche_dai_numeri(self, guarda, paolo_e_pietro):
        paolo, torneo = paolo_e_pietro["paolo"], paolo_e_pietro["torneo"]
        _mostra(
            paolo,
            statistics=Visibilita.REGISTRATI,
            recent_matches=Visibilita.REGISTRATI,
        )
        PlayerVisibilityService.hide_match(paolo.id, torneo.id)
        pagina = guarda()
        assert _link_partita(torneo) not in pagina
        assert _esiti(pagina) == (1, 1, 0)

    def test_nascondere_una_partita_non_nasconde_la_sfida_con_lo_stesso_numero(
        self, guarda, paolo_e_pietro
    ):
        """Gli id di `match` e `individual_match` si sovrappongono."""
        paolo = paolo_e_pietro["paolo"]
        torneo, sfida = paolo_e_pietro["torneo"], paolo_e_pietro["confermata"]
        assert torneo.id == sfida.id, "il caso vale solo se i numeri coincidono"
        _mostra(paolo, recent_matches=Visibilita.REGISTRATI)
        PlayerVisibilityService.hide_match(paolo.id, torneo.id)
        assert _link_sfida(sfida) in guarda()

    def test_l_elo_vuole_statistiche_ed_elo_aperti(self, guarda, paolo_e_pietro):
        paolo = paolo_e_pietro["paolo"]
        db.session.add(
            MatchRatingHistory(
                user_id=paolo.id,
                individual_match_id=paolo_e_pietro["confermata"].id,
                rating_system=RatingSystem.ELO_GLOBAL,
                old_rating=1500,
                new_rating=1537,
                delta=37,
            )
        )
        db.session.commit()

        _mostra(paolo, recent_matches=Visibilita.REGISTRATI)
        assert "1537" not in guarda()
        _mostra(paolo, statistics=Visibilita.REGISTRATI)
        assert "1537" in guarda()
        _mostra(paolo, elo=Visibilita.SOLO_IO)
        assert "1537" not in guarda()

    def test_ogni_livello_apre_a_chi_deve(self, app, paolo_e_pietro):
        """La scala intera, su un campo: chi non è entrato, chi lo è, l'admin."""
        paolo, gianni = paolo_e_pietro["paolo"], paolo_e_pietro["gianni"]
        admin = _player()
        admin.role = UserRole.ADMIN.value
        db.session.commit()

        def chi_vede():
            url = f"/player/profile/{paolo.id}"
            client = {
                "ospite": app.test_client(),
                "registrato": _client_for(app, gianni),
                "admin": _client_for(app, admin),
            }
            return {chi for chi, c in client.items() if _esiti(_get(c, url))}

        _mostra(paolo, statistics=Visibilita.SOLO_IO)
        assert chi_vede() == {"admin"}
        _mostra(paolo, statistics=Visibilita.REGISTRATI)
        assert chi_vede() == {"admin", "registrato"}
        _mostra(paolo, statistics=Visibilita.TUTTI)
        assert chi_vede() == {"admin", "registrato", "ospite"}

    def test_senza_account_si_apre_e_di_suo_non_dice_niente(self, app, paolo_e_pietro):
        """Issue #302: con i predefiniti l'ospite trova la pagina, non i dati."""
        paolo = paolo_e_pietro["paolo"]
        paolo.elo_rating = 1537
        db.session.commit()

        pagina = _get(app.test_client(), f"/player/profile/{paolo.id}")
        assert paolo.username in pagina
        assert paolo.email not in pagina
        assert "1537" not in pagina
        assert _esiti(pagina) is None
        assert "/login?next=" in pagina
        assert '<meta name="robots" content="noindex">' in pagina

    def test_guardare_un_profilo_non_scrive_impostazioni(self, guarda):
        guarda()
        assert UserPrivacySetting.query.count() == 0


@pytest.mark.integration
class TestLaPaginaDellaPrivacy:
    URL = "/player/privacy-settings"

    def test_salva_i_livelli_e_li_ripropone(self, app, paolo_e_pietro):
        paolo = paolo_e_pietro["paolo"]
        client = _client_for(app, paolo)

        risposta = client.post(self.URL, data={"statistics": "tutti", "elo": "solo_io"})

        assert risposta.status_code == 302
        livelli = PrivacyService.livelli_di(paolo.id)
        assert livelli["statistics"] is Visibilita.TUTTI
        assert livelli["elo"] is Visibilita.SOLO_IO
        assert livelli["email"] is Visibilita.SOLO_IO, "non era nel modulo"
        pagina = _get(client, self.URL)
        assert 'name="statistics" value="tutti" checked' in pagina

    def test_i_contatti_non_offrono_tutti(self, app, paolo_e_pietro):
        paolo = paolo_e_pietro["paolo"]
        client = _client_for(app, paolo)
        pagina = _get(client, self.URL)
        assert 'name="phone" value="registrati"' in pagina
        assert 'name="phone" value="tutti"' not in pagina

        # Nemmeno con una richiesta scritta a mano.
        client.post(self.URL, data={"phone": "tutti"})
        assert PrivacyService.livelli_di(paolo.id)["phone"] is Visibilita.SOLO_IO

    def test_un_livello_inventato_e_una_richiesta_sbagliata(self, app, paolo_e_pietro):
        client = _client_for(app, paolo_e_pietro["paolo"])
        assert client.post(self.URL, data={"elo": "boh"}).status_code == 400


@pytest.mark.integration
def test_le_gare_nascoste_sono_quelle_dell_iscrizione_nascosta(paolo_e_pietro):
    paolo, gara = paolo_e_pietro["paolo"], paolo_e_pietro["torneo"].gara
    iscrizione = Inscription(gara_id=gara.id, user_id=paolo.id)
    db.session.add(iscrizione)
    db.session.commit()
    assert PlayerVisibilityService.gare_nascoste(paolo.id) == set()
    PlayerVisibilityService.hide_inscription(paolo.id, iscrizione.id)
    assert PlayerVisibilityService.gare_nascoste(paolo.id) == {gara.id}


def _elo_nella_pagina(pagina):
    """Gli Elo stampati accanto al punteggio della partita."""
    return re.findall(r'class="c7-score__elo[^>]*>ELO (\d+)<', pagina)


@pytest.mark.integration
class TestEloNellaPaginaDellaPartita:
    """Accanto al punteggio vale la regola del tabellone (elo_visibility.py):
    fino al 2026-12-29 la pagina stampava l'Elo delle gare a chiunque fosse
    entrato, anche di chi lo aveva nascosto e anche nelle sfide."""

    @pytest.fixture
    def paolo_e_gianni(self, paolo_e_pietro):
        paolo, gianni = paolo_e_pietro["paolo"], paolo_e_pietro["gianni"]
        paolo.elo_rating, gianni.elo_rating = 1537, 1421
        db.session.commit()
        return paolo, gianni

    def test_chi_lo_nasconde_lo_vede_solo_lui(
        self, app, paolo_e_pietro, paolo_e_gianni
    ):
        paolo, gianni = paolo_e_gianni
        pagina = _link_partita(paolo_e_pietro["torneo"])
        assert _elo_nella_pagina(_get(_client_for(app, gianni), pagina)) == [
            "1537",
            "1421",
        ]

        _mostra(paolo, elo=Visibilita.SOLO_IO)

        assert _elo_nella_pagina(_get(_client_for(app, gianni), pagina)) == ["1421"]
        assert "1537" in _elo_nella_pagina(_get(_client_for(app, paolo), pagina))

    def test_in_una_sfida_c_e_l_elo_globale(self, app, paolo_e_pietro, paolo_e_gianni):
        paolo, gianni = paolo_e_gianni
        db.session.add(
            PlayerRating(
                user_id=paolo.id,
                rating_system=RatingSystem.ELO_GLOBAL,
                rating_value=1290.0,
            )
        )
        db.session.commit()

        pagina = _get(_client_for(app, gianni), _link_sfida(paolo_e_pietro["forfait"]))

        assert _elo_nella_pagina(pagina) == ["1290"], "Gianni non ha un Elo globale"
