"""«Come va il sito»: le pagine dell'amministratore (ADR-100, ADR-125)."""

from __future__ import annotations

import csv
import io
from typing import Iterable

from flask import Blueprint, Response, render_template, request
from flask_babel import gettext as _
from flask_login import login_required

from models.kpi.andamento import Misura, pagina_andamento
from models.kpi.arrivi import pagina_arrivi
from models.kpi.attivita import Funzione
from models.kpi.calendario import oggi
from models.kpi.chi import RigaPersona
from models.kpi.funzioni import pagina_funzioni
from models.kpi.misure import (
    GIORNI_PER_COMINCIARE,
    GIORNI_PER_UNA_TAPPA,
    SETTIMANE_DI_RITORNO,
)
from models.kpi.pagina import pagina_kpi
from models.kpi.gare_e_sfide import dalla_gara_alla_sfida
from models.kpi.periodo import Periodo
from models.kpi.persone import GIORNI_DA_ATTIVO, Segmento, pagina_persone
from models.kpi.salute import GIORNI_DEGLI_ERRORI, GIORNI_DI_GIOCO, pagina_salute
from models.kpi.zone import PERSONE_PER_SETTIMANA, SETTIMANE_BUONE
from utils import admin_required

kpi_bp = Blueprint("kpi", __name__)

#: Quanti nomi stanno nella pagina: l'elenco intero è nel CSV.
NOMI_IN_PAGINA = 30


@kpi_bp.route("/")
@login_required
@admin_required
def index():
    """Come vivono le community, in poche domande."""
    return render_template(
        "admin/kpi.html",
        kpi=pagina_kpi(),
        giorni_per_cominciare=GIORNI_PER_COMINCIARE,
        giorni_per_una_tappa=GIORNI_PER_UNA_TAPPA,
        settimane_di_ritorno=SETTIMANE_DI_RITORNO,
        persone_per_settimana=PERSONE_PER_SETTIMANA,
        settimane_buone=SETTIMANE_BUONE,
    )


@kpi_bp.route("/andamento")
@login_required
@admin_required
def andamento() -> str:
    """Una misura nel tempo, accanto al periodo prima, con i nomi."""
    misura, periodo = _misura(), _periodo()
    return render_template(
        "admin/come_va/andamento.html",
        pagina=pagina_andamento(misura, periodo),
        misura=misura,
        misure=list(Misura),
        periodo=periodo,
        periodi=list(Periodo),
        nomi_in_pagina=NOMI_IN_PAGINA,
    )


@kpi_bp.route("/andamento.csv")
@login_required
@admin_required
def andamento_csv() -> Response:
    misura, periodo = _misura(), _periodo()
    return _csv(
        pagina_andamento(misura, periodo).persone, f"{misura.value}-{periodo.giorni}"
    )


@kpi_bp.route("/persone")
@login_required
@admin_required
def persone() -> str:
    """Tutti, uno per uno, e come stanno."""
    segmento = request.args.get("segmento", Segmento.SI_ALLONTANANO, type=Segmento)
    return render_template(
        "admin/come_va/persone.html",
        pagina=pagina_persone(segmento),
        segmenti=list(Segmento),
        giorni_da_attivo=GIORNI_DA_ATTIVO,
    )


@kpi_bp.route("/funzioni")
@login_required
@admin_required
def funzioni() -> str:
    """Che cosa si usa, chi torna a usarlo, e i nomi."""
    periodo = _periodo()
    return render_template(
        "admin/come_va/funzioni.html",
        pagina=pagina_funzioni(periodo, _funzione()),
        gara_sfida=dalla_gara_alla_sfida(),
        periodo=periodo,
        periodi=list(Periodo),
        nomi_in_pagina=NOMI_IN_PAGINA,
    )


@kpi_bp.route("/arrivi")
@login_required
@admin_required
def arrivi() -> str:
    """Da dove vengono le visite di chi non ha un account (ADR-126)."""
    periodo = _periodo(Periodo.MESE)
    return render_template(
        "admin/come_va/arrivi.html",
        pagina=pagina_arrivi(periodo),
        periodo=periodo,
        periodi=list(Periodo),
    )


@kpi_bp.route("/salute")
@login_required
@admin_required
def salute() -> str:
    """Attese, errori, lavori periodici, messaggi (ADR-127)."""
    return render_template(
        "admin/come_va/salute.html",
        pagina=pagina_salute(),
        giorni_degli_errori=GIORNI_DEGLI_ERRORI,
        giorni_di_gioco=GIORNI_DI_GIOCO,
    )


@kpi_bp.route("/funzioni.csv")
@login_required
@admin_required
def funzioni_csv() -> Response:
    periodo = _periodo()
    pagina = pagina_funzioni(periodo, _funzione())
    return _csv(pagina.persone, f"{pagina.scelta.funzione.value}-{periodo.giorni}")


def _misura() -> Misura:
    return request.args.get("misura", Misura.ATTIVI, type=Misura)


def _periodo(di_solito: Periodo = Periodo.TRE_MESI) -> Periodo:
    return request.args.get("giorni", di_solito, type=lambda testo: Periodo(int(testo)))


def _funzione() -> Funzione | None:
    return request.args.get("funzione", type=Funzione)


def _csv(persone: Iterable[RigaPersona], nome: str) -> Response:
    testo = io.StringIO()
    foglio = csv.writer(testo)
    foglio.writerow([_("Giocatore"), _("Nome"), _("Volte"), _("L'ultima volta")])
    foglio.writerows(
        [
            _cella(riga.user.username),
            _cella(riga.user.full_name or ""),
            riga.volte,
            riga.ultimo_giorno.isoformat(),
        ]
        for riga in persone
    )
    return Response(
        # Il segno in testa dice a Excel che è UTF-8.
        "\ufeff" + testo.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename={nome}-{oggi()}.csv",
            "Cache-Control": "no-store",
        },
    )


def _cella(testo: str) -> str:
    """Un nome che comincia come una formula resta un nome, in Excel."""
    return f"'{testo}" if testo[:1] in ("=", "+", "-", "@") else testo
