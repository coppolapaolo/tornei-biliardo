"""La scheda di una sala, e la storia di come è cambiata (ADR-102, ADR-075).

Chi può correggerla è più di uno e nessuno approva prima: in cambio ogni
modifica resta scritta, con chi, quando e che cosa.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

from models.base import db
from models.location.models import BilliardHall
from models.segnalazione.models import TipoContenuto
from models.segnalazione.visibilita import segna_corretto
from models.storia.models import SettingsChange, SettingsChangeAction
from models.storia.models import SettingsChangeSource
from models.storia.service import StoriaModificheService

#: Le voci della scheda che si leggono dalla colonna con lo stesso nome.
COLONNE = (
    "name",
    "address",
    "city",
    "postal_code",
    "country",
    "phone",
    "email",
    "website",
    "number_of_tables",
    "hourly_rate",
    "latitude",
    "longitude",
    "is_active",
    "verified",
)


def campi_della_scheda(sala: BilliardHall) -> Dict[str, Any]:
    """Le voci della scheda e quanto valgono adesso."""
    return {
        **{colonna: getattr(sala, colonna) for colonna in COLONNE},
        "table_types": ", ".join(sala.get_table_types()),
        "servizi": ", ".join(sala.servizi),
        "numeri_tavoli": sala.numeri_tavoli,
        "orari": sala.orari,
    }


@contextmanager
def modifica_tracciata(sala: BilliardHall, autore: Any) -> Iterator[None]:
    """Scrive nella storia ciò che il blocco cambia sulla scheda."""
    prima = campi_della_scheda(sala)
    yield
    StoriaModificheService.registra(
        cambi=StoriaModificheService.differenze(prima, campi_della_scheda(sala)),
        billiard_hall_id=sala.id,
        autore=autore,
        provenienza=SettingsChangeSource.SALA,
    )
    segna_corretto(TipoContenuto.SALA, sala.id)


def registra_foto(sala: BilliardHall, autore: Any) -> None:
    """Una foto nuova: il percorso del file non dice niente a chi legge."""
    StoriaModificheService.registra(
        cambi={},
        billiard_hall_id=sala.id,
        autore=autore,
        provenienza=SettingsChangeSource.SALA,
        azione=SettingsChangeAction.FOTO,
    )
    segna_corretto(TipoContenuto.SALA, sala.id)


def storia_della_scheda(venue_id: int) -> List[SettingsChange]:
    return StoriaModificheService.voci_della_sala(venue_id)


def ultima_modifica(venue_id: int) -> Optional[SettingsChange]:
    return (
        db.session.query(SettingsChange)
        .filter_by(billiard_hall_id=venue_id)
        .order_by(SettingsChange.id.desc())
        .first()
    )
