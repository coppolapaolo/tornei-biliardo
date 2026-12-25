"""
Module: models/user/role_decorators.py
Purpose: Role-based route protection decorators
"""

from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user, login_required

from .permissions import PermissionChecker


class RoleRequirement:
    """
    Decorator helper classes for role-based route protection.

    Provides decorators that can be applied to Flask routes to enforce
    role requirements and permissions.
    """

    @staticmethod
    def admin_required(f):
        """Decorator for admin-only functions."""

        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated or not current_user.is_admin:
                abort(403)
            return f(*args, **kwargs)

        # Marchio leggibile a runtime: `utils.feature_flags` classifica gli
        # endpoint di amministrazione per **nome** (blueprint `admin`, oppure
        # `admin_*`), e questo attributo permette di verificare che la
        # convenzione e la realta' non divergano — vedi `test_beta_tester.py`.
        decorated_function._richiede_admin = True

        return decorated_function

    @staticmethod
    def director_required(f):
        """Decorator for director-only functions."""

        @wraps(f)
        @login_required
        def decorated_function(*args, **kwargs):
            if not current_user.is_director and not current_user.is_admin:
                flash(
                    "Accesso negato. Funzione riservata ai direttori di torneo.",
                    "warning",
                )
                return redirect(url_for("dashboard.dashboard"))
            return f(*args, **kwargs)

        return decorated_function

    @staticmethod
    def director_or_admin_required(f):
        """Decorator for director/admin functions."""

        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated or not (
                current_user.is_admin or current_user.is_director
            ):
                abort(403)
            return f(*args, **kwargs)

        # Come `_richiede_admin`: chi chiede «un giocatore può usarla?»
        # (`feature_flags.aperto_ai_giocatori`) legge il decoratore, che vince
        # sulla matrice quando i due divergono. `wraps` lo porta fino alla
        # vista registrata, anche sotto `login_required`.
        decorated_function._richiede_direttore = True
        return decorated_function

    @staticmethod
    def player_or_director_required(f):
        """
        Decorator for player/director functions (excludes admin and guest).

        Useful for functions like competition inscription where admin
        shouldn't participate as a player.
        """

        @wraps(f)
        def decorated_function(*args, **kwargs):
            if (
                not current_user.is_authenticated
                or not (current_user.is_player or current_user.is_director)
                or current_user.is_admin
            ):
                abort(403)
            return f(*args, **kwargs)

        return decorated_function

    @staticmethod
    def campionato_manager_required(campionato_id_getter):
        """Decorator for campionato management functions."""

        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                campionato_id = (
                    campionato_id_getter(**kwargs)
                    if callable(campionato_id_getter)
                    else campionato_id_getter
                )
                if (
                    campionato_id is None
                    or not isinstance(campionato_id, int)
                    or not PermissionChecker.can_manage_campionato(
                        current_user, campionato_id
                    )
                ):
                    abort(403)
                return f(*args, **kwargs)

            return decorated_function

        return decorator
