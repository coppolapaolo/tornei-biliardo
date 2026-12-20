"""Chiunque organizza una gara singola (ADR-089).

Il ruolo di direttore lo prende da sé, nel momento in cui crea la sua prima
gara **vera** (una prova non lo dà): è la strada che tocca meno invarianti,
perché tutta l'app — la pagina del direttore, gli strumenti del punteggio, le
voci dell'allowlist — chiede già ``role == director`` a chi dirige. Chi ha
solo una prova la dirige lo stesso, per la regola stretta di
`utils.feature_flags.prova_del_giocatore`. Lo stato «alla prima gara» fa il resto
(`prima_gara.py`).
"""

from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import update

from flask_babel import gettext as _

from models.base import db, utc_now
from models.competition.models import Gara
from models.exceptions import ConflictError, PermissionDeniedError, ValidationError
from models.transaction.manager import transactional
from models.user.models import User
from models.user.permissions import PermissionChecker
from models.user.role_enum import UserRole

from . import prima_gara


class GiaUnaGaraAperta(ConflictError):
    """Chi è alla prima gara ne ha già una aperta."""

    def __init__(self, gara: Gara):
        self.gara = gara
        super().__init__(
            _(
                "Hai già una gara aperta, «%(nome)s». Finché non ne porti a "
                "termine una puoi organizzarne una alla volta: concludi o "
                "annulla quella, poi crea la prossima.",
                nome=gara.display_name,
            )
        )


def verifica_capienza(max_participants: Optional[int]) -> None:
    """Solleva se una prima gara avrebbe meno posti degli iscritti che servono.

    Con 2 o 3 posti gli altri iscritti finirebbero in lista d'attesa, che non
    conta per il minimo: la gara non potrebbe partire mai. Senza limite di
    posti (None o 0) va bene.
    """
    if max_participants and max_participants < prima_gara.MINIMO_ISCRITTI_PRIMA_GARA:
        raise ValidationError(
            _(
                "È la tua prima gara: si gioca con almeno %(min)s iscritti, "
                "quindi servono almeno %(min)s posti.",
                min=prima_gara.MINIMO_ISCRITTI_PRIMA_GARA,
            )
        )


def verifica_puo_creare(
    user: User, e_prova: bool, max_participants: Optional[int] = None
) -> None:
    """Solleva se ``user`` non può creare adesso una gara singola."""
    if not PermissionChecker.can_create_standalone_gara(user):
        raise PermissionDeniedError(_("Non puoi organizzare una gara."))
    if e_prova or not prima_gara.e_alla_prima_gara(user):
        return
    aperta = prima_gara.gara_che_blocca(user)
    if aperta is not None:
        raise GiaUnaGaraAperta(aperta)
    verifica_capienza(max_participants)


def diventa_direttore(user: User) -> bool:
    """Dà il ruolo di direttore a un giocatore che organizza. True se è cambiato.

    Non tocca l'admin né chi è già direttore: per chi ha avuto il ruolo da un
    amministratore ``self_promoted_director_at`` resta vuoto, ed è così che
    `prima_gara` lo riconosce.
    """
    if user.role != UserRole.PLAYER.value:
        return False
    user.role = UserRole.DIRECTOR.value
    user.self_promoted_director_at = utc_now()
    db.session.add(user)
    return True


@transactional(domain="competition")
def crea_gara_singola(user_id: int, e_prova: bool = False, **dati: Any) -> Gara:
    """Crea la gara singola di ``user_id``, che ne diventa il direttore.

    Una gara vera dà anche il ruolo (`diventa_direttore`); una prova no.

    I controlli e il cambio di ruolo stanno nella stessa transazione della
    gara: o nascono tutti e due, o nessuno.
    """
    from models.competition.services import GaraService

    _prendi_il_lock_di_scrittura(user_id)
    user = db.session.get(User, user_id)
    if user is None:
        raise PermissionDeniedError(_("Non puoi organizzare una gara."))
    verifica_puo_creare(user, e_prova, dati.get("max_participants"))
    limitato = not e_prova and prima_gara.e_alla_prima_gara(user)
    gara = GaraService.create_gara(
        campionato_id=None, number=1, director_id=user_id, **dati
    )
    # La prova non fa direttori (decisione del committente, 2026-12-20): chi
    # ne crea una resta giocatore, e la dirige lo stesso perché è il suo
    # `director_id` — vedi `prova_del_giocatore` in `utils/feature_flags.py`.
    if not e_prova:
        diventa_direttore(user)
    if limitato:
        _ricontrolla_dopo_l_inserimento(user_id, gara)
    return gara


def _prendi_il_lock_di_scrittura(user_id: int) -> None:
    """Prima istruzione della transazione: una scrittura sulla riga dell'utente.

    Su SQLite il driver apre la transazione con un ``BEGIN`` differito, che
    prende il lock di scrittura solo alla prima scrittura (ADR-061). Scrivere
    subito — un UPDATE che non cambia niente — fa sì che due creazioni
    simultanee della stessa persona si mettano in fila: la seconda aspetta il
    commit della prima e poi legge la gara appena nata, invece di leggere
    tutte e due «nessuna gara aperta» e crearne due.
    """
    db.session.execute(
        update(User)
        .where(User.id == user_id)
        .values(updated_at=User.updated_at)
        .execution_options(synchronize_session=False)
    )


def _ricontrolla_dopo_l_inserimento(user_id: int, gara: Gara) -> None:
    """Dopo l'inserimento e prima del commit: le gare aperte sono ancora una?

    È la seconda metà della difesa contro le richieste simultanee, senza
    vincoli di schema: se nonostante il lock risultano più gare aperte di
    `GARE_APERTE_ALLA_PRIMA_GARA`, si solleva e ``@transactional`` annulla
    l'inserimento.
    """
    db.session.flush()
    aperte = prima_gara.gare_aperte_di(user_id)
    if len(aperte) > prima_gara.GARE_APERTE_ALLA_PRIMA_GARA:
        altra = next((g for g in aperte if g.id != gara.id), aperte[0])
        raise GiaUnaGaraAperta(altra)


__all__ = [
    "GiaUnaGaraAperta",
    "crea_gara_singola",
    "diventa_direttore",
    "verifica_capienza",
    "verifica_puo_creare",
]
