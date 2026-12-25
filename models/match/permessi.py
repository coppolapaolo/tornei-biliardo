"""Chi può gestire il punteggio di una partita."""

from __future__ import annotations

from typing import Any, Optional

from models.base import db
from models.competition.direzione import puo_gestire_gara

from .models import Match


def puo_gestire_punteggio(user: Any, match_id: Optional[int]) -> bool:
    """Chi può usare gli strumenti di *gestione* del punteggio.

    Guardia delle route `/admin/match/<id>/…` (`match_manager_required`):
    segnare un rack, imporre un risultato, validare, resettare, cambiare
    orari e tavolo. Sono azioni che valgono da subito e per tutti, senza
    chiedere niente a nessuno.

    **Chi gioca non passa di qui.** Ha il suo percorso
    (`/player/match/<id>/racks/add` + `/confirm`), dove il risultato si
    chiude con la firma di entrambi — ed è la firma dell'avversario a
    renderlo un risultato invece che un'affermazione. Lasciare aperta anche
    la porta di servizio significava che un giocatore poteva chiudere la
    partita col punteggio che preferiva: i rack inseriti da lì valgono
    `validated_by_admin=True`. Nessuna schermata glielo proponeva (il
    template sceglie il flusso player, issue #66), ma l'URL era raggiungibile
    a mano.

    Un direttore che gioca nella gara che dirige mantiene l'accesso dal ramo
    `is_director`: è il suo ruolo sulla gara a darglielo, non l'essere in
    campo. L'unico non direttore che passa è il giocatore sulla **sua**
    prova (ADR-089): nella prova i giocatori sono fittizi, e la firma
    dell'avversario non c'è da chiedere a nessuno.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    match = db.session.get(Match, match_id) if match_id is not None else None
    if match is None:
        return False
    if user.is_admin:
        return True
    if user.is_director:
        return puo_gestire_gara(user, match.gara_id)

    # La prova del giocatore (ADR-089, 2026-12-20): crearla non fa direttori,
    # ma chi l'ha creata ne segna i punteggi. Solo la prova: in una gara vera
    # chi la dirige ha sempre il ruolo.
    gara = match.gara
    return gara is not None and gara.is_prova and gara.director_id == user.id
