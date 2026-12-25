# routes/sse.py
"""Aggiornamenti live: polling HTTP su una tabella condivisa fra i worker.

Il nome del modulo è storico — il trasporto era Server-Sent Events, ed è
rimasto negli URL (`/sse/poll/...`). Qui stanno gli endpoint che la pagina
interroga: gli eventi li scrive e li rilegge il dominio, in
`models/live_event.py`, che dice anche chi li emette.

    models/live_event.py: emit_event() → tabella `live_event`
                                                 ↑
                          GET /sse/poll/<scope>/<id>?since=<cursore>

Due decisioni, entrambe dettate da PythonAnywhere:

* **polling e non SSE** (ADR-021, febbraio 2026): i worker uWSGI sono sincroni
  e pochi, e una connessione SSE ne tiene occupato uno per tutta la sua
  durata. Con tre pagine aperte il sito non rispondeva più;
* **una tabella e non la memoria** (ADR-057, settembre 2026): i worker sono
  tre **processi**, e un dizionario Python vive in uno solo. Un evento scritto
  dal worker che serviva il giocatore lo vedeva soltanto un poll capitato sullo
  stesso worker: un evento su tre arrivava.

Protocollo col client (`static/js/polling.js`):

* il primo poll arriva **senza** `since`: risponde con `events: []` e il
  cursore corrente. Il client non ha un orologio da confrontare col server,
  e il passato non gli interessa: la pagina l'ha appena caricata;
* da lì in poi `since` è l'**id** dell'ultimo evento visto. SQLite ha un solo
  scrittore per volta, quindi gli id si committano in ordine: «id maggiore
  del cursore» non salta niente, e un evento emesso dentro una transazione
  compare solo al commit, insieme al fatto che lo ha generato;
* `retention` dice per quanti secondi il server conserva gli eventi. Una
  scheda rimasta nascosta più a lungo non può recuperare: il client lo sa e
  ricarica.
"""

import time
from functools import wraps
from typing import List

from flask import Blueprint, abort, current_app, jsonify, request
from flask_login import current_user
from flask_login.config import EXEMPT_METHODS

from models.base import db
from models.live_event import (
    MAX_EVENT_AGE,
    EventScope,
    current_cursor,
    events_after_ts,
    events_since,
)

sse_bp = Blueprint("sse", __name__, url_prefix="/sse")


def _poll_response(scope: EventScope, scope_id: int):
    """La risposta di ogni endpoint di poll.

    `since` assente — un client appena aperto — vale come primo poll: nessun
    evento, solo il cursore da cui partire. Un `since` con la virgola è un
    timestamp del vecchio client: per lui vale ancora il criterio a tempo.
    """
    since = request.args.get("since", type=int)
    grezzo = request.args.get("since")
    if since is None and grezzo is not None:
        try:
            since_ts = float(grezzo)
        except ValueError:
            since_ts = None
        if since_ts is not None:
            return jsonify(
                {
                    "events": events_after_ts(scope, scope_id, since_ts),
                    "cursor": current_cursor(),
                    "timestamp": time.time(),
                    "retention": MAX_EVENT_AGE,
                }
            )

    current = current_cursor()
    if since is None or since > current:
        # Oltre l'ultimo id scritto può capitare dopo un ripristino del DB
        # (o il seed in sviluppo): il cursore torna a terra invece di
        # aspettare che gli id lo raggiungano.
        events: List[dict] = []
        cursor = current
    else:
        events = events_since(scope, scope_id, since)
        cursor = events[-1]["id"] if events else since
    return jsonify(
        {
            "events": events,
            "cursor": cursor,
            "timestamp": time.time(),
            "retention": MAX_EVENT_AGE,
        }
    )


def _poll_login_required(view):
    """`@login_required` che risponde 401 JSON invece di mandare al login.

    Il poll lo chiama `fetch`, che segue i redirect da solo: col 302 di
    `login_required` al JavaScript arrivava il 200 della pagina di login,
    `response.ok` era vero, `response.json()` falliva e il poller riprovava
    tre secondi dopo, per sempre. In sei giorni di produzione erano 4232 poll
    e altrettante pagine di login, il 17% di tutte le richieste. Il 401 è la
    risposta su cui `static/js/polling.js` si ferma e avvisa. Le pagine
    continuano a mandare al login come prima: cambia solo il poll.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        if (
            request.method not in EXEMPT_METHODS
            and not current_app.config.get("LOGIN_DISABLED")
            and not current_user.is_authenticated
        ):
            return jsonify({"error": "unauthenticated"}), 401
        return view(*args, **kwargs)

    return wrapped


# ═══════════════════════════════════════════════════════════════════════════
# Endpoint di poll
# ═══════════════════════════════════════════════════════════════════════════


@sse_bp.route("/poll/trio/<int:trio_id>")
@_poll_login_required
def poll_trio(trio_id: int):
    return _poll_response(EventScope.TRIO, trio_id)


@sse_bp.route("/poll/gara/<int:gara_id>")
@_poll_login_required
def poll_gara(gara_id: int):
    """Le gare sono pubbliche; una prova (ADR-058) no.

    Il poll non carica la gara, quindi il filtro delle prove non lo vedeva:
    gli eventi di una prova uscivano per chiunque ne indovinasse l'id. Una
    prova che il lettore non dirige risponde 404, come la sua pagina.
    """
    from sqlalchemy import select

    from models.competition.models import Gara
    from models.prova.guard import gara_e_di_prova

    if gara_e_di_prova(gara_id):
        # Query esplicita: è lì che agisce il filtro di visibilità.
        visibile = db.session.execute(
            select(Gara.id).where(Gara.id == gara_id)
        ).scalar()
        if visibile is None:
            abort(404)
    return _poll_response(EventScope.GARA, gara_id)


@sse_bp.route("/poll/sala/<token>")
def poll_sala(token: str):
    """Il poll dello schermo in sala: pubblico, per indirizzo e non per id.

    Lo schermo lo apre chiunque abbia il link della vetrina, spesso un
    computer della sala senza nessuno collegato, quindi niente login. Si
    passa dall'indirizzo pubblico e non dall'id: una prova (ADR-058) risponde
    404 come la sua vetrina, e gli id delle gare non si enumerano. Gli eventi
    della gara dicono punteggi e turni, gli stessi che lo schermo mostra.
    """
    from models.competition.showcase_service import resolve_public_identifier

    gara = resolve_public_identifier(token)
    if gara is None:
        abort(404)
    return _poll_response(EventScope.GARA, gara.id)


@sse_bp.route("/poll/user/<int:user_id>")
@_poll_login_required
def poll_user(user_id: int):
    """Solo i propri eventi: XP, livelli, notifiche sono cose personali."""
    if current_user.id != user_id:
        abort(403)
    return _poll_response(EventScope.USER, user_id)


@sse_bp.route("/poll/individual_match/<int:match_id>")
@_poll_login_required
def poll_individual_match(match_id: int):
    """Solo chi può leggere la sfida ne riceve gli eventi.

    La stessa regola di `individual_match.match_detail` — i due giocatori e
    chi segna la partita di altri due, mai chi ne è stato escluso — più chi
    può guardare il referto TPA, la cui pagina usa questo stesso poll
    (ADR-069). Fino al 2026-11-10 rispondeva a ogni utente collegato.
    """
    from models.individual_match.match_models import IndividualMatch
    from models.tpa.services import TpaRefertoService

    match = db.session.get(IndividualMatch, match_id)
    if match is None:
        abort(404)
    della_partita = (
        match.is_player(current_user.id) or match.scorer_id == current_user.id
    ) and not match.is_hidden_from(current_user.id)
    if not (della_partita or TpaRefertoService.can_read(match, current_user)):
        abort(403)
    return _poll_response(EventScope.INDIVIDUAL_MATCH, match_id)


@sse_bp.route("/poll/match/<int:match_id>")
@_poll_login_required
def poll_match(match_id: int):
    return _poll_response(EventScope.MATCH, match_id)
