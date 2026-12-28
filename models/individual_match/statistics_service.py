"""
Module: models/individual_match/statistics_service.py
Purpose: Statistics and query service for individual matches
Sprint 13: IndividualMatchService decomposition
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional

from ..base import db
from .models import (
    MatchProposal,
    IndividualMatch,
    ProposalStatus,
)
from ..certificazione import Vista
from ..location.models import BilliardHall, UserLocationAvailability
from ..partite.lettura import avversari_di, esiti_delle_sfide_di, sfide_di
from ..status_enum import MatchStatus
from ..user.models import User


class IndividualMatchStatisticsService:
    """Service for individual match statistics and queries."""

    @staticmethod
    def get_user_matches(
        user_id: int, status_filter: Optional[MatchStatus] = None
    ) -> List[IndividualMatch]:
        """Le sfide di un giocatore, dalla più recente.

        Senza la partita di altri due **rifiutata** (2026-10-18): non conta
        per nessuno dei due e ai giocatori non si mostra più. È qui e non in
        ogni elenco perché da qui passano tutti — «Le mie sfide», la
        dashboard delle sfide, le statistiche. La vede solo chi l'ha
        segnata, che non è uno dei due giocatori.

        Senza nemmeno la sfida che ``user_id`` ha **contestato** dopo un
        riscatto: resta a chi l'ha registrata (2026-10-18, ADR-086).
        """
        query = IndividualMatch.query.filter(
            db.or_(
                IndividualMatch.player1_id == user_id,
                IndividualMatch.player2_id == user_id,
            ),
            IndividualMatch.status != MatchStatus.REJECTED,
            IndividualMatch.non_contestate_da(user_id),
        )

        if status_filter:
            if isinstance(status_filter, (list, tuple, set)):
                values = [s.value if hasattr(s, "value") else s for s in status_filter]
                query = query.filter(IndividualMatch.status.in_(values))
            else:
                target_status = (
                    status_filter.value
                    if hasattr(status_filter, "value")
                    else status_filter
                )
                query = query.filter(IndividualMatch.status == target_status)

        return query.order_by(IndividualMatch.scheduled_at.desc()).all()

    @staticmethod
    def get_admin_overview() -> Dict[str, Any]:
        """Get admin overview of all individual matches."""
        status_counts = {}
        for status in MatchStatus:
            count = IndividualMatch.query.filter_by(status=status).count()
            status_counts[status.value] = count

        recent_matches = (
            IndividualMatch.query.order_by(IndividualMatch.created_at.desc())
            .limit(10)
            .all()
        )

        proposal_counts = {}
        for status in ProposalStatus:
            count = MatchProposal.query.filter_by(status=status).count()
            proposal_counts[status.value] = count

        active_venues = (
            db.session.query(BilliardHall.name)
            .join(
                UserLocationAvailability,
                UserLocationAvailability.billiard_hall_id == BilliardHall.id,
            )
            .filter(UserLocationAvailability.is_available.is_(True))
            .distinct()
            .all()
        )

        return {
            "status_counts": status_counts,
            "recent_matches": recent_matches,
            "proposal_counts": proposal_counts,
            "active_locations": [name for (name,) in active_venues],
            "total_users_with_availability": (
                UserLocationAvailability.query.with_entities(
                    UserLocationAvailability.user_id
                )
                .distinct()
                .count()
            ),
        }

    @staticmethod
    def get_user_availability(user_id: int) -> Dict[str, Any]:
        """Get user's (venue-based) availability settings and schedule."""
        availability_records = UserLocationAvailability.query.filter_by(
            user_id=user_id
        ).all()

        by_venue: Dict[str, Any] = {}
        for record in availability_records:
            name = record.billiard_hall.name if record.billiard_hall else None
            by_venue.setdefault(name, []).append(record)

        return {
            "availability_records": availability_records,
            "by_venue": by_venue,
            "available_venues": [
                (r.billiard_hall.name if r.billiard_hall else None)
                for r in availability_records
                if r.is_available
            ],
        }

    @staticmethod
    def get_user_dashboard_data(user_id: int) -> Dict[str, Any]:
        """Get comprehensive dashboard data for user.

        Note: This method imports ProposalService to avoid circular imports.
        """
        from .proposal_service import ProposalService

        proposals = ProposalService.get_user_proposals(user_id)
        all_matches = IndividualMatchStatisticsService.get_user_matches(user_id)
        availability = IndividualMatchStatisticsService.get_user_availability(user_id)

        open_matches = [
            m
            for m in all_matches
            if m.status in [MatchStatus.SCHEDULED, MatchStatus.IN_PROGRESS]
        ]
        # Una partita che aspetta solo una firma non è «da giocare»: proporre
        # «Continua» su una sfida già finita mandava al segnapunti di una
        # partita chiusa (2026-10-17). Va in una sezione sua, con lo stato
        # «In attesa di conferma», come in dashboard e nell'elenco delle sfide.
        # La partita di altri due (ADR-084) non è mai «da giocare» per chi la
        # gioca: la segna un terzo. Finché chi segna scrive il referto sta fra
        # le partite in corso, da seguire; a referto chiuso sta fra quelle da
        # confermare, finché uno dei due ha ancora da decidere.
        awaiting_matches = [
            m
            for m in open_matches
            if (m.is_scored_by_third_party and m.is_awaiting_decisions)
            or (
                not m.is_scored_by_third_party
                and m.awaiting_confirmation_from_id is not None
            )
        ]
        active_matches = [
            m
            for m in open_matches
            if (m.is_scored_by_third_party and not m.is_declared_by_scorer)
            or (
                not m.is_scored_by_third_party
                and m.awaiting_confirmation_from_id is None
            )
        ]
        # Le partite che questo utente segna per altri due: ancora da chiudere,
        # in attesa delle decisioni dei giocatori, o rifiutate — queste le vede
        # solo lui, e aspettano che le corregga o le cancelli (2026-10-18).
        scored_matches = [
            m
            for m in IndividualMatch.query.filter(
                IndividualMatch.scorer_id == user_id,
                IndividualMatch.status.in_(
                    [
                        MatchStatus.SCHEDULED,
                        MatchStatus.IN_PROGRESS,
                        MatchStatus.REJECTED,
                    ]
                ),
            )
            .order_by(IndividualMatch.scheduled_at.desc())
            .all()
            if m.is_rejected or not m.is_declared_by_scorer or m.is_awaiting_decisions
        ]
        completed_matches = [
            m
            for m in all_matches
            if m.status
            in (MatchStatus.CLOSED_UNILATERALLY, MatchStatus.CONFIRMED_BY_BOTH)
        ]
        recent_matches = completed_matches[:5]

        return {
            "proposals": proposals,
            "matches": all_matches,
            "active_matches": active_matches,
            "awaiting_matches": awaiting_matches,
            "scored_matches": scored_matches,
            "recent_matches": recent_matches,
            "availability": availability,
            "esiti": esiti_delle_sfide_di(user_id),
        }

    @staticmethod
    def get_frequent_opponents(user_id: int, limit: int = 5) -> List[User]:
        """Gli avversari con cui si gioca più spesso una sfida.

        Sono suggerimenti, non un conto di prestazioni: valgono anche le sfide
        in attesa di una firma, come quelle contro un non registrato.
        """
        volte = Counter(
            avversario
            for voce in sfide_di(user_id, vista=Vista.TUTTE)
            for avversario in voce.opponent_ids
        )
        ordinati = [avversario for avversario, _volte in volte.most_common(limit)]
        attivi = {
            user.id: user
            for user in User.query.filter(
                User.id.in_(ordinati), User.deleted_at.is_(None)
            )
        }
        return [attivi[id_] for id_ in ordinati if id_ in attivi]

    @staticmethod
    def get_eligible_opponents(user_id: int) -> List[User]:
        """Get all unique opponents who can receive a proposal.

        Chi non è ancora registrato (ADR-085) resta fuori: a una proposta non
        saprebbe rispondere.

        Includes opponents from:
        - Individual matches (completed/validated)
        - Tournament/gara matches (completed/validated)

        Returns users ordered alphabetically by username.

        Args:
            user_id: The user to find opponents for

        Returns:
            List of registered User objects,
            ordered alphabetically by username
        """
        opponent_ids = avversari_di(user_id)

        if not opponent_ids:
            return []

        users = (
            User.query.filter(
                User.id.in_(list(opponent_ids)),
                User.deleted_at.is_(None),
            )
            .order_by(User.username)
            .all()
        )

        return [u for u in users if not u.is_placeholder]
