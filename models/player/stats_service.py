"""I numeri di un giocatore: partite, tornei, classifiche e iscrizioni.

Legge gare e sfide, quindi sta qui e non in `models/user`, che non le conosce
(ADR-098).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List
from sqlalchemy.engine.row import Row
from sqlalchemy import func, literal
from models.base import db
from models.user.models import User
from models.user.role_enum import UserRole
from models.transaction.manager import read_only

if TYPE_CHECKING:
    from models.classification.models import Classification
    from models.partite.voce import MatchEntry


class PlayerStatsService:
    """Sola lettura: profilo, amministrazione e gamification chiedono da qui."""

    @staticmethod
    @read_only(domain="user")
    def get_user_stats(user_id: int) -> Dict[str, Any]:
        """Get comprehensive user match and tournament statistics.

        Args:
            user_id: ID of user to calculate statistics for

        Returns:
            Dict[str, Any]: Dictionary containing match and tournament statistics

        Raises:
            ValueError: If user not found

        Statistics Included:
            - total_matches: Gara matches and confirmed sfide (ADR-096)
            - won_matches: Count of matches won
            - lost_matches: Count of matches lost (a tie is not a loss)
            - win_percentage: Win rate as percentage (0-100)
            - inscription_count: Number of tournament registrations
        """
        # Un id assente non identifica nessuno: chiederlo al DB fa avvisare
        # SQLAlchemy («fully NULL primary key»), che la 2.1 annuncia come
        # errore futuro. Stessa risposta di un id che non esiste.
        user = db.session.get(User, user_id) if user_id is not None else None
        if not user:
            raise ValueError("User not found")

        from models.competition.models import Inscription
        from models.partite.lettura import esiti_di

        esiti = esiti_di(user_id)

        # Tournament participation statistics
        inscription_count = Inscription.query.filter_by(user_id=user_id).count()

        return {
            "total_matches": esiti.giocate,
            "won_matches": esiti.vinte,
            "lost_matches": esiti.perse,
            "win_percentage": esiti.percentuale_vittorie,
            "inscription_count": inscription_count,
        }

    @staticmethod
    @read_only(domain="user")
    def get_user_statistics(user_id: int) -> Dict[str, Any]:
        """Get detailed user statistics for player profile page.

        Returns statistics expected by _user_general_stats.html template:
        - tournaments_played: Count of distinct campionati with completed gare
        - gare_played: Count of gare user has inscriptions for
        - won_matches: Count of matches won
        - win_percentage: Win rate as percentage

        Args:
            user_id: ID of user to get statistics for

        Returns:
            Dict[str, Any]: Complete user statistics for profile display
        """
        # Get base stats
        base_stats = PlayerStatsService.get_user_stats(user_id)

        # Import additional models for extended stats
        from models.competition.models import Inscription, Gara
        from models.status_enum import GaraStatus

        # Count distinct campionati the user participated in (via completed gare)
        tournaments_played = (
            db.session.query(func.count(func.distinct(Gara.campionato_id)))
            .join(Inscription, Inscription.gara_id == Gara.id)
            .filter(
                Inscription.user_id == user_id,
                Gara.status == GaraStatus.COMPLETED.value,
            )
            .scalar()
            or 0
        )

        # Count gare where user is inscribed
        gare_played = (
            db.session.query(func.count(Inscription.id))
            .join(Gara, Gara.id == Inscription.gara_id)
            .filter(
                Inscription.user_id == user_id,
                Gara.status == GaraStatus.COMPLETED.value,
            )
            .scalar()
            or 0
        )

        return {
            **base_stats,
            "tournaments_played": tournaments_played,
            "gare_played": gare_played,
        }

    @staticmethod
    @read_only(domain="user")
    def get_users_with_stats() -> List[Row[User, int, int, Any]]:
        """Get all users with aggregated statistics in single query.

        Returns:
            List[Row]: List of rows containing User and statistics

        Row Structure:
            - User: User model instance
            - total_inscriptions: Count of tournament registrations
            - total_matches: Gara matches and confirmed sfide (ADR-096)
            - won_matches: Count of matches won

        Performance:
            - Uses subqueries to avoid cartesian product issues
            - More efficient than individual user stat queries
            - Useful for leaderboards and user listings
        """
        from models.competition.models import Inscription

        # Subquery for inscription counts per user
        inscription_subq = (
            db.session.query(
                Inscription.user_id.label("user_id"),
                func.count(Inscription.id).label("total_inscriptions"),
            )
            .group_by(Inscription.user_id)
            .subquery()
        )

        partite = PlayerStatsService._partite_per_giocatore().subquery()

        return (
            db.session.query(
                User,
                func.coalesce(inscription_subq.c.total_inscriptions, 0).label(
                    "total_inscriptions"
                ),
                func.coalesce(partite.c.giocate, 0).label("total_matches"),
                func.coalesce(partite.c.vinte, 0).label("won_matches"),
            )
            .filter(User.role != UserRole.ADMIN.value)  # Exclude special admin user
            .outerjoin(inscription_subq, inscription_subq.c.user_id == User.id)
            .outerjoin(partite, partite.c.user_id == User.id)
            .all()
        )

    @staticmethod
    def _partite_per_giocatore() -> Any:
        """Giocate e vinte di **tutti** i giocatori, in una query.

        Gli stessi numeri di `esiti_di`, un giocatore per riga (ADR-096): le
        condizioni di `certificazione.py` ricevono la colonna del giocatore al
        posto del suo id.
        """
        from models.certificazione import (
            VISTA_PREDEFINITA,
            partite_della_vista,
            sfide_della_vista,
            vincitore_dichiarato,
        )
        from models.individual_match.match_models import IndividualMatch
        from models.match.models import Match, TrioMatch

        def di_gara(giocatore: Any) -> Any:
            return db.session.query(
                literal("gara").label("tabella"),
                Match.id.label("partita_id"),
                giocatore.label("user_id"),
                Match.winner_id.label("vincitore_id"),
            ).filter(
                giocatore.isnot(None),
                Match.is_bye.is_(False),
                partite_della_vista(VISTA_PREDEFINITA, giocatore),
            )

        def di_sfida(giocatore: Any) -> Any:
            return db.session.query(
                literal("sfida"),
                IndividualMatch.id,
                giocatore,
                vincitore_dichiarato(),
            ).filter(sfide_della_vista(VISTA_PREDEFINITA, giocatore))

        # `union`, non `union_all`: due dei tre giocatori di una partita a tre
        # stanno sia su `match` sia su `trio_match`.
        giocate = (
            di_gara(Match.player1_id)
            .union(
                di_gara(Match.player2_id),
                *(
                    di_gara(posto).join(TrioMatch, TrioMatch.match_id == Match.id)
                    for posto in (
                        TrioMatch.player1_id,
                        TrioMatch.player2_id,
                        TrioMatch.player3_id,
                    )
                ),
                di_sfida(IndividualMatch.player1_id),
                di_sfida(IndividualMatch.player2_id),
            )
            .subquery()
        )
        user_id, vincitore_id = giocate.c.user_id, giocate.c.vincitore_id
        return db.session.query(
            user_id.label("user_id"),
            func.count().label("giocate"),
            func.count(db.case((vincitore_id == user_id, 1))).label("vinte"),
        ).group_by(user_id)

    @staticmethod
    @read_only(domain="user")
    def get_user_matches(user_id: int, limit: int = 10) -> List[MatchEntry]:
        """Le ultime partite giocate, di gara e sfide, dalla più recente."""
        from models.partite.lettura import partite_di

        return partite_di(user_id)[:limit]

    @staticmethod
    @read_only(domain="user")
    def get_user_classifications(user_id: int) -> List[Classification]:
        """Le classifiche di campionato, dal campionato più recente."""
        from models.campionato.models import Campionato
        from models.classification.models import Classification

        return (
            Classification.query.filter_by(user_id=user_id)
            .join(Campionato)
            .order_by(Campionato.created_at.desc())
            .all()
        )

    @staticmethod
    @read_only(domain="user")
    def get_user_detail_data(user_id: int) -> Dict[str, Any]:
        """L'utente e le sue iscrizioni, dal campionato più recente.

        Raises:
            ValueError: If user not found
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("User not found")

        from models.campionato.models import Campionato
        from models.competition.models import Gara, Inscription

        inscriptions = (
            Inscription.query.filter_by(user_id=user_id)
            .join(Gara)
            .join(Campionato)
            .order_by(Campionato.created_at.desc(), Gara.number.desc())
            .all()
        )
        return {"user": user, "inscriptions": inscriptions}
