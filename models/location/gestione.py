"""Chi gestisce una sala, e come lo diventa (ADR-102).

Una sala senza gestore la prende chi dice di gestirla, subito. Una sala che ne
ha uno si chiede **a lui**, che può passarla o rifiutare. L'amministratore può
sempre rispondere al posto del gestore, o togliere un gestore finto: è un
rimedio, non un passaggio obbligato.

Ogni richiesta lascia una riga in `venue_manager_request`, anche quella che ha
effetto da subito: una sola per persona e per sala, che si riusa se la persona
torna a chiedere.
"""

from __future__ import annotations

from typing import Dict, List, Optional, cast

from flask_babel import gettext as _

from models.base import db, utc_now
from models.events.base import EventBus
from models.events.user_events import (
    VenueManagerRequestCreatedEvent,
    VenueManagerRequestProcessedEvent,
)
from models.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from models.location.models import BilliardHall
from models.status_enum import VenueManagerRequestStatus as Stato
from models.storia.models import SettingsChangeAction, SettingsChangeSource
from models.storia.service import StoriaModificheService
from models.transaction.manager import transactional
from models.user.models import User, VenueManagement, VenueManagerRequest

# ── chi gestisce ────────────────────────────────────────────────────────────


def gestore_di(venue_id: int) -> Optional[User]:
    incarico = _incarico(venue_id)
    return cast(User, incarico.user) if incarico else None


def gestori_per_sala() -> Dict[int, User]:
    """Il gestore di ogni sala che ne ha uno, in una query sola."""
    righe = (
        db.session.query(VenueManagement.venue_id, User)
        .join(User, User.id == VenueManagement.user_id)
        .filter(VenueManagement.is_active.is_(True))
        .all()
    )
    return {venue_id: gestore for venue_id, gestore in righe}


def _incarico(venue_id: int) -> Optional[VenueManagement]:
    return VenueManagement.query.filter_by(venue_id=venue_id, is_active=True).first()


# ── le richieste ────────────────────────────────────────────────────────────


def richieste_in_attesa(venue_id: Optional[int] = None) -> List[VenueManagerRequest]:
    """Le richieste senza risposta, di una sala o di tutte, dalla più vecchia."""
    query = VenueManagerRequest.query.filter_by(status=Stato.PENDING.value)
    if venue_id is not None:
        query = query.filter_by(venue_id=venue_id)
    return query.order_by(VenueManagerRequest.requested_at).all()


def richieste_di(user_id: int) -> List[VenueManagerRequest]:
    """Tutte le richieste di una persona, dalla più recente."""
    return (
        VenueManagerRequest.query.filter_by(user_id=user_id)
        .order_by(VenueManagerRequest.requested_at.desc())
        .all()
    )


def richiesta_in_attesa_di(
    user_id: int, venue_id: int
) -> Optional[VenueManagerRequest]:
    return VenueManagerRequest.query.filter_by(
        user_id=user_id, venue_id=venue_id, status=Stato.PENDING.value
    ).first()


@transactional(domain="location")
def chiedi_gestione(
    user_id: int, venue_id: int, motivo: Optional[str] = None
) -> VenueManagerRequest:
    """«Gestisco io questa sala».

    Senza gestore la richiesta nasce già accettata, e chi la fa gestisce la
    sala da subito. Con un gestore resta in attesa, e lui riceve un avviso.
    """
    chi = db.session.get(User, user_id)
    if chi is None:
        raise NotFoundError(_("Utente non trovato"))
    sala = db.session.get(BilliardHall, venue_id)
    if sala is None or not sala.is_active:
        raise NotFoundError(_("Sala non trovata"))

    gestore = gestore_di(venue_id)
    richiesta = VenueManagerRequest.query.filter_by(
        user_id=user_id, venue_id=venue_id
    ).first()
    if gestore is not None:
        if gestore.id == user_id:
            raise ConflictError(_("Gestisci già questa sala."))
        if richiesta is not None and richiesta.status == Stato.PENDING.value:
            raise ConflictError(_("Hai già chiesto di gestire questa sala."))

    if richiesta is None:
        richiesta = VenueManagerRequest(user_id=user_id, venue_id=venue_id)
        db.session.add(richiesta)
    richiesta.requested_at = utc_now()
    richiesta.notes = (motivo or "").strip() or None
    richiesta.admin_notes = None
    richiesta.is_contested = gestore is not None

    if gestore is None:
        _affida(sala, chi, da=chi)
        _chiudi(richiesta, Stato.APPROVED, chi)
        return richiesta

    richiesta.status = Stato.PENDING.value
    richiesta.processed_at = None
    richiesta.processed_by_id = None
    db.session.flush()
    EventBus.publish(
        VenueManagerRequestCreatedEvent(
            request_id=richiesta.id,
            user_id=user_id,
            username=chi.username,
            venue_id=venue_id,
            venue_name=sala.name,
            motivation=richiesta.notes,
            manager_id=gestore.id,
        )
    )
    return richiesta


@transactional(domain="location")
def rispondi(
    request_id: int, chi: User, accetta: bool, nota: Optional[str] = None
) -> VenueManagerRequest:
    """Il gestore passa la sala a chi l'ha chiesta, o rifiuta."""
    richiesta = _richiesta_aperta(request_id)
    if not chi.can_manage_venue(richiesta.venue_id):
        raise PermissionDeniedError(
            _("Risponde chi gestisce la sala, o un amministratore.")
        )

    richiesta.admin_notes = (nota or "").strip() or None
    _chiudi(richiesta, Stato.APPROVED if accetta else Stato.REJECTED, chi)
    if accetta:
        precedente = _affida(richiesta.venue, richiesta.user, da=chi)
        if precedente is not None and precedente.id != chi.id:
            _avvisa(precedente, richiesta.venue, "revoked", chi)
    _avvisa(
        richiesta.user,
        richiesta.venue,
        richiesta.status,
        chi,
        nota=richiesta.admin_notes,
        request_id=richiesta.id,
    )
    return richiesta


@transactional(domain="location")
def annulla_richiesta(request_id: int, chi: User) -> VenueManagerRequest:
    richiesta = _richiesta_aperta(request_id)
    if richiesta.user_id != chi.id:
        raise PermissionDeniedError(_("Puoi annullare solo le tue richieste."))
    _chiudi(richiesta, Stato.CANCELLED, chi)
    return richiesta


@transactional(domain="location")
def togli_gestore(venue_id: int, chi: User) -> User:
    """Il gestore lascia la sala, o l'amministratore gliela toglie.

    La sala torna senza gestore: la prende chi dice di gestirla.
    """
    incarico = _incarico(venue_id)
    if incarico is None:
        raise NotFoundError(_("Questa sala non ha un gestore."))
    if not chi.can_manage_venue(venue_id):
        raise PermissionDeniedError(
            _("Può farlo solo chi gestisce la sala, o un amministratore.")
        )
    gestore = cast(User, incarico.user)
    _scrivi_passaggio(venue_id, prima=gestore, dopo=None, autore=chi)
    db.session.delete(incarico)
    if gestore.id != chi.id:
        _avvisa(gestore, incarico.venue, "revoked", chi)
    return gestore


def passa_gestione(da: BilliardHall, a: BilliardHall, chi: User) -> None:
    """Chi gestiva ``da`` gestisce ``a``, se ``a`` non ha già un gestore.

    Se ne ha un altro resta lui, e chi gestiva ``da`` riceve un avviso. Si
    chiama mentre ``da`` sparisce dentro ``a`` (`unione.unisci`): l'incarico
    in più se ne va con lei.
    """
    incarico = _incarico(da.id)
    if incarico is None:
        return
    gestore = cast(User, incarico.user)
    altro = gestore_di(a.id)
    if altro is None:
        _scrivi_passaggio(a.id, prima=None, dopo=gestore, autore=chi)
    elif altro.id != gestore.id:
        _avvisa(gestore, da, "revoked", chi)


@transactional(domain="location")
def libera_le_sale_di(user_id: int) -> None:
    """Chi elimina l'account non lascia sale bloccate né richieste appese."""
    VenueManagement.query.filter_by(user_id=user_id).delete(synchronize_session=False)
    VenueManagerRequest.query.filter_by(
        user_id=user_id, status=Stato.PENDING.value
    ).update({"status": Stato.CANCELLED.value}, synchronize_session=False)


def _richiesta_aperta(request_id: int) -> VenueManagerRequest:
    richiesta = db.session.get(VenueManagerRequest, request_id)
    if richiesta is None:
        raise NotFoundError(_("Richiesta non trovata"))
    if richiesta.status != Stato.PENDING.value:
        raise ConflictError(_("Questa richiesta ha già avuto risposta."))
    return richiesta


def _chiudi(richiesta: VenueManagerRequest, stato: Stato, chi: User) -> None:
    richiesta.status = stato.value
    richiesta.processed_at = utc_now()
    richiesta.processed_by_id = chi.id


def _affida(sala: BilliardHall, nuovo: User, da: User) -> Optional[User]:
    """Mette la sala in mano a ``nuovo``; torna il gestore di prima."""
    incarico = _incarico(sala.id)
    precedente = cast(User, incarico.user) if incarico else None
    _scrivi_passaggio(sala.id, prima=precedente, dopo=nuovo, autore=da)
    if incarico is None:
        incarico = VenueManagement(venue_id=sala.id)
        db.session.add(incarico)
    incarico.user_id = nuovo.id
    incarico.assigned_by_id = da.id
    incarico.assigned_at = utc_now()
    return precedente


def _scrivi_passaggio(
    venue_id: int, prima: Optional[User], dopo: Optional[User], autore: User
) -> None:
    StoriaModificheService.registra(
        cambi={"gestore": (prima.id if prima else None, dopo.id if dopo else None)},
        billiard_hall_id=venue_id,
        autore=autore,
        provenienza=SettingsChangeSource.SALA,
        azione=SettingsChangeAction.MODIFICA,
    )


def _avvisa(
    destinatario: User,
    sala: BilliardHall,
    esito: str,
    chi: User,
    nota: Optional[str] = None,
    request_id: int = 0,
) -> None:
    EventBus.publish(
        VenueManagerRequestProcessedEvent(
            request_id=request_id,
            user_id=destinatario.id,
            username=destinatario.username,
            venue_id=sala.id,
            venue_name=sala.name,
            status=esito,
            processed_by_id=chi.id,
            notes=nota,
        )
    )
