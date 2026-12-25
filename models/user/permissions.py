"""Che cosa può fare un utente, per quello che dicono il suo ruolo e le sue
assegnazioni.

Chi gestisce una **gara** o una **partita** lo sanno la gara e la partita:
`puo_gestire_gara` (`models/competition/direzione.py`) e
`puo_gestire_punteggio` (`models/match/permessi.py`), ADR-098.
"""


class PermissionChecker:
    """I permessi che non hanno bisogno di guardare una gara."""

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


# Chi scrive una route importa da qui permessi e decoratori insieme.
from .role_decorators import RoleRequirement  # noqa: E402, F401

__all__ = ["PermissionChecker", "RoleRequirement"]
