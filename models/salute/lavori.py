"""Com'è andato l'ultimo giro di ogni lavoro periodico (``scripts/esito.py``)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from flask_babel import lazy_gettext as _l

_GIORNALIERO = timedelta(hours=26)
#: Un giro saltato si perdona: gli orari di PythonAnywhere scivolano.
_ORARIO = timedelta(hours=2, minutes=30)


class Lavoro(Enum):
    """Il valore è il nome con cui lo script scrive il suo esito."""

    COPIA = "copia"
    CODICE = "codice"
    PROMEMORIA = "promemoria"
    DOMANDE = "demand"
    PROVE = "prove"
    ESAMI = "exam_requests"
    PROPOSTE = "match_proposals"
    SEGNALAZIONI = "feedback"
    VISITE = "visite"
    SALUTE = "salute"

    @property
    def nome(self) -> str:
        return str(_NOMI[self])

    @property
    def ogni(self) -> timedelta:
        return _ORARIO if self is Lavoro.PROMEMORIA else _GIORNALIERO


_NOMI: Dict[Lavoro, Any] = {
    Lavoro.COPIA: _l("Copia del database"),
    Lavoro.CODICE: _l("Codice nuovo"),
    Lavoro.PROMEMORIA: _l("Promemoria delle partite"),
    Lavoro.DOMANDE: _l("Richieste di gare in zona"),
    Lavoro.PROVE: _l("Gare di prova scadute"),
    Lavoro.ESAMI: _l("Richieste d'esame scadute"),
    Lavoro.PROPOSTE: _l("Proposte di sfida scadute"),
    Lavoro.SEGNALAZIONI: _l("Segnalazioni verso GitHub"),
    Lavoro.VISITE: _l("Conto delle visite"),
    Lavoro.SALUTE: _l("Tempi ed errori"),
}


class Stato(Enum):
    FATTO = "fatto"
    FALLITO = "fallito"
    #: L'ultimo giro è troppo vecchio.
    FERMO = "fermo"
    #: Non ha ancora scritto un esito.
    MAI_VISTO = "mai_visto"

    @property
    def nome(self) -> str:
        return str(_STATI[self])


_STATI: Dict[Stato, Any] = {
    Stato.FATTO: _l("fatto"),
    Stato.FALLITO: _l("non riuscito"),
    Stato.FERMO: _l("fermo"),
    Stato.MAI_VISTO: _l("mai visto"),
}


@dataclass(frozen=True)
class Esito:
    lavoro: Lavoro
    stato: Stato
    quando: Optional[datetime] = None
    dettaglio: str = ""

    @property
    def va_guardato(self) -> bool:
        return self.stato in (Stato.FALLITO, Stato.FERMO)


def leggi_esiti(cartella: Path, adesso: datetime) -> List[Esito]:
    """Uno per lavoro, prima quelli da guardare."""
    esiti = [_esito(lavoro, cartella, adesso) for lavoro in Lavoro]
    return sorted(esiti, key=lambda e: not e.va_guardato)


def _esito(lavoro: Lavoro, cartella: Path, adesso: datetime) -> Esito:
    try:
        scritto = json.loads(
            (cartella / f"{lavoro.value}.json").read_text(encoding="utf-8")
        )
        quando = datetime.fromisoformat(scritto["quando"])
    except (OSError, ValueError, KeyError):
        return Esito(lavoro, Stato.MAI_VISTO)
    if not scritto["riuscito"]:
        stato = Stato.FALLITO
    elif adesso - quando > lavoro.ogni:
        stato = Stato.FERMO
    else:
        stato = Stato.FATTO
    return Esito(lavoro, stato, quando, scritto["dettaglio"])
