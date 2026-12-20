"""Zona e posizione (ADR-088): ricerca delle città, città più vicina, scelta.

Tre endpoint aperti anche a chi non è registrato, perché la home pubblica
«vicino a te» li usa prima di qualunque accesso:

* ``GET /zona/citta?q=`` — le città mentre si scrive (JSON);
* ``POST /zona/vicina`` — la città più vicina alla posizione del telefono. È
  un POST perché le coordinate non finiscano nella riga dell'access log, come
  succederebbe a una query string: si usano per la ricerca e si buttano;
* ``POST /zona`` — sceglie la zona: nel profilo per chi è registrato, nel
  cookie ``zona`` per chi non lo è.

``zona_corrente()`` è la domanda che le pagine fanno: «qual è la zona di chi
sta guardando?».
"""

from __future__ import annotations

from datetime import timedelta
from typing import Optional

from flask import Blueprint, current_app, jsonify, redirect, request, url_for
from flask_babel import gettext as _
from flask_login import current_user

from models.base import db
from models.location.citta import Citta
from models.location.zona import (
    DURATA_COOKIE_GIORNI,
    NOME_COOKIE,
    Zona,
    ZonaService,
    raggio_valido,
)
from utils.rate_limiter import limiter
from utils.safe_redirect import safe_next_url

zona_bp = Blueprint("zona", __name__)


def zona_corrente() -> Optional[Zona]:
    """La zona di chi sta guardando questa pagina, o None."""
    return ZonaService.zona_di(current_user, request.cookies.get(NOME_COOKIE))


def zona_come_dict(zona: Optional[Zona]) -> Optional[dict]:
    if zona is None:
        return None
    return {
        "nome": zona.nome,
        "citta_id": zona.citta_id,
        "provincia": zona.provincia or "",
        "regione": zona.regione or "",
        "raggio_km": zona.raggio_km,
    }


def _dati_richiesta() -> dict:
    if request.is_json:
        dati = request.get_json(silent=True)
        return dati if isinstance(dati, dict) else {}
    return request.form.to_dict()


@zona_bp.route("/citta")
@limiter.limit("120/minute")
def cerca_citta():
    """Le città il cui nome comincia col testo scritto, con sale e giocatori."""
    trovate = ZonaService.cerca_citta(request.args.get("q", ""))
    conti = ZonaService.statistiche_citta(trovate) if trovate else {}
    return jsonify(
        citta=[
            c.come_dict(
                sale=conti.get(c.id, {}).get("sale", 0),
                giocatori=ZonaService.giocatori_da_mostrare(
                    conti.get(c.id, {}).get("giocatori", 0)
                ),
                gare=conti.get(c.id, {}).get("gare", 0),
            )
            for c in trovate
        ]
    )


@zona_bp.route("/vicina", methods=["POST"])
@limiter.limit("30/minute")
def citta_vicina():
    """La città più vicina alla posizione mandata. La posizione non si salva."""
    dati = _dati_richiesta()
    citta = ZonaService.citta_piu_vicina(dati.get("lat"), dati.get("lng"))
    if citta is None:
        return jsonify(citta=None), 404
    return jsonify(citta=citta.come_dict())


@zona_bp.route("", methods=["POST"])
@limiter.limit("60/minute")
def scegli_zona():
    """Sceglie la zona: città (facoltativa, se c'è già) e raggio.

    Risponde JSON a chi chiede JSON, altrimenti torna alla pagina ``next``.
    """
    dati = _dati_richiesta()
    vuole_json = request.is_json or request.accept_mimetypes.best == "application/json"
    grezzo = dati.get("citta_id") or None
    raggio = dati.get("raggio")
    try:
        citta_id = int(grezzo) if grezzo is not None else None
    except (TypeError, ValueError):
        citta_id = -1

    attuale = zona_corrente()
    errore = None
    # Cambiare solo il raggio vuole una zona già scelta; nel cookie, una zona
    # con la città dell'elenco (il profilo può tenere un nome scritto a mano).
    if citta_id is None and (
        attuale is None
        or (attuale.citta_id is None and not current_user.is_authenticated)
    ):
        errore = _("Scegli prima una città.")
    elif citta_id is not None and db.session.get(Citta, citta_id) is None:
        errore = _("Questa città non è nell'elenco.")
    if errore:
        if vuole_json:
            return jsonify(errore=errore), 400
        return redirect(safe_next_url(dati.get("next")) or url_for("main.index"))

    if current_user.is_authenticated:
        # Registrato senza città nel profilo, ma con la zona nel cookie
        # (scelta prima di registrarsi): cambiare il raggio porta nel profilo
        # anche la città del cookie, se no il profilo resterebbe con un
        # raggio e nessuna città.
        if citta_id is None and attuale is not None and not attuale.da_profilo:
            citta_id = attuale.citta_id
        ZonaService.salva_zona_utente(
            current_user.id, citta_id=citta_id, raggio_km=raggio
        )
        valore = None
    else:
        base = citta_id
        if base is None and attuale is not None:
            base = attuale.citta_id
        if raggio is None and attuale is not None:
            raggio = attuale.raggio_km
        valore = ZonaService.valore_cookie(int(base or 0), raggio_valido(raggio))

    if vuole_json:
        if valore is not None:
            nuova = ZonaService.zona_da_cookie(valore)
        else:
            nuova = ZonaService.zona_di(current_user)
        risposta = jsonify(zona=zona_come_dict(nuova))
    else:
        risposta = redirect(safe_next_url(dati.get("next")) or url_for("main.index"))

    if valore is not None:
        risposta.set_cookie(
            NOME_COOKIE,
            valore,
            max_age=int(timedelta(days=DURATA_COOKIE_GIORNI).total_seconds()),
            secure=bool(current_app.config.get("SESSION_COOKIE_SECURE", False)),
            httponly=True,
            samesite="Lax",
        )
    return risposta


# ─────────────────────────────────────────────── «Vorrei una gara qui»
#
# La richiesta di una gara nella città della zona (ADR-092, ADR-036). Chi è
# collegato la registra con il POST; chi non lo è viene mandato ad accedere, e
# la richiesta parte al login dall'intenzione tenuta in sessione, come il
# riscatto (ADR-086). Mai da un GET: un link preparato da qualcun altro la
# farebbe partire all'insaputa di chi accede.

#: L'intenzione di chi ha premuto il pulsante senza essere collegato. Scade:
#: lasciata in un browser condiviso, non deve partire per il prossimo che entra.
CHIAVE_GARA_QUI = "gara_qui_in_sospeso"
DURATA_GARA_QUI = 60 * 60


def _registra_richiesta(user_id: int, citta_id: int) -> None:
    from flask import flash

    from models.demand.service import DemandSignalService

    try:
        nuova = DemandSignalService.richiedi_in_citta(user_id, citta_id)[1]
    except ValueError:
        flash(_("Questa città non è nell'elenco."), "warning")
        return
    if nuova:
        flash(
            _(
                "Richiesta registrata: a sei richieste nella zona avvisiamo i "
                "direttori di gara, e ti scriviamo quando apre una gara vicino."
            ),
            "success",
        )
    else:
        flash(_("La tua richiesta per questa città c'è già."), "info")


def consuma_gara_qui_in_sospeso(user) -> None:
    """Dopo il login: se c'era una richiesta in sospeso, la registra."""
    import time

    from flask import session

    dato = session.pop(CHIAVE_GARA_QUI, None)
    if not isinstance(dato, dict):
        return
    try:
        citta_id = int(dato["citta"])
        scade = int(dato["scade"])
    except (KeyError, TypeError, ValueError):
        return
    if scade < time.time():
        return
    _registra_richiesta(user.id, citta_id)


def dimentica_gara_qui_in_sospeso() -> None:
    from flask import session

    session.pop(CHIAVE_GARA_QUI, None)


@zona_bp.route("/vorrei-una-gara", methods=["POST"])
@limiter.limit("20/minute")
def vorrei_una_gara():
    """«Vorrei una gara qui»: la registra, o porta ad accedere."""
    import time

    from flask import abort, session

    try:
        citta_id = int(request.form.get("citta_id", ""))
    except ValueError:
        abort(400)
    if db.session.get(Citta, citta_id) is None:
        abort(404)

    if current_user.is_authenticated:
        _registra_richiesta(current_user.id, citta_id)
        return redirect(url_for("main.index"))

    session[CHIAVE_GARA_QUI] = {
        "citta": citta_id,
        "scade": int(time.time()) + DURATA_GARA_QUI,
    }
    return redirect(url_for("auth.login", next=url_for("main.index")))
