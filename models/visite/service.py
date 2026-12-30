"""Il lavoro giornaliero che conta le visite dal registro (ADR-126)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import List, Optional

from flask import current_app
from sqlalchemy import delete

from models.base import db
from models.kpi.calendario import oggi
from models.transaction.manager import transactional
from models.visite.conteggio import Conti, conta_visite
from models.visite.models import VisiteDelGiorno
from models.visite.pagine import app_vera, lettore_di_pagine, nostro_host
from models.visite.registro import Registro


class VisiteService:
    @staticmethod
    def aggiorna(al: Optional[date] = None) -> List[date]:
        """Riconta i giorni che il registro copre per intero, e li dà indietro.

        Il server tiene circa dieci giorni: ricontarli tutti ogni volta vuol
        dire che un lavoro saltato si recupera da solo il giorno dopo. La
        lettura sta fuori dalla transazione, che dura solo la scrittura.
        """
        registro = Registro(Path(current_app.config["ACCESS_LOG"]))
        conti = conta_visite(registro, lettore_di_pagine(app_vera()), nostro_host())
        giorni = registro.giorni_interi(al or oggi())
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
