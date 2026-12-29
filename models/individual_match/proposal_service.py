"""
Module: models/individual_match/proposal_service.py
Purpose: Match proposal management service (extracted from IndividualMatchService)
Sprint 13: IndividualMatchService decomposition
"""

from __future__ import annotations

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, date, time as time_obj

from sqlalchemy.exc import IntegrityError

from ..base import db, utc_now
from ..transaction.manager import savepoint, transactional
from .models import (
    MatchProposal,
    ProposalInvitation,
    IndividualMatch,
    ProposalType,
    ProposalStatus,
    InvitationStatus,
)
from .pending_confirmation import PendingConfirmationService
from ..location.models import UserLocationAvailability

logger = logging.getLogger(__name__)


def scadenza_della_proposta(scheduled_at: datetime, ore_prima: int) -> datetime:
    """Fino a quando si può rispondere: ``ore_prima`` della sfida, 0 per sempre.

    Una sfida proposta per stasera con «24 ore prima» nascerebbe già scaduta:
    in quel caso si può rispondere fino all'ora della sfida.
    """
    if ore_prima == 0:
        return scheduled_at + timedelta(days=365)
    scadenza = scheduled_at - timedelta(hours=ore_prima)
    return scadenza if scadenza > utc_now() else scheduled_at


class ProposalService:
    """Service for match proposal creation and management."""

    @staticmethod
    @transactional(domain="individual_match")
    def create_direct_proposal(
        proposer_id: int,
        invited_user_ids: List[int],
        location: str,
        scheduled_at: datetime,
        expires_at: Optional[datetime] = None,
        discipline: Optional[str] = None,
        distance: Optional[int] = None,
        is_race_to: bool = True,
        break_rule: Optional[str] = None,
        start_rule: Optional[str] = None,
        description: Optional[str] = None,
        billiard_hall_id: Optional[int] = None,
        is_multi_set: bool = False,
        match_distance: Optional[int] = None,
        match_description: Optional[str] = None,
        notice: str = "proposal",
    ) -> MatchProposal:
        """Create a direct match proposal to specific players.

        Args:
            distance: Racks per set (or None for free format)
            is_multi_set: Whether match is multi-set
            match_distance: Number of sets to win (only for multi-set)
            notice: Il ``match_type`` dell'avviso a chi è invitato
        """
        from flask_babel import _

        from models.base import utc_now

        # Chi ha partite che aspettano la sua firma le chiude prima (2026-09-14).
        PendingConfirmationService.ensure_none_pending(proposer_id)

        # Che partita sarà: passa alla sfida all'accettazione. Si valida qui,
        # non quando la sfida nasce: chi l'ha scritta è chi può correggerla.
        from ..match.match_info_service import normalize_description

        match_description = normalize_description(match_description)

        if scheduled_at < utc_now():
            raise ValueError(_("Non è possibile programmare una sfida nel passato"))

        if expires_at is None:
            expires_at = scheduled_at - timedelta(hours=2)

        # Un invitato che non esiste si rifiuta **prima** di scrivere qualcosa.
        # Fino al 19/09/2026 l'invito nasceva lo stesso, la chiave esterna lo
        # bocciava al flush dentro la notifica, l'`except` qui sotto inghiottiva
        # l'errore e la sessione restava avvelenata: chi chiamava riceveva un
        # `PendingRollbackError` che non diceva niente di cosa fosse andato male.
        from ..exceptions import NotFoundError
        from ..user.models import User

        wanted = {uid for uid in invited_user_ids if uid != proposer_id}
        invitati = User.query.filter(User.id.in_(wanted)).all() if wanted else []
        found = {row.id for row in invitati}
        if wanted - found:
            raise NotFoundError(_("Il giocatore invitato non esiste"))
        # Un giocatore non registrato non riceve proposte (ADR-085): non ha un
        # account con cui leggerle, né con cui accettarle.
        from ..exceptions import ValidationError

        for invitato in invitati:
            if invitato.is_placeholder:
                raise ValidationError(
                    _(
                        "%(nome)s non è ancora registrato: non può ricevere "
                        "proposte di sfida. Se state giocando adesso, apri la "
                        "partita con l'avvio rapido.",
                        nome=invitato.username,
                    )
                )

        proposal = MatchProposal(
            proposer_id=proposer_id,
            proposal_type=ProposalType.DIRECT,
            billiard_hall_id=billiard_hall_id,
            location=location,
            scheduled_at=scheduled_at,
            expires_at=expires_at,
            discipline=discipline,
            distance=distance,
            is_race_to=is_race_to,
            break_rule=break_rule,
            start_rule=start_rule,
            description=description,
            match_description=match_description,
            is_multi_set=is_multi_set,
            match_distance=match_distance,
        )

        db.session.add(proposal)
        db.session.flush()

        from ..notification.factory import NotificationFactory
        from .avvisi import tratti_di

        proposer = db.session.get(User, proposer_id)

        for user_id in invited_user_ids:
            if user_id != proposer_id:
                invitation = ProposalInvitation(
                    proposal_id=proposal.id, invited_user_id=user_id
                )
                db.session.add(invitation)
                # L'invito si scrive **fuori** dal `try`: se fallisce è la
                # proposta a essere sbagliata, non la notifica.
                db.session.flush()

                try:
                    # Nome e orario grezzi: la fabbrica li compone nella lingua
                    # e nel fuso dell'invitato (ADR-062, ADR-043). Qui prima
                    # l'orario usciva in UTC, con «alle» scritto in italiano.
                    NotificationFactory.create_match_notification(
                        user_id=user_id,
                        match_type=notice,
                        player_names=[proposer.username if proposer else ""],
                        location_name=location,
                        scheduled_time=scheduled_at,
                        proposal_id=proposal.id,
                        tratti=tratti_di(proposal, user_id),
                    )
                except Exception:
                    pass  # Notification failure shouldn't block proposal creation

        return proposal

    @staticmethod
    @transactional(domain="individual_match")
    def create_open_proposal(
        proposer_id: int,
        location: str,
        scheduled_at: datetime,
        expires_at: Optional[datetime] = None,
        discipline: Optional[str] = None,
        distance: Optional[int] = None,
        is_race_to: bool = True,
        break_rule: Optional[str] = None,
        start_rule: Optional[str] = None,
        description: Optional[str] = None,
        billiard_hall_id: Optional[int] = None,
        is_multi_set: bool = False,
        match_distance: Optional[int] = None,
        match_description: Optional[str] = None,
    ) -> MatchProposal:
        """Create an open match proposal for all eligible players.

        Args:
            distance: Racks per set (or None for free format)
            is_multi_set: Whether match is multi-set
            match_distance: Number of sets to win (only for multi-set)
        """
        from flask_babel import _
        from ..user.models import User
        from ..notification.factory import NotificationFactory
        from ..notification.models import NotificationType, NotificationPriority
        from .availability_service import AvailabilityService
        from models.base import utc_now

        PendingConfirmationService.ensure_none_pending(proposer_id)

        # Che partita sarà: passa alla sfida all'accettazione. Si valida qui,
        # non quando la sfida nasce: chi l'ha scritta è chi può correggerla.
        from ..match.match_info_service import normalize_description

        match_description = normalize_description(match_description)

        if scheduled_at < utc_now():
            raise ValueError(_("Non è possibile programmare una sfida nel passato"))

        if expires_at is None:
            expires_at = scheduled_at - timedelta(hours=2)

        proposal = MatchProposal(
            proposer_id=proposer_id,
            proposal_type=ProposalType.OPEN,
            billiard_hall_id=billiard_hall_id,
            location=location,
            scheduled_at=scheduled_at,
            expires_at=expires_at,
            discipline=discipline,
            distance=distance,
            is_race_to=is_race_to,
            break_rule=break_rule,
            start_rule=start_rule,
            description=description,
            match_description=match_description,
            is_multi_set=is_multi_set,
            match_distance=match_distance,
        )

        db.session.add(proposal)
        db.session.flush()  # Get proposal.id for action_url

        # Notify eligible players about the open proposal
        try:
            proposer = db.session.get(User, proposer_id)
            proposer_name = proposer.username if proposer else _("Un giocatore")
            location_text = location or ""

            eligible_user_ids = AvailabilityService.get_open_proposal_recipients(
                proposer_id, location, billiard_hall_id
            )

            if eligible_user_ids:
                from flask_babel import lazy_gettext as _l
                from utils.lingua import data_ora_per
                from .avvisi import tratti_di

                def messaggio(destinatario: int) -> str:
                    # Nella lingua e nel fuso di chi riceve (ADR-062, ADR-043):
                    # prima l'orario usciva in UTC con «alle» in italiano.
                    # Suffisso località tradotto a parte: pybabel non estrae le
                    # chiamate _() annidate negli argomenti di un altro _().
                    loc_suffix = (
                        " " + _("a %(loc)s", loc=location_text) if location_text else ""
                    )
                    return _(
                        "%(username)s propone una sfida aperta%(location)s il %(date)s",
                        username=proposer_name,
                        location=loc_suffix,
                        date=data_ora_per(destinatario, scheduled_at),
                    )

                # Una notifica per giocatore: l'orario dipende da chi lo legge.
                for destinatario in eligible_user_ids:
                    NotificationFactory.create_bulk_notification(
                        user_ids=[destinatario],
                        notification_type=NotificationType.MATCH_OPEN_PROPOSAL,
                        title=_l("Nuova proposta di sfida"),
                        message=lambda uid=destinatario: messaggio(uid),
                        priority=NotificationPriority.NORMAL,
                        related_entities={
                            "proposal_id": proposal.id,
                            "tratti": tratti_di(proposal, destinatario),
                        },
                        action_url=f"/match/proposals/{proposal.id}",
                        action_text=_l("Visualizza"),
                        continue_on_error=True,
                    )
        except Exception:
            pass  # Notification failure shouldn't block proposal creation

        return proposal

    @staticmethod
    def create_match_proposal(
        proposer_id: int,
        title: Optional[str] = None,
        description: Optional[str] = None,
        proposed_date: Optional[date] = None,
        proposed_time: Optional[str] = None,
        location: Optional[str] = None,
        discipline: Optional[str] = None,
        distance: Optional[int] = None,
        is_race_to: bool = True,
        max_participants: Optional[int] = None,
        is_open_invitation: bool = False,
        **kwargs,
    ) -> MatchProposal:
        """Create a match proposal - unified method supporting both types."""
        # Silence unused parameter warnings (kept for API compatibility)
        _ = title, max_participants, is_open_invitation

        if proposed_date and proposed_time:
            if isinstance(proposed_time, str):
                hour, minute = map(int, proposed_time.split(":"))
                proposed_time_obj = time_obj(hour, minute)
            else:
                proposed_time_obj = proposed_time
            scheduled_at = datetime.combine(proposed_date, proposed_time_obj)
        else:
            scheduled_at = kwargs.get("scheduled_at", utc_now())

        if not location:
            location = "TBD"

        return ProposalService.create_open_proposal(
            proposer_id=proposer_id,
            location=location,
            scheduled_at=scheduled_at,
            discipline=discipline,
            distance=distance,
            is_race_to=is_race_to,
            description=description,
        )

    @staticmethod
    @transactional(domain="individual_match")
    def invite_player_to_match(
        proposal_id: int, inviter_id: int, invitee_id: int
    ) -> ProposalInvitation:
        """Create an invitation for a specific player to join a match proposal."""

        invitation = ProposalInvitation(
            proposal_id=proposal_id,
            invited_user_id=invitee_id,
            status=InvitationStatus.PENDING,
        )

        # Savepoint forces the UNIQUE violation to surface at flush time so
        # we can translate IntegrityError into a user-friendly ValueError.
        # (The outer @transactional will still roll back, which is correct —
        # we don't want a partial invitation row.)
        from flask_babel import _

        try:
            with savepoint():
                db.session.add(invitation)
                db.session.flush()
        except IntegrityError as exc:
            raise ValueError(_("Giocatore già invitato a questa proposta")) from exc

        return invitation

    @staticmethod
    @transactional(domain="individual_match")
    def respond_to_invitation(
        invitation_id: int, invitee_id: int, response: str
    ) -> bool:
        """Respond to a match invitation."""

        invitation = db.session.get(ProposalInvitation, invitation_id)
        if not invitation or invitation.invited_user_id != invitee_id:
            return False

        if response.lower() == "accepted":
            invitation.status = InvitationStatus.ACCEPTED
            ProposalService.accept_proposal(
                user_id=invitee_id, proposal_id=invitation.proposal_id
            )
        else:
            invitation.reject()
            invitation.proposal.close_if_refused_by_all()

        return True

    @staticmethod
    def get_user_proposals(
        user_id: int, include_expired: bool = True
    ) -> Dict[str, List[MatchProposal]]:
        """Get proposals organized by user relationship.

        Args:
            user_id: The user to get proposals for
            include_expired: Whether to include expired proposals in sent/received
                           (default True to show full history)

        Returns:
            Dict with keys matching template expectations:
            - sent_proposals: Proposals created by this user
            - received_proposals: Direct invitations to this user
            - open_proposals: Open proposals from others (only PENDING, not expired)
        """
        ProposalService.expire_old_proposals()

        # For sent and received: show all proposals (including expired) for history
        # User wants to see their full proposal history
        if include_expired:
            sent_proposals = (
                MatchProposal.query.filter_by(proposer_id=user_id)
                .order_by(MatchProposal.created_at.desc())
                .all()
            )

            received_proposals = (
                MatchProposal.query.join(
                    ProposalInvitation,
                    MatchProposal.id == ProposalInvitation.proposal_id,
                )
                .filter(ProposalInvitation.invited_user_id == user_id)
                .order_by(MatchProposal.created_at.desc())
                .all()
            )
        else:
            # Filter to only active proposals
            active_filter = db.or_(
                db.and_(
                    MatchProposal.status == ProposalStatus.PENDING,
                    MatchProposal.expires_at > utc_now(),
                ),
                MatchProposal.status == ProposalStatus.ACCEPTED,
                MatchProposal.status == ProposalStatus.CANCELLED,
            )

            sent_proposals = (
                MatchProposal.query.filter_by(proposer_id=user_id)
                .filter(active_filter)
                .order_by(MatchProposal.created_at.desc())
                .all()
            )

            received_proposals = (
                MatchProposal.query.join(
                    ProposalInvitation,
                    MatchProposal.id == ProposalInvitation.proposal_id,
                )
                .filter(ProposalInvitation.invited_user_id == user_id)
                .filter(active_filter)
                .order_by(MatchProposal.created_at.desc())
                .all()
            )

        # For open proposals: always show only PENDING and not expired
        # (users can't accept expired proposals)
        open_proposals = (
            MatchProposal.query.filter(
                MatchProposal.proposal_type == ProposalType.OPEN,
                MatchProposal.proposer_id != user_id,
                MatchProposal.status == ProposalStatus.PENDING,
                MatchProposal.expires_at > utc_now(),
            )
            .order_by(MatchProposal.created_at.desc())
            .all()
        )

        # Filter open proposals by the user's eligible venues/locations.
        # Eligibility (ADR-033): venues the user is available at, plus the
        # venues/locations where the user has already played.
        eligible_venue_ids = {
            av.billiard_hall_id
            for av in UserLocationAvailability.query.filter_by(
                user_id=user_id, is_available=True
            ).all()
        }

        played_matches = IndividualMatch.query.filter(
            db.or_(
                IndividualMatch.player1_id == user_id,
                IndividualMatch.player2_id == user_id,
            )
        ).all()
        eligible_locations = {m.location for m in played_matches if m.location}
        eligible_venue_ids |= {
            m.billiard_hall_id for m in played_matches if m.billiard_hall_id
        }

        if eligible_venue_ids or eligible_locations:
            open_proposals = [
                p
                for p in open_proposals
                if (p.billiard_hall_id and p.billiard_hall_id in eligible_venue_ids)
                or (p.location and p.location in eligible_locations)
            ]

        return {
            "sent_proposals": sent_proposals,
            "received_proposals": received_proposals,
            "open_proposals": open_proposals,
        }

    @staticmethod
    def get_waiting_proposals(user_id: int) -> Dict[str, List[MatchProposal]]:
        """Le proposte ancora aperte, divise per chi deve muoversi.

        ``get_user_proposals`` è l'archivio e porta ogni stato: usato nel
        riepilogo, metteva «Accetta» su proposte già accettate, rifiutate o
        scadute.

        Returns:
            - received_proposals: gli inviti a cui l'utente può ancora rispondere
            - sent_proposals: le sue proposte che aspettano una risposta
            - open_proposals: quelle aperte di altri, che può prendere
        """
        proposte = ProposalService.get_user_proposals(user_id, include_expired=False)
        return {
            "received_proposals": [
                p
                for p in proposte["received_proposals"]
                if p.can_be_accepted_by(user_id)
            ],
            "sent_proposals": [
                p for p in proposte["sent_proposals"] if p.is_waiting_for_an_answer
            ],
            "open_proposals": proposte["open_proposals"],
        }

    @staticmethod
    @transactional(domain="individual_match")
    def accept_proposal(user_id: int, proposal_id: int) -> IndividualMatch:
        """Accept a match proposal."""
        from flask_babel import _
        from ..notification.factory import NotificationFactory
        from ..notification.models import NotificationType, NotificationPriority
        from ..user.models import User

        proposal = db.session.get(MatchProposal, proposal_id)
        if proposal is None:
            raise ValueError("Proposta non trovata")

        if not proposal.can_be_accepted_by(user_id):
            raise ValueError(
                _(
                    "Questa proposta non si può più accettare: è scaduta, è stata "
                    "ritirata o hai già risposto."
                )
            )

        # Accettare è l'altro modo di entrare in una sfida: vale lo stesso
        # blocco del proporne una (2026-09-14). Copre anche l'invito accettato
        # e l'interesse accolto, che passano tutti da qui.
        PendingConfirmationService.ensure_none_pending(user_id)

        # Chi resta fuori, letto PRIMA dell'accettazione: proposal.accept()
        # porta questi inviti a REJECTED, e dopo non si distinguerebbero più
        # da quelli rifiutati dall'invitato stesso.
        discarded_ids = [
            invitation.invited_user_id
            for invitation in proposal.invitations
            if invitation.status == InvitationStatus.PENDING
            and invitation.invited_user_id != user_id
        ]

        # Savepoint forces the UNIQUE(proposal_id) violation to surface at
        # flush time so we can translate it to ValueError. Fires only if
        # another transaction accepted first (TOCTOU). Outer @transactional
        # still rolls back — correct, the partial acceptance must not persist.
        try:
            with savepoint():
                individual_match = proposal.accept(user_id)
                db.session.flush()
        except IntegrityError as exc:
            raise ValueError(_("Proposta già accettata")) from exc

        from flask_babel import lazy_gettext as _l

        location_text = proposal.location_display or ""

        def loc_suffix() -> str:
            # Tradotto nella lingua di chi riceve: si chiama dentro la notifica.
            return " " + _("a %(loc)s", loc=location_text) if location_text else ""

        # Notify proposer that their proposal was accepted
        try:
            accepter = db.session.get(User, user_id)
            accepter_name = accepter.username if accepter else None

            NotificationFactory.create_bulk_notification(
                user_ids=[proposal.proposer_id],
                notification_type=NotificationType.MATCH_ACCEPTED,
                title=_l("Proposta accettata!"),
                message=lambda: _(
                    "%(player)s ha accettato la tua proposta di sfida%(location)s",
                    player=accepter_name or _("Un giocatore"),
                    location=loc_suffix(),
                ),
                priority=NotificationPriority.HIGH,
                action_url=f"/match/matches/{individual_match.id}",
                action_text=_l("Vai alla sfida"),
            )
        except Exception:
            pass  # Notification failure shouldn't block acceptance

        # Gli altri invitati: proposal.accept() li ha messi a REJECTED, e senza
        # questo avviso la proposta sparirebbe dai loro elenchi in silenzio.
        # Solo il percorso diretto: sulle proposte aperte avvisa già
        # accept_interest_for_open_invitation, e notificare anche qui
        # significherebbe mandare due volte la stessa cosa.
        if discarded_ids and proposal.proposal_type == ProposalType.DIRECT:
            try:
                NotificationFactory.create_bulk_notification(
                    user_ids=discarded_ids,
                    notification_type=NotificationType.MATCH_DECLINED,
                    title=_l("Proposta di sfida chiusa"),
                    message=lambda: _(
                        "La proposta di sfida%(location)s è stata accettata "
                        "da un altro giocatore.",
                        location=loc_suffix(),
                    ),
                    priority=NotificationPriority.NORMAL,
                    continue_on_error=True,
                )
            except Exception:
                pass  # Notification failure shouldn't block acceptance

        return individual_match

    @staticmethod
    @transactional(domain="individual_match")
    def reject_invitation(user_id: int, proposal_id: int) -> None:
        """Reject a direct invitation."""
        invitation = ProposalInvitation.query.filter_by(
            proposal_id=proposal_id, invited_user_id=user_id
        ).first_or_404()

        invitation.reject()
        invitation.proposal.close_if_refused_by_all()

    @staticmethod
    @transactional(domain="individual_match")
    def propose_another_date(
        proposal_id: int, user_id: int, **counter_proposal: Any
    ) -> MatchProposal:
        """«Altra data»: l'invito si chiude e ne parte uno nel verso opposto.

        Le due cose riescono insieme o non riesce nessuna: un invito rifiutato
        senza la proposta che lo sostituisce sarebbe un no che chi risponde non
        ha detto. Chi aveva proposto riceve un avviso solo, quello della data
        nuova. Gli altri invitati, se ce n'erano, possono ancora accettare la
        proposta di partenza.

        ``counter_proposal`` ha i campi di :meth:`create_direct_proposal`.
        """
        from flask_babel import _
        from ..exceptions import ConflictError, NotFoundError

        proposal = db.session.get(MatchProposal, proposal_id)
        if proposal is None:
            raise NotFoundError(_("Proposta non trovata"))
        invitation = proposal.get_invitation_for_user(user_id)
        if invitation is None or not proposal.can_be_accepted_by(user_id):
            raise ConflictError(_("A questo invito non si può più rispondere."))

        invitation.reject()
        proposal.close_if_refused_by_all()
        return ProposalService.create_direct_proposal(
            proposer_id=user_id,
            invited_user_ids=[proposal.proposer_id],
            notice="another_date",
            **counter_proposal,
        )

    @staticmethod
    @transactional(domain="individual_match")
    def cancel_proposal(user_id: int, proposal_id: int) -> None:
        """Cancel a match proposal."""
        from flask_babel import _

        proposal = db.session.get(MatchProposal, proposal_id)
        if proposal is None:
            raise ValueError("Proposta non trovata")

        if proposal.proposer_id != user_id:
            raise ValueError(_("La proposta la annulla solo chi l'ha fatta."))

        if proposal.status != ProposalStatus.PENDING:
            raise ValueError(
                _("Questa proposta è già chiusa: non c'è più niente da annullare.")
            )

        proposal.cancel()

    @staticmethod
    @transactional(domain="individual_match")
    def delete_proposal(user_id: int, proposal_id: int) -> None:
        """Cancella davvero la proposta: la riga sparisce.

        Diversa da `cancel_proposal`, che la lascia dov'è cambiandole stato.
        Le due servono a due cose diverse e vanno tenute distinte: annullare
        dice «non si gioca più» e resta scritto — la persona invitata, che ha
        ricevuto la notifica, deve poter capire cos'è successo. Cancellare dice
        «questa non doveva esistere», e vale per la proposta aperta per sbaglio,
        o rimasta lì a ingombrare l'elenco per mesi.

        Non si cancella una proposta da cui è nata una partita ancora viva: la
        partita è il fatto, la proposta è solo il modo in cui ci si è arrivati,
        e toglierle il presupposto sotto lascerebbe una FK appesa. Se la
        partita è stata a sua volta annullata, allora non resta niente da
        proteggere e la proposta se ne va con lei.
        """
        from flask_babel import _
        from ..exceptions import ConflictError, NotFoundError, PermissionDeniedError
        from ..notification.models import Notification
        from ..status_enum import MatchStatus

        proposal = db.session.get(MatchProposal, proposal_id)
        if proposal is None:
            raise NotFoundError(_("Proposta non trovata"))

        if proposal.proposer_id != user_id:
            raise PermissionDeniedError(_("La proposta la cancella chi l'ha fatta."))

        match = proposal.individual_match
        if match is not None:
            stato = (
                match.status.value if hasattr(match.status, "value") else match.status
            )
            if stato != MatchStatus.CANCELLED.value:
                raise ConflictError(
                    _(
                        "Da questa proposta è nata una partita: "
                        "per farla sparire annulla prima quella."
                    )
                )
            # La partita annullata resta, ma smette di puntare a una riga che
            # non esisterà più: la FK non ha `ondelete`, quindi il distacco va
            # fatto qui e non lasciato al database.
            match.proposal_id = None

        # Le notifiche già spedite puntano a `/match/proposals/<id>`: senza la
        # riga, quel link è un 404 nella posta di qualcun altro.
        Notification.query.filter_by(
            action_url=f"/match/proposals/{proposal.id}"
        ).delete(synchronize_session=False)

        # Gli inviti se ne vanno da soli: `cascade="all, delete-orphan"`.
        db.session.delete(proposal)

    @staticmethod
    def expire_old_proposals() -> int:
        """Expire proposals that have passed their expiration time.

        Prima si legge: la chiamano il pannello e le pagine delle sfide a ogni
        apertura, e quasi sempre non c'è niente da far scadere. Una pagina che
        non scrive non deve occupare la scrittura del database.
        """
        if ProposalService._overdue_proposals().first() is None:
            return 0
        return ProposalService._expire_overdue_proposals()

    @staticmethod
    def _overdue_proposals():
        """La query delle proposte in attesa con la scadenza alle spalle."""
        return MatchProposal.query.filter(
            MatchProposal.status == ProposalStatus.PENDING,
            MatchProposal.expires_at <= utc_now(),
        )

    @staticmethod
    @transactional(domain="individual_match")
    def _expire_overdue_proposals() -> int:
        """Le fa scadere e avvisa chi le ha proposte."""
        from flask_babel import _
        from ..notification.factory import NotificationFactory
        from ..notification.models import NotificationType, NotificationPriority

        count = 0
        for proposal in ProposalService._overdue_proposals().all():
            proposal.expire()
            count += 1

            # Notify proposer that their proposal expired
            try:
                from flask_babel import lazy_gettext as _l

                location_text = proposal.location or ""
                NotificationFactory.create_bulk_notification(
                    user_ids=[proposal.proposer_id],
                    notification_type=NotificationType.MATCH_DECLINED,
                    title=_l("Proposta scaduta"),
                    # Composto nella lingua di chi ha proposto (ADR-062).
                    message=lambda luogo=location_text: _(
                        "La tua proposta di sfida%(location)s è scaduta "
                        "senza accettazioni.",
                        location=(" " + _("a %(loc)s", loc=luogo) if luogo else ""),
                    ),
                    priority=NotificationPriority.NORMAL,
                    action_url=f"/match/proposals/{proposal.id}",
                    action_text=_l("Visualizza"),
                    continue_on_error=True,
                )
            except Exception:
                pass  # Notification failure shouldn't block expiration

        return count

    @staticmethod
    @transactional(domain="individual_match")
    def express_interest_in_open_invitation(
        proposal_id: int, interested_player_id: int, message: Optional[str] = None
    ) -> Dict[str, Any]:
        """Express interest in an open invitation."""
        proposal = db.session.get(MatchProposal, proposal_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        if proposal.proposal_type != ProposalType.OPEN:
            raise ValueError("Can only express interest in open proposals")

        existing = ProposalInvitation.query.filter_by(
            proposal_id=proposal_id, invited_user_id=interested_player_id
        ).first()
        if existing:
            raise ValueError("Interest already expressed")

        invitation = ProposalInvitation(
            proposal_id=proposal_id, invited_user_id=interested_player_id
        )
        db.session.add(invitation)
        # flush per assegnare la PK: senza, invitation.id e' None nel return
        # (accedere a .id su un oggetto pending non scatena autoflush).
        db.session.flush()

        return {
            "success": True,
            "invitation_id": invitation.id,
            "message": "Interest expressed successfully",
        }

    @staticmethod
    @transactional(domain="individual_match")
    def accept_interest_for_open_invitation(
        proposal_id: int, proposer_id: int, accepted_player_id: int
    ) -> Dict[str, Any]:
        """Accept an interest expressed for an open invitation."""
        proposal = db.session.get(MatchProposal, proposal_id)
        if not proposal:
            raise ValueError(f"Proposal {proposal_id} not found")

        if proposal.proposer_id != proposer_id:
            raise ValueError("Only the proposer can accept interests")

        invitation = ProposalInvitation.query.filter_by(
            proposal_id=proposal_id, invited_user_id=accepted_player_id
        ).first()
        if not invitation:
            raise ValueError("No interest found for selected user")

        match = ProposalService.accept_proposal(accepted_player_id, proposal_id)

        other_invitations = (
            ProposalInvitation.query.filter_by(proposal_id=proposal_id)
            .filter(ProposalInvitation.invited_user_id != accepted_player_id)
            .all()
        )

        if other_invitations:
            from ..notification.factory import NotificationFactory
            from ..notification.models import NotificationPriority, NotificationType

            from flask_babel import lazy_gettext as _l

            # Pigri: ogni invitato legge nella sua lingua (ADR-062), compreso il
            # nome di ripiego della proposta, che prima era scritto in inglese.
            proposal_title = getattr(proposal, "title", None) or _l(
                "Proposta di sfida aperta"
            )
            invited_user_ids = [inv.invited_user_id for inv in other_invitations]

            try:
                NotificationFactory.create_bulk_notification(
                    user_ids=invited_user_ids,
                    notification_type=NotificationType.MATCH_DECLINED,
                    title=_l("Proposta di sfida conclusa"),
                    message=_l(
                        "La proposta di sfida '%(title)s' è stata accettata "
                        "da un altro giocatore.",
                        title=proposal_title,
                    ),
                    priority=NotificationPriority.NORMAL,
                    continue_on_error=True,
                )
            except Exception:
                logger.exception(
                    "Avviso di proposta conclusa non inviato agli altri "
                    "invitati della proposta %s",
                    proposal.id,
                )

        return {
            "success": True,
            "match_id": match.id,
            "message": "Interest accepted successfully",
        }

    @staticmethod
    @transactional(domain="individual_match")
    def create_individual_match_from_accepted_invitation(
        invitation_id: int,
    ) -> IndividualMatch:
        """Create individual match from an accepted invitation."""
        invitation = db.session.get(ProposalInvitation, invitation_id)
        if not invitation:
            raise ValueError(f"Invitation {invitation_id} not found")

        return ProposalService.accept_proposal(
            invitation.invited_user_id, invitation.proposal_id
        )
