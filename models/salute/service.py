"""Il lavoro giornaliero che misura attese ed errori dal registro (ADR-127)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import List, Optional

from flask import current_app
from sqlalchemy import delete

from models.base import db
from models.kpi.calendario import oggi
from models.salute.misura import Misure, misura, riassumi
from models.salute.models import ErroriDelGiorno, TempiDelGiorno
from models.transaction.manager import transactional
from models.visite.pagine import app_vera, lettore_di_pagine, nostro_host
from models.visite.registro import Registro


class SaluteService:
    @staticmethod
    def aggiorna(al: Optional[date] = None) -> List[date]:
        """Rimisura i giorni che il registro copre per intero, come le visite."""
        registro = Registro(Path(current_app.config["ACCESS_LOG"]))
        misure = misura(registro, lettore_di_pagine(app_vera()), nostro_host())
        giorni = registro.giorni_interi(al or oggi())
        SaluteService._scrivi(giorni, misure)
        return giorni

    @staticmethod
    @transactional(domain="salute")
    def _scrivi(giorni: List[date], misure: Misure) -> None:
        for tabella in (TempiDelGiorno, ErroriDelGiorno):
            db.session.execute(delete(tabella).where(tabella.giorno.in_(giorni)))
        for (giorno, endpoint), secondi in misure.tempi.items():
            if giorno in giorni:
                attesa = riassumi(secondi)
                db.session.add(
                    TempiDelGiorno(
                        giorno=giorno,
                        endpoint=endpoint,
                        richieste=attesa.richieste,
                        lente=attesa.lente,
                        mediana=attesa.mediana,
                        p95=attesa.p95,
                    )
                )
        for (giorno, stato, endpoint, da), volte in misure.errori.items():
            if giorno in giorni:
                db.session.add(
                    ErroriDelGiorno(
                        giorno=giorno,
                        stato=stato,
                        endpoint=endpoint,
                        da_endpoint=da,
                        volte=volte,
                    )
                )
