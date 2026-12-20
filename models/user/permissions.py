"""
Permission checking system for role-based access control

This module provides comprehensive permission checking functionality
for the campionato billiards application with granular control over
user actions based on roles and relationships.

Author: Refactoring Phase 1 - Task 1.3
Created: 2025-01-31
"""


class PermissionChecker:
    """
    Centralized permission checking system for role-based access control.

    This class provides static methods to check various permissions
    throughout the application, supporting Admin, Director, and Player roles
    with context-aware permissions based on relationships and ownership.
    """

    @staticmethod
    def can_manage_campionato(user, campionato_id: int) -> bool:
        """
        Check if user can manage a specific campionato.

        Args:
            user: User instance or None
            campionato_id: ID of the campionato to check

        Returns:
            bool: True if user can manage the campionato
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False

        # Admin can manage all campionati
        if user.is_admin:
            return True

        # Users with DirectorAssignment can manage assigned campionati.
        # NB: i co-direttori hanno SEMPRE role=director — lo impongono
        # GaraService/TournamentService.add_director (decisione 2026-06-10).
        try:
            from .models import DirectorAssignment
            from models.base import db

            assignment = (
                db.session.query(DirectorAssignment)
                .filter(
                    DirectorAssignment.entity_type == "campionato",
                    DirectorAssignment.entity_id == campionato_id,
                    DirectorAssignment.user_id == user.id,
                )
                .first()
            )
            return assignment is not None
        except Exception:
            # If we're outside application context or other issues, return False
            return False

    @staticmethod
    def can_manage_competition(user, competition_id: int) -> bool:
        """
        Check if user can manage a specific competition (gara).

        Args:
            user: User instance or None
            competition_id: ID of the competition to check

        Returns:
            bool: True if user can manage the competition
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False

        # Admin can manage all competitions
        if user.is_admin:
            return True

        # Users with DirectorAssignment can manage their assigned competitions.
        # NB: i co-direttori hanno SEMPRE role=director — lo impongono
        # GaraService/TournamentService.add_director (decisione 2026-06-10).
        try:
            # Import here to avoid circular imports during transition
            from models import Gara, db
            from .models import DirectorAssignment

            competition = db.session.get(Gara, competition_id)
            if competition:
                # First check direct gara-level assignment (works for both
                # standalone gare and gare within campionati)
                is_gara_director = (
                    db.session.query(DirectorAssignment)
                    .filter(
                        DirectorAssignment.entity_type == "gara",
                        DirectorAssignment.entity_id == competition_id,
                        DirectorAssignment.user_id == user.id,
                    )
                    .first()
                    is not None
                )
                if is_gara_director:
                    return True

                # For standalone gare - also check director_id field
                if not competition.campionato_id:
                    if (
                        hasattr(competition, "director_id")
                        and competition.director_id == user.id
                    ):
                        return True
                # For gare in campionati - also check campionato-level assignment
                else:
                    if PermissionChecker.can_manage_campionato(
                        user, competition.campionato_id
                    ):
                        return True
        except Exception:
            # If we're outside application context or other issues, return False
            return False

        return False

    @staticmethod
    def can_view_admin_panel(user) -> bool:
        """
        Check if user can access admin panel.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can access admin panel
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        return user.is_admin

    @staticmethod
    def can_manage_users(user) -> bool:
        """
        Check if user can manage other users.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can manage users
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        return user.is_admin

    @staticmethod
    def can_inscribe_to_competition(user, competition_id: int) -> bool:
        """
        Check if user can inscribe to a competition.

        Args:
            user: User instance or None
            competition_id: ID of the competition

        Returns:
            bool: True if user can inscribe
        """
        if not user or not user.is_authenticated:
            return False

        # Admin cannot inscribe (administrative role only)
        if user.is_admin:
            return False

        # Players can always inscribe
        if user.is_player:
            return True

        # Directors cannot inscribe to competitions they manage
        if user.is_director:
            return not PermissionChecker.can_manage_competition(user, competition_id)

        return False

    @staticmethod
    def can_view_competition_management(user, competition_id: int) -> bool:
        """
        Check if user can view competition management interface.

        Args:
            user: User instance or None
            competition_id: ID of the competition

        Returns:
            bool: True if user can view management interface
        """
        return PermissionChecker.can_manage_competition(user, competition_id)

    @staticmethod
    def can_insert_match_results(user, match_id: int) -> bool:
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

        Args:
            user: User instance or None
            match_id: ID of the match

        Returns:
            bool: True if user can insert results
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False

        try:
            # Import here to avoid circular imports
            from models import Match, db

            match = db.session.get(Match, match_id)
            if not match:
                return False

            # Admin can insert any results
            if user.is_admin:
                return True

            # Director can insert results for matches in their competitions
            if user.is_director:
                return PermissionChecker.can_manage_competition(user, match.gara_id)

            # La prova del giocatore (ADR-089, 2026-12-20): crearla non fa
            # direttori, ma chi l'ha creata ne segna i punteggi. Solo la
            # prova: in una gara vera chi la dirige ha sempre il ruolo.
            gara = match.gara
            if gara is not None and gara.is_prova and gara.director_id == user.id:
                return True

        except Exception:
            # If we're outside application context or other issues, return False
            return False

        return False

    @staticmethod
    def can_create_standalone_gara(user) -> bool:
        """Chi può creare una gara singola (ADR-089).

        Niente approvazione: qualunque giocatore registrato che ha finito
        l'onboarding, oltre a direttori e amministratore. Non un giocatore
        non ancora registrato (ADR-085), che non entra nell'app. Chi è alla
        prima gara ha in più il limite di una gara aperta alla volta, che si
        controlla alla creazione (`models/organizzatore/service.py`).
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        if user.is_admin or user.is_director:
            return True
        if getattr(user, "is_placeholder", False):
            return False
        return bool(user.is_player and getattr(user, "onboarding_completed", False))

    @staticmethod
    def can_create_campionato(user) -> bool:
        """
        Check if user can create new campionati.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can create campionati
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False

        # Use ABAC system (Gamification V2)
        # This evaluates: Role (Director/Admin) OR Level (Legend) OR Metrics (Veteran)
        if hasattr(user, "can_access"):
            return user.can_access("create_campionato")

        # Fallback if method missing
        return user.is_admin or user.is_director

    @staticmethod
    def can_delete_campionato(user, campionato_id: int) -> bool:
        """
        Check if user can delete a campionato.

        Args:
            user: User instance or None
            campionato_id: ID of the campionato

        Returns:
            bool: True if user can delete campionato
        """
        if not user or not user.is_authenticated:
            return False

        # Only admin can delete campionati
        # (Directors can manage but not delete)
        return user.is_admin

    @staticmethod
    def can_modify_campionato(user, campionato_id: int) -> bool:
        """
        Check if user can modify campionato settings.

        Args:
            user: User instance or None
            campionato_id: ID of the campionato

        Returns:
            bool: True if user can modify campionato
        """
        return PermissionChecker.can_manage_campionato(user, campionato_id)

    @staticmethod
    def can_assign_directors(user) -> bool:
        """
        Check if user can assign directors to campionati.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can assign directors
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        return user.is_admin

    @staticmethod
    def can_promote_user(user) -> bool:
        """
        Check if user can promote other users to director.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can promote users
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        return user.is_admin

    @staticmethod
    def can_process_director_requests(user) -> bool:
        """
        Check if user can process director promotion requests.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can process requests
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        return user.is_admin

    @staticmethod
    def can_reset_database(user) -> bool:
        """
        Check if user can reset the database.

        Args:
            user: User instance or None

        Returns:
            bool: True if user can reset database
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return False
        return user.is_admin

    @staticmethod
    def get_campionato_management_level(user, campionato_id: int) -> str:
        """
        Get the level of management permission for a campionato.

        Args:
            user: User instance or None
            campionato_id: ID of the campionato

        Returns:
            str: Permission level ('none', 'view', 'manage', 'full')
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return "none"

        if user.is_admin:
            return "full"  # Can do everything including delete

        try:
            if user.is_director and PermissionChecker.can_manage_campionato(
                user, campionato_id
            ):
                return "manage"  # Can manage but not delete
        except Exception:
            # If there's an error checking management, default to view
            pass

        return "view"  # Can only view

    @staticmethod
    def filter_campionatos_by_permission(user, campionati, permission_level="view"):
        """
        Filter campionati based on user permissions.

        Args:
            user: User instance or None
            campionati: List of campionato objects
            permission_level: Required permission level

        Returns:
            list: Filtered campionati
        """
        if (
            not user
            or not hasattr(user, "is_authenticated")
            or not user.is_authenticated
        ):
            return [] if permission_level != "view" else campionati

        if user.is_admin:
            return campionati  # Admin sees everything

        if permission_level == "view":
            return campionati  # Everyone can view all campionati

        if permission_level == "manage" and user.is_director:
            # Directors see only their assigned campionati
            try:
                from .models import DirectorAssignment
                from models.base import db

                managed_ids = [
                    da.entity_id
                    for da in db.session.query(DirectorAssignment)
                    .filter(
                        DirectorAssignment.entity_type == "campionato",
                        DirectorAssignment.user_id == user.id,
                    )
                    .all()
                ]
                return [t for t in campionati if t.id in managed_ids]
            except Exception:
                # If there's an error with the query, return empty list
                return []

        return []

    @staticmethod
    def can_access_route(user, route_name: str, **kwargs) -> bool:
        """
        Check if user can access a specific route.

        Args:
            user: User instance or None
            route_name: Name of the route to check
            **kwargs: Additional parameters (campionato_id, competition_id, etc.)

        Returns:
            bool: True if user can access the route
        """
        if not user or not user.is_authenticated:
            return route_name in ["auth.login", "auth.register", "main.index"]

        # Route-specific permission mapping
        route_permissions = {
            # Admin-only routes
            "admin.users_list": lambda u, **kw: u.is_admin,
            "admin.reset_database": lambda u, **kw: u.is_admin,
            "admin.director_requests": lambda u, **kw: u.is_admin,
            # Campionato management routes
            "admin.campionato_detail": (
                lambda u, **kw: (
                    lambda tid: tid is not None
                    and PermissionChecker.can_manage_campionato(u, tid)
                )(kw.get("campionato_id"))
            ),
            "admin.create_campionato": (
                lambda u, **kw: PermissionChecker.can_create_campionato(u)
            ),
            "admin.edit_campionato": (
                lambda u, **kw: (
                    lambda tid: tid is not None
                    and PermissionChecker.can_modify_campionato(u, tid)
                )(kw.get("campionato_id"))
            ),
            "admin.delete_campionato": (
                lambda u, **kw: (
                    lambda tid: tid is not None
                    and PermissionChecker.can_delete_campionato(u, tid)
                )(kw.get("campionato_id"))
            ),
            # Competition management routes
            "admin.gara_detail": (
                lambda u, **kw: (
                    lambda cid: cid is not None
                    and PermissionChecker.can_manage_competition(u, cid)
                )(kw.get("gara_id"))
            ),
            "admin.create_gara": (
                lambda u, **kw: (
                    lambda tid: tid is not None
                    and PermissionChecker.can_manage_campionato(u, tid)
                )(kw.get("campionato_id"))
            ),
            "admin.edit_gara": (
                lambda u, **kw: (
                    lambda cid: cid is not None
                    and PermissionChecker.can_manage_competition(u, cid)
                )(kw.get("gara_id"))
            ),
            # Player routes (all authenticated users)
            "player.dashboard": lambda u, **kw: True,
            "player.profile": lambda u, **kw: True,
            "player.delete_account": lambda u, **kw: True,
        }

        permission_check = route_permissions.get(route_name)
        if permission_check:
            return permission_check(user, **kwargs)

        # Default: allow access if not explicitly restricted
        return True


# Re-export for backward compatibility
from .role_decorators import RoleRequirement  # noqa: E402, F401
from .permission_helpers import (  # noqa: E402
    user_can,
    get_user_permissions_summary,
)  # noqa: E402, F401

__all__ = [
    "PermissionChecker",
    "RoleRequirement",
    "user_can",
    "get_user_permissions_summary",
]
