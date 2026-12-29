"""«Oggi», il catalogo che si filtra e la scheda, dalle route (fase 4c).

I filtri sono collegamenti: qui si verifica che l'indirizzo filtri davvero, che
la pillola accesa porti a spegnersi, e che la variante scelta nell'allenamento
arrivi sulla prova.
"""

from __future__ import annotations

import json
import re
import uuid

from models.base import db
from models.challenge.models import Challenge, ChallengeAttempt
from models.challenge.profile_service import ChallengeProfileService
from models.user.models import User
from models.user.role_enum import UserRole


def _utente(ruolo=UserRole.PLAYER.value) -> int:
    suffix = uuid.uuid4().hex[:8]
    user = User(
        username=f"u_{suffix}",
        email=f"u_{suffix}@test.local",
        role=ruolo,
        is_verified=True,
    )
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    return user.id


def _login(client, user_id: int) -> None:
    with client.session_transaction() as session:
        session["_user_id"] = db.session.get(User, user_id).get_id()
        session["_fresh"] = True


def _esercizio(titolo: str, **profilo) -> int:
    c = Challenge(
        title=titolo,
        description="Istruzioni",
        image_path="x.png",
        pass_fail_only=False,
        max_score=10,
        is_active=True,
    )
    db.session.add(c)
    db.session.commit()
    if profilo:
        ChallengeProfileService.set_profile(c.id, **profilo)
        db.session.commit()
    return c.id


def test_oggi_senza_storia_invita_a_cominciare(app, client):
    with app.app_context():
        _esercizio(f"Uno {uuid.uuid4().hex[:5]}")
        player = _utente()
    _login(client, player)
    pagina = client.get("/challenges/").get_data(as_text=True)
    assert "Per cominciare" in pagina
    assert "Vedi gli esercizi" in pagina
    assert "/challenges/catalog" in pagina


def test_l_indirizzo_filtra_il_catalogo(app, client):
    sigla = uuid.uuid4().hex[:6]
    with app.app_context():
        _esercizio(f"ColDraw {sigla}", abilita=["posizione"], gesti=["draw"])
        _esercizio(f"ColoStop {sigla}", abilita=["posizione"], gesti=["stop"])
        player = _utente()
    _login(client, player)

    tutto = client.get("/challenges/catalog").get_data(as_text=True)
    assert f"ColDraw {sigla}" in tutto and f"ColoStop {sigla}" in tutto

    draw = client.get("/challenges/catalog?gesto=draw").get_data(as_text=True)
    assert f"ColDraw {sigla}" in draw
    assert f"ColoStop {sigla}" not in draw
    # la pillola accesa porta a spegnersi, le altre sommano il filtro
    assert 'href="/challenges/catalog"\n   aria-current="true">draw' in draw
    assert "/challenges/catalog?abilita=posizione&amp;gesto=draw" in draw


def test_un_filtro_sconosciuto_non_rompe_la_pagina(app, client):
    with app.app_context():
        player = _utente()
    _login(client, player)
    risposta = client.get("/challenges/catalog?gesto=boh&livello=99&ordine=x")
    assert risposta.status_code == 200


def test_la_scheda_mostra_etichette_e_chi_l_ha_provato(app, client):
    with app.app_context():
        cid = _esercizio(
            f"Scheda {uuid.uuid4().hex[:5]}",
            abilita=["tiro"],
            gesti=["stop"],
            declared_level=2,
            family="stop shot",
            family_step=1,
            cue_ball_reset=True,
        )
        player = _utente()
    _login(client, player)
    pagina = client.get(f"/challenges/{cid}").get_data(as_text=True)
    assert "Liv. 2" in pagina and "Tiro" in pagina and ">stop<" in pagina
    assert "stop shot · passo 1" in pagina
    assert "la bianca si rimette a ogni tiro" in pagina
    assert (
        "ancora nessuno l&#39;ha provato" in pagina
        or "ancora nessuno l'ha provato" in pagina
    )


def test_la_variante_scelta_arriva_sulla_prova(app, client):
    with app.app_context():
        cid = _esercizio(
            f"Lati {uuid.uuid4().hex[:5]}",
            variants=[{"label": "destra"}, {"label": "sinistra"}],
        )
        sinistra = db.session.get(Challenge, cid).variants[1].id
        player = _utente()
    _login(client, player)

    pagina = client.get(f"/challenges/{cid}/train").get_data(as_text=True)
    assert "Da che parte" in pagina and f'value="{sinistra}"' in pagina

    risposta = client.post(
        f"/challenges/{cid}/train",
        json={"score": 7, "variant_id": str(sinistra)},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert risposta.status_code == 200, risposta.get_data(as_text=True)
    assert risposta.get_json()["attempt"]["variant"] == "sinistra"
    with app.app_context():
        prova = ChallengeAttempt.query.filter_by(challenge_id=cid).one()
        assert prova.variant_id == sinistra

    scheda = client.get(f"/challenges/{cid}").get_data(as_text=True)
    assert "mai provata" in scheda  # la destra
    assert "70%" in scheda  # la sinistra: 7 su 10


def test_la_variante_di_un_altro_esercizio_si_rifiuta(app, client):
    with app.app_context():
        altro = _esercizio(
            f"Altro {uuid.uuid4().hex[:5]}", variants=[{"label": "A"}, {"label": "B"}]
        )
        variante = db.session.get(Challenge, altro).variants[0].id
        cid = _esercizio(f"Questo {uuid.uuid4().hex[:5]}")
        player = _utente()
    _login(client, player)
    risposta = client.post(
        f"/challenges/{cid}/train",
        json={"score": 7, "variant_id": variante},
        headers={"X-Requested-With": "XMLHttpRequest"},
    )
    assert risposta.status_code == 422
    with app.app_context():
        assert ChallengeAttempt.query.filter_by(challenge_id=cid).count() == 0


def test_la_pagina_racconta_le_proprie_prove_e_porta_all_elenco(app, client):
    with app.app_context():
        cid = _esercizio(f"Storia {uuid.uuid4().hex[:5]}")
        player = _utente()
    _login(client, player)

    prima = client.get(f"/challenges/{cid}").get_data(as_text=True)
    assert "Allenati" in prima
    assert "Tutte le prove" not in prima

    for punti in (4, 5, 8):
        client.post(f"/challenges/{cid}/train", json={"score": punti})
    dopo = client.get(f"/challenges/{cid}").get_data(as_text=True)
    assert "di media su 10" in dopo
    assert "In oro il tuo record: 8." in dopo
    assert f"/challenges/{cid}/prove" in dopo

    elenco = client.get(f"/challenges/{cid}/prove").get_data(as_text=True)
    for punti in (4, 5, 8):
        assert f"{punti} su 10" in elenco


def test_l_elenco_delle_prove_e_solo_il_proprio(app, client):
    with app.app_context():
        cid = _esercizio(f"Altrui {uuid.uuid4().hex[:5]}")
        prova = ChallengeAttempt(
            challenge_id=cid, user_id=_utente(), completed=True, score=4
        )
        db.session.add(prova)
        db.session.commit()
        chi_guarda = _utente()
    _login(client, chi_guarda)
    elenco = client.get(f"/challenges/{cid}/prove").get_data(as_text=True)
    assert "Non hai ancora provato questo esercizio." in elenco
    assert "/challenges/attempt/" not in elenco


def test_ho_finito_racconta_oggi_e_la_nota_torna_li(app, client):
    with app.app_context():
        cid = _esercizio(f"Fine {uuid.uuid4().hex[:5]}")
        player = _utente()
    _login(client, player)
    fine = f"/challenges/{cid}/train/finished"
    assert client.get(fine).status_code == 302

    for punti in (4, 8):
        client.post(f"/challenges/{cid}/train", json={"score": punti})
    assert fine in client.get(f"/challenges/{cid}/train").get_data(as_text=True)
    pagina = client.get(fine).get_data(as_text=True)
    assert "su 10, in 2 prove" in pagina

    nota = re.search(r"/challenges/train/summary/\d+/notes", pagina)
    assert nota is not None
    risposta = client.post(nota.group(), data={"notes": "Tavolo 4"})
    assert risposta.location.endswith(fine)
    assert "Tavolo 4" in client.get(fine).get_data(as_text=True)


SCENA_NELL_ANGOLO = {
    "v": 4,
    "orient": "h",
    "items": [
        {"id": "a", "type": "ball", "ball": "cue", "x": 101, "y": 273},
        {"id": "b", "type": "ball", "ball": "1", "x": 51, "y": 199},
    ],
}


def test_un_esercizio_disegnato_si_vede_da_vicino(app, client):
    """La scena dice dove sono le bilie, quindi il ritaglio non ne perde (ADR-115)."""
    with app.app_context():
        esercizio = _esercizio(f"Disegnato {uuid.uuid4().hex[:5]}")
        db.session.get(Challenge, esercizio).diagram_scene = json.dumps(
            SCENA_NELL_ANGOLO
        )
        db.session.commit()
        player = _utente()
    _login(client, player)

    pagina = client.get(f"/challenges/{esercizio}").get_data(as_text=True)
    assert "--larghezza:" in pagina
    assert "is-intero" not in pagina


def test_una_foto_si_vede_intera(app, client):
    """Di una foto non si sa dove siano le bilie: non si ritaglia (ADR-087)."""
    with app.app_context():
        esercizio = _esercizio(f"Foto {uuid.uuid4().hex[:5]}")
        player = _utente()
    _login(client, player)

    pagina = client.get(f"/challenges/{esercizio}").get_data(as_text=True)
    assert "is-intero" in pagina
    assert "--larghezza:" not in pagina


def test_il_cuore_sta_anche_sulla_pagina_dell_esercizio(app, client):
    with app.app_context():
        esercizio = _esercizio(f"Cuore {uuid.uuid4().hex[:5]}")
        player = _utente()
    _login(client, player)

    indirizzo = f"/challenges/{esercizio}"
    cuore = re.compile(r"<button[^>]*data-favorite[^>]*>")

    def acceso() -> bool:
        trovato = cuore.search(client.get(indirizzo).get_data(as_text=True))
        assert trovato is not None
        return 'aria-pressed="true"' in trovato.group()

    assert not acceso()
    client.post(f"{indirizzo}/favorite")
    assert acceso()
