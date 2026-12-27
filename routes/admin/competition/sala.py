"""La sala nei moduli di gara: cosa mostrano e come si rilegge (ADR-101)."""

from typing import Any, Dict, Optional

from flask import flash, request
from flask_babel import gettext as _
from flask_login import current_user

from models.location.models import BilliardHall
from models.location.sale import elenco_per_i_moduli, trova_o_aggiungi, trova_sala
from models.location.zona import ZonaService
from utils.geo import normalizza_nome_citta


def contesto_sala(sala: Optional[BilliardHall] = None) -> Dict[str, Any]:
    """Le variabili del campo sala: l'elenco, la città di ``sala`` e quella da
    proporre per una sala nuova, che è la zona di chi scrive."""
    from routes.zona import zona_come_dict, zona_corrente

    return {
        "sale": elenco_per_i_moduli(),
        "citta_sala": (sala.city if sala else None) or "",
        "zona_proposta": zona_come_dict(zona_corrente()),
    }


def _nome() -> str:
    return " ".join(request.form.get("location", "").split())


def _citta() -> Optional[str]:
    nome, _id = ZonaService.citta_dal_modulo(
        request.form.get("sala_citta"), request.form.get("sala_citta_id")
    )
    return nome


def sala_dal_modulo(di_prova: bool = False) -> Dict[str, Any]:
    """I campi della gara per la sala scritta nel modulo.

    Una sala che non c'è ancora si aggiunge, tranne che per una gara di prova:
    la prova la vede solo chi la crea, la sala la vedrebbero tutti.
    """
    nome, citta = _nome(), _citta()
    if di_prova:
        sala = trova_sala(nome, citta)
    else:
        indicata = trova_o_aggiungi(
            nome, citta, request.form.get("available_tables"), current_user.id
        )
        sala = indicata.sala if indicata else None
        if indicata and indicata.nuova:
            _annuncia(indicata.sala)
    if sala is None:
        return {"location": nome, "billiard_hall_id": None}
    return {"location": sala.name, "billiard_hall_id": sala.id}


def sala_se_cambiata(originali: Dict[str, str]) -> Dict[str, Any]:
    """Come `sala_dal_modulo`, ma vuoto se nome e città sono quelli mostrati.

    ``originali`` è lo stato iniziale del modulo (ADR-075): senza, il modulo è
    di prima di questa versione e la sala si rilegge comunque.
    """
    if "location" not in request.form:
        return {}
    stesso_nome = _nome() == " ".join(originali.get("location", "").split())
    stessa_citta = normalizza_nome_citta(_citta()) == normalizza_nome_citta(
        originali.get("sala_citta")
    )
    if originali and stesso_nome and stessa_citta:
        return {}
    return sala_dal_modulo()


def _annuncia(sala: BilliardHall) -> None:
    if sala.city:
        flash(
            _(
                "Sala «%(nome)s» aggiunta a %(citta)s: da adesso la può "
                "scegliere chiunque.",
                nome=sala.name,
                citta=sala.city,
            ),
            "info",
        )
    else:
        flash(
            _(
                "Sala «%(nome)s» aggiunta senza città: le sue gare non "
                "compaiono fra quelle vicine finché non la scrivi nella scheda "
                "della sala.",
                nome=sala.name,
            ),
            "warning",
        )
