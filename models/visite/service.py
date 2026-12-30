"""Il lavoro giornaliero che conta le visite dal registro (ADR-126)."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, Iterator, List, Optional
from urllib.parse import urlsplit

from flask import current_app
from sqlalchemy import delete

from models.base import db
from models.kpi.calendario import giorno_locale, istante, oggi
from models.transaction.manager import transactional
from models.visite.conteggio import Conti, conta_visite
from models.visite.models import VisiteDelGiorno
from models.visite.pagine import lettore_di_pagine
from models.visite.registro import Richiesta, file_del_registro, leggi_registro


class VisiteService:
    @staticmethod
    def aggiorna(al: Optional[date] = None) -> List[date]:
        """Riconta i giorni che il registro copre per intero, e li dà indietro.

        Il server tiene circa dieci giorni: ricontarli tutti ogni volta vuol
        dire che un lavoro saltato si recupera da solo il giorno dopo. La
        lettura sta fuori dalla transazione, che dura solo la scrittura.
        """
        percorso = Path(current_app.config["ACCESS_LOG"])
        if not file_del_registro(percorso):
            raise FileNotFoundError(f"registro degli accessi non trovato: {percorso}")

        prima = _PrimaRichiesta(leggi_registro(percorso))
        nostro = urlsplit(current_app.config.get("PUBLIC_BASE_URL") or "").hostname
        app = current_app._get_current_object()  # type: ignore[attr-defined]
        conti = conta_visite(prima, lettore_di_pagine(app), nostro or "")
        giorni = _giorni_interi(prima.quando, al or oggi())
        VisiteService._scrivi(giorni, conti)
        return giorni

    @staticmethod
    @transactional(domain="visite")
    def _scrivi(giorni: List[date], conti: Conti) -> None:
        db.session.execute(
            delete(VisiteDelGiorno).where(VisiteDelGiorno.giorno.in_(giorni))
        )
        db.session.add_all(
            VisiteDelGiorno(
                giorno=giorno,
                provenienza=provenienza.value,
                endpoint=pagina.endpoint,
                oggetto_id=pagina.oggetto_id,
                visite=quante,
            )
            for giorno in giorni
            for (provenienza, pagina), quante in conti.get(giorno, {}).items()
        )


class _PrimaRichiesta:
    """Lascia passare le richieste, e ricorda quando è arrivata la prima."""

    def __init__(self, richieste: Iterable[Richiesta]) -> None:
        self._richieste = richieste
        self.quando: Optional[datetime] = None

    def __iter__(self) -> Iterator[Richiesta]:
        for richiesta in self._richieste:
            self.quando = self.quando or richiesta.quando
            yield richiesta


def _giorni_interi(prima: Optional[datetime], al: date) -> List[date]:
    """I giorni finiti che il registro copre dalla mezzanotte."""
    if prima is None:
        return []
    giorno = giorno_locale(prima)
    if prima > istante(giorno):
        giorno += timedelta(days=1)
    return [giorno + timedelta(days=n) for n in range((al - giorno).days)]
