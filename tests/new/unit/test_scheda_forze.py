"""Dove si è forti in una scheda, e che cosa dice la fine di una seduta (ADR-117).

Le voci si confrontano in quota dell'ottenibile (ADR-068): minuti e «fatto» un
massimo non ce l'hanno e restano fuori dal radar. Una seduta riaperta si legge
con quelle che aveva alle spalle, non con quelle venute dopo.
"""

from __future__ import annotations

import pytest

from models.grafici.soglia import linea_di_soglia
from models.training_sheet import SheetItemSpec, SheetMeasure
from models.training_sheet.elenco import schede_in_elenco
from models.training_sheet.fatto import Fatto, esito_della_seduta, fatti_della_seduta
from models.training_sheet.models import TrainingSession
from models.training_sheet.register_view import build_register
from models.training_sheet.summary_view import build_summary

from tests.new.unit.test_scheda_registro import _challenge, _scheda, _seduta, _user

RIUSCITI, MINUTI = SheetMeasure.MADE, SheetMeasure.MINUTES


@pytest.fixture
def quattro_voci(app, db_session):
    """Tre voci a riusciti su dieci, e una a minuti."""
    chi = _user(db_session)
    misure = [("A", RIUSCITI), ("B", RIUSCITI), ("C", RIUSCITI), ("D", MINUTI)]
    voci = [
        SheetItemSpec(
            challenge_id=_challenge(db_session, nome).id, measure=misura, amount=10
        )
        for nome, misura in misure
    ]
    scheda = _scheda(db_session, chi, voci)

    def seduta(*valori, giorni_fa):
        caselle = {(v.id, None): n for v, n in zip(scheda.active_items, valori)}
        return _seduta(db_session, scheda, chi, caselle, giorni_fa=giorni_fa)

    return chi, scheda, seduta


def test_la_quota_e_di_cio_che_si_poteva_fare():
    assert Fatto(8, 10, RIUSCITI).quota == 0.8
    assert Fatto(12, None, MINUTI).quota is None


def test_il_radar_tiene_solo_le_voci_con_un_massimo(quattro_voci):
    chi, scheda, seduta = quattro_voci
    seduta(4, 6, 8, 10, giorni_fa=2)
    seduta(5, 10, 0, 10, giorni_fa=1)

    radar = build_register(scheda, chi.id).radar

    assert radar is not None
    assert [v.voce.numero for v in radar.vertici] == [1, 2, 3]
    assert [v.voce.adesso for v in radar.vertici] == [50, 100, 0]
    assert [v.voce.prima for v in radar.vertici] == [40, 60, 80]


def test_la_fine_dice_chi_e_salito_e_chi_va_ripreso(quattro_voci):
    _chi, _scheda_, seduta = quattro_voci
    seduta(4, 6, 8, 10, giorni_fa=2)
    fine = build_summary(seduta(5, 10, 3, 10, giorni_fa=1))

    assert fine.salito is not None and fine.salito.numero == 2
    assert fine.salito.massimo
    assert fine.da_riprendere is not None and fine.da_riprendere.numero == 3


def test_alla_prima_seduta_non_c_e_niente_da_confrontare(quattro_voci):
    _chi, _scheda_, seduta = quattro_voci
    fine = build_summary(seduta(4, 6, 8, 10, giorni_fa=1))

    assert fine.salito is None
    assert fine.da_riprendere is None
    assert fine.radar is not None and not fine.radar.prima


def test_una_seduta_riaperta_non_si_confronta_con_quelle_dopo(quattro_voci):
    _chi, _scheda_, seduta = quattro_voci
    seduta(4, 4, 4, 10, giorni_fa=3)
    in_mezzo = seduta(6, 6, 6, 10, giorni_fa=2)
    seduta(10, 10, 10, 10, giorni_fa=1)

    fine = build_summary(in_mezzo)

    assert fine.is_best
    assert fine.previous_best == 12


def test_senza_totale_la_seduta_vale_la_quota(app, db_session):
    chi = _user(db_session)
    voce = SheetItemSpec(
        challenge_id=_challenge(db_session, "Ghost").id,
        measure=SheetMeasure.WINS,
        amount=4,
    )
    scheda = _scheda(db_session, chi, [voce])
    seduta = _seduta(db_session, scheda, chi, {(scheda.active_items[0].id, None): 3})

    esito = esito_della_seduta(seduta)

    assert esito is not None and esito.cifra == "75%"


def test_due_lati_sono_una_voce_sola(app, db_session):
    chi = _user(db_session)
    esercizio = _challenge(db_session, "Stop", varianti=("destra", "sinistra"))
    voce = SheetItemSpec(
        challenge_id=esercizio.id, measure=RIUSCITI, amount=5, per_variant=True
    )
    scheda = _scheda(db_session, chi, [voce])
    item = scheda.active_items[0]
    destra, sinistra = esercizio.variants
    seduta = _seduta(
        db_session,
        scheda,
        chi,
        {(item.id, destra.id): 4, (item.id, sinistra.id): 3},
    )

    assert fatti_della_seduta(seduta)[item.id].scritta == "7 su 10"


def test_la_scheda_con_la_seduta_aperta_sta_in_cima(quattro_voci, db_session):
    chi, scheda, seduta = quattro_voci
    seduta(4, 6, 8, 10, giorni_fa=1)
    altra = _scheda(db_session, chi, [])
    db_session.add(
        TrainingSession(
            sheet_id=scheda.id, user_id=chi.id, sheet_version=scheda.version
        )
    )
    db_session.flush()

    elenco = schede_in_elenco(chi.id)

    assert [e.scheda.id for e in elenco] == [scheda.id, altra.id]
    assert elenco[0].aperta is not None
    assert elenco[0].mancano == ["A", "B", "C", "D"]


def test_la_linea_senza_soglia_ha_i_punti_e_non_il_tratteggio():
    linea = linea_di_soglia([0.2, 0.5, 0.9], None)

    assert linea is not None
    assert len(linea.punti) == 3
    assert linea.soglia_y is None
