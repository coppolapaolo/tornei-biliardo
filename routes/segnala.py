"""«Segnala» su sale, gare, esercizi e nomi (ADR-109).

Le pagine per chi segnala, per chi cura il contenuto segnalato e per
l'amministratore. Le regole stanno in `models/segnalazione/`.
"""

from __future__ import annotations

from typing import Optional

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_babel import gettext as _
from flask_login import current_user, login_required

from models.exceptions import DomainError
from models.segnalazione import service
from models.segnalazione.contenuti import Contenuto, Pagina, trova_contenuto
from models.segnalazione.models import Motivo, TipoContenuto
from models.segnalazione.regole import MOTIVI
from models.segnalazione.visibilita import decide_amministratore, e_nascosto
from utils.permissions import admin_required
from utils.rate_limiter import limiter

segnala_bp = Blueprint("segnala", __name__, url_prefix="/segnala")


def _titolo(tipo: TipoContenuto) -> str:
    return {
        TipoContenuto.SALA: _("Segnala questa sala"),
        TipoContenuto.GARA: _("Segnala questa gara"),
        TipoContenuto.ESERCIZIO: _("Segnala questo esercizio"),
        TipoContenuto.NOME: _("Segnala questo nome"),
    }[tipo]


def _che_succede(tipo: TipoContenuto) -> str:
    return {
        TipoContenuto.SALA: _(
            "Se la segnalano tre persone diverse, la sala esce dagli elenchi "
            "finché chi ne cura la scheda non la corregge."
        ),
        TipoContenuto.GARA: _(
            "Se la segnalano tre persone diverse, la gara esce dagli elenchi "
            "finché chi la organizza non la corregge. Gli iscritti la vedono "
            "come prima."
        ),
        TipoContenuto.ESERCIZIO: _(
            "Se lo segnalano tre persone diverse, l'esercizio esce dal catalogo "
            "finché chi l'ha creato non lo corregge."
        ),
        TipoContenuto.NOME: _(
            "Se lo segnalano tre persone diverse, al suo posto compare "
            "«Giocatore» con un numero finché la persona non ne sceglie un altro."
        ),
    }[tipo]


def _contenuto(tipo: str, contenuto_id: int) -> Contenuto:
    try:
        contenuto = trova_contenuto(TipoContenuto(tipo), contenuto_id)
    except ValueError:
        contenuto = None
    if contenuto is None:
        abort(404)
    return contenuto


def _indirizzo(pagina: Pagina) -> str:
    endpoint, argomenti = pagina
    return url_for(endpoint, **argomenti)


def _torna_a_casa():
    return redirect(url_for("main.index"))


@segnala_bp.route("/<tipo>/<int:contenuto_id>", methods=["GET"])
def modulo(tipo: str, contenuto_id: int):
    """Il modulo. Senza un account si può dire solo «È illegale»."""
    contenuto = _contenuto(tipo, contenuto_id)
    motivi = MOTIVI[contenuto.tipo]
    if not current_user.is_authenticated:
        motivi = (Motivo.ILLEGALE,)
    return render_template(
        "segnala/modulo.html",
        contenuto=contenuto,
        titolo=_titolo(contenuto.tipo),
        che_succede=_che_succede(contenuto.tipo),
        motivi=motivi,
        indietro=_indirizzo(contenuto.pagina),
    )


@segnala_bp.route("/<tipo>/<int:contenuto_id>", methods=["POST"])
@limiter.limit("10/hour", methods=["POST"])
def invia(tipo: str, contenuto_id: int):
    contenuto = _contenuto(tipo, contenuto_id)
    try:
        service.segnala(
            contenuto.tipo,
            contenuto.id,
            motivo=request.form.get("motivo", ""),
            chi=current_user if current_user.is_authenticated else None,
            testo=request.form.get("testo", ""),
        )
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(url_for("segnala.modulo", tipo=tipo, contenuto_id=contenuto_id))
    flash(_("Grazie, segnalazione ricevuta."), "success")
    if not current_user.is_authenticated:
        return _torna_a_casa()
    return redirect(_indirizzo(contenuto.pagina))


@segnala_bp.route("/<tipo>/<int:contenuto_id>/avviso", methods=["GET"])
@login_required
def avviso(tipo: str, contenuto_id: int):
    """Che cosa hanno segnalato, per chi cura il contenuto. Senza dire chi:
    i nomi li vede solo l'amministratore."""
    contenuto = _contenuto(tipo, contenuto_id)
    if not contenuto.curato_da(current_user):
        abort(403)
    segnalazioni = service.segnalazioni_aperte(contenuto.tipo, contenuto.id)
    nascosto = e_nascosto(contenuto.tipo, contenuto.id)
    if not nascosto and not current_user.is_admin:
        # Una o due segnalazioni non cambiano niente: a chi cura il contenuto
        # si dicono solo i dati da correggere.
        segnalazioni = [
            s for s in segnalazioni if s.motivo == Motivo.DATI_SBAGLIATI.value
        ]
    return render_template(
        "segnala/avviso.html",
        contenuto=contenuto,
        segnalazioni=[(Motivo(s.motivo), s) for s in segnalazioni],
        nascosto=nascosto,
        aspetta_amministratore=(
            nascosto and decide_amministratore(contenuto.tipo, contenuto.id)
        ),
        nome_vero=_nome_vero(contenuto),
        pagina=_indirizzo(contenuto.pagina),
        correzione=_indirizzo(contenuto.correzione) if contenuto.correzione else None,
    )


@segnala_bp.route("/<tipo>/<int:contenuto_id>/a-posto", methods=["POST"])
@login_required
def a_posto(tipo: str, contenuto_id: int):
    contenuto = _contenuto(tipo, contenuto_id)
    try:
        service.tutto_a_posto(contenuto.tipo, contenuto.id, current_user)
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(url_for("segnala.avviso", tipo=tipo, contenuto_id=contenuto_id))
    flash(_("È di nuovo in vista."), "success")
    if current_user.is_admin:
        return redirect(url_for("segnala.elenco"))
    return redirect(_indirizzo(contenuto.pagina))


@segnala_bp.route("/nome/<int:contenuto_id>/nuovo", methods=["POST"])
@login_required
def nome_nuovo(contenuto_id: int):
    contenuto = _contenuto(TipoContenuto.NOME.value, contenuto_id)
    try:
        service.scegli_nome(contenuto.id, request.form.get("nome", ""), current_user)
    except DomainError as errore:
        flash(str(errore), "error")
        return redirect(
            url_for("segnala.avviso", tipo="nome", contenuto_id=contenuto_id)
        )
    flash(_("Nome cambiato."), "success")
    return redirect(_indirizzo(contenuto.pagina))


@segnala_bp.route("/", methods=["GET"])
@login_required
@admin_required
def elenco():
    """Tutto quello che è segnalato adesso, prima ciò che aspetta l'admin."""
    return render_template(
        "segnala/elenco.html",
        righe=service.elenco_per_amministratore(),
        Motivo=Motivo,
    )


def _nome_vero(contenuto: Contenuto) -> Optional[str]:
    if contenuto.tipo is not TipoContenuto.NOME:
        return None
    from models.base import db
    from models.user.models import User

    persona = db.session.get(User, contenuto.id)
    return persona.nome_nascosto if persona is not None else None
