"""I colpi e i due lati nella pagina di un esercizio."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

import pytest

from models.base import db
from models.challenge.catalog_view import VariantLine, variants_fan
from models.challenge.colpi import ULTIME_PROVE, ultimi_colpi
from models.challenge.models import (
    Challenge,
    ChallengeAttempt,
    ChallengeShot,
    ChallengeVariant,
)
from models.challenge.recording import RecordingMode
from models.user.models import User

pytestmark = pytest.mark.unit

SCENA = json.dumps(
    {
        "v": 1,
        "items": [
            {
                "type": "target",
                "x": 600,
                "y": 200,
                "rings": 3,
                "step": 50,
                "values": [3, 2, 1],
            }
        ],
    }
)


@pytest.fixture(autouse=True)
def contesto(app):
    with app.test_request_context():
        yield


def _giocatore() -> int:
    sigla = uuid.uuid4().hex[:8]
    user = User(username=f"c_{sigla}", email=f"c_{sigla}@test.local")
    user.set_password("test1234")
    db.session.add(user)
    db.session.commit()
    return user.id


def _esercizio(modo=RecordingMode.SHOTS) -> Challenge:
    esercizio = Challenge(
        title="Stop",
        description="x",
        image_path="x.png",
        pass_fail_only=False,
        max_score=6,
        shots_count=2,
        recording_mode=modo.value,
        diagram_scene=SCENA,
        is_active=True,
    )
    db.session.add(esercizio)
    db.session.commit()
    return esercizio


def _prova(esercizio, chi, punti, *, giorno=0, variante=None, chiusa=True) -> None:
    prova = ChallengeAttempt(
        challenge_id=esercizio.id,
        user_id=chi,
        completed=chiusa,
        score=0,
        variant_id=variante,
        attempted_at=datetime(2026, 1, 1) + timedelta(days=giorno),
    )
    prova.shots = [
        ChallengeShot(
            position=n,
            made=punto is not None,
            points=0,
            x=punto[0] if punto else None,
            y=punto[1] if punto else None,
        )
        for n, punto in enumerate(punti, start=1)
    ]
    db.session.add(prova)
    db.session.commit()


class TestUltimiColpi:
    def test_mette_insieme_le_ultime_prove_chiuse(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        for giorno in range(ULTIME_PROVE + 2):
            _prova(esercizio, chi, [(640, 200), None], giorno=giorno)
        _prova(esercizio, chi, [(640, 200)], giorno=99, chiusa=False)
        nuvola = ultimi_colpi(esercizio, chi)
        assert nuvola is not None
        assert len(nuvola.colpi) == ULTIME_PROVE * 2
        assert nuvola.imbucate == 50
        assert nuvola.lettura.headline == "Arrivi lungo"

    def test_senza_un_imbucata_non_c_e_nuvola(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        _prova(esercizio, chi, [None, None])
        assert ultimi_colpi(esercizio, chi) is None

    def test_col_totale_non_c_e_nuvola(self, db_session):
        assert ultimi_colpi(_esercizio(RecordingMode.TOTAL), _giocatore()) is None

    def test_le_prove_ribaltate_non_si_mescolano_alle_altre(self, db_session):
        esercizio, chi = _esercizio(), _giocatore()
        ribaltata = ChallengeVariant(
            challenge_id=esercizio.id, label="sinistra", mirrored=True
        )
        db.session.add(ribaltata)
        db.session.commit()
        _prova(esercizio, chi, [(600, 240)], giorno=1)
        _prova(esercizio, chi, [(600, 240)], giorno=2, variante=ribaltata.id)
        nuvola = ultimi_colpi(esercizio, chi)
        assert nuvola is not None
        assert len(nuvola.colpi) == 1
        assert nuvola.specchio == "x"
        # In basso nel disegno è destra; allo specchio è la sinistra di chi tira.
        assert nuvola.lettura.headline == "Arrivi a sinistra"


class TestVentaglioDelleVarianti:
    def test_la_sinistra_si_disegna_a_sinistra(self):
        disegno = variants_fan(
            [
                VariantLine("destra", attempts=2, best=9, average_pct=80),
                VariantLine("Sinistra", attempts=2, best=4, average_pct=40),
            ]
        )
        assert disegno is not None
        assert (disegno.sinistra.nome, disegno.destra.nome) == ("Sinistra", "destra")

    def test_nomi_che_non_dicono_un_lato_restano_nell_ordine_dell_autore(self):
        disegno = variants_fan(
            [
                VariantLine("B", attempts=1, best=1, average_pct=10),
                VariantLine("A", attempts=1, best=1, average_pct=10),
            ]
        )
        assert disegno is not None
        assert disegno.sinistra.nome == "B"

    def test_riuscito_o_no_vale_la_quota_delle_riuscite(self):
        assert VariantLine("destra", attempts=4, passed_count=3).quota == 75

    @pytest.mark.parametrize(
        "righe",
        [
            [VariantLine("A", attempts=1, average_pct=50), VariantLine("B")],
            [VariantLine(n, attempts=1, average_pct=50) for n in "ABC"],
            # Senza un massimo non c'è una quota da disegnare.
            [VariantLine(n, attempts=1, best=7) for n in "AB"],
        ],
    )
    def test_senza_due_lati_misurati_restano_le_righe(self, righe):
        assert variants_fan(righe) is None
