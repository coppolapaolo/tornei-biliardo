"""La vetrina mostra l'indirizzo del sito, non quello da cui la si guarda.

Le schermate della guida nascono da un'app locale e mostravano al direttore
`http://127.0.0.1:5099/g/` come indirizzo da condividere (issue #454).
"""

import uuid
from datetime import date, timedelta

import pytest

from models import Gara, User
from models.base import db
from models.campionato.models import Campionato
from models.status_enum import Discipline, GaraStatus
from models.user.role_enum import UserRole

SITO = "https://sito.example"


@pytest.fixture
def client(app, db_session):
    uid = uuid.uuid4().hex[:8]
    admin = User(
        username=f"vi_{uid}", email=f"vi_{uid}@test.com", role=UserRole.ADMIN.value
    )
    admin.set_password("test123")
    db.session.add(admin)
    db.session.commit()
    client = app.test_client()
    client.post("/auth/login", data={"username": admin.username, "password": "test123"})
    return client


@pytest.fixture
def pagina(request, db_session):
    """La vetrina di una gara o di un campionato, e la lettera del suo link."""
    if request.param == "gara":
        voce = Gara(
            name="Prova",
            number=1,
            date=date.today() + timedelta(days=5),
            discipline=Discipline.NINE_BALL.value,
            distance=5,
            status=GaraStatus.INSCRIPTION.value,
        )
        lettera = "g"
    else:
        voce = Campionato(name=f"C{uuid.uuid4().hex[:6]}")
        lettera = "c"
    db.session.add(voce)
    db.session.commit()
    return f"/admin/{request.param}/{voce.id}/vetrina", lettera


@pytest.mark.parametrize("pagina", ["gara", "campionato"], indirect=True)
@pytest.mark.parametrize(
    "configurato, mostrato", [(SITO, SITO), (None, "http://localhost")]
)
def test_la_vetrina_mostra_l_indirizzo_del_sito(
    app, client, pagina, monkeypatch, configurato, mostrato
):
    monkeypatch.setitem(app.config, "PUBLIC_BASE_URL", configurato)
    url, lettera = pagina

    html = client.get(url).get_data(as_text=True)

    assert f'<span class="input-group-text">{mostrato}/{lettera}/</span>' in html
    assert f'c7-vetrina__url mt-2">{mostrato}/{lettera}/' in html
