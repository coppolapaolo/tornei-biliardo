# utils/permissions.py
"""
Permission decorators for route protection.

This module centralizes all permission-related decorators used across routes.
Local imports are used intentionally to avoid circular dependencies between
utils and models packages - this is the recommended pattern for Flask applications.

Usage:
    from utils import admin_required, player_only
    # or
    from utils.permissions import admin_required, player_only

Decorator Categories:
    - Role-based: admin_required, director_required, player_only
    - Entity ownership: inscription_owner_required, challenge_attempt_player_required
    - Match participation: match_player_required, trio_player_required
    - Management: campionato_manager_required, gara_manager_required,
      venue_manager_required, venue_editor_required
"""

from functools import wraps
from typing import Any, Callable

from flask import abort, flash, redirect, url_for, request
from flask_login import current_user

from models.base import db
from models.user.permissions import RoleRequirement

# --------------------------------------------------------------------------
# Role-based decorators (delegate to RoleRequirement)
# --------------------------------------------------------------------------


def admin_required(f):
    """Permette l'accesso solo ad admin."""
    return RoleRequirement.admin_required(f)


def director_required(f):
    """Permette l'accesso solo a direttori."""
    return RoleRequirement.director_required(f)


def director_or_admin_required(f):
    """Permette l'accesso a direttore o admin."""
    return RoleRequirement.director_or_admin_required(f)


def campionato_manager_required(campionato_id_getter):
    """Permette l'accesso a chi gestisce il campionato indicato."""
    return RoleRequirement.campionato_manager_required(campionato_id_getter)


# --------------------------------------------------------------------------
# Entity management decorators
# --------------------------------------------------------------------------


def gara_manager_required(fn):
    """Permette l'accesso solo a chi può gestire la gara specificata.

    Delegates to puo_gestire_gara(), which handles
    both standalone garas and campionato garas.
    """

    @wraps(fn)
    def wrapper(*args, **kwargs):
        from models.competition.direzione import puo_gestire_gara

        gara_id = kwargs.get("gara_id") or (
            request.view_args.get("gara_id") if request.view_args else None
        )
        if not puo_gestire_gara(current_user, gara_id):
            abort(403)
        return fn(*args, **kwargs)

    return wrapper


def match_manager_required(f):
    """Permette l'inserimento dei risultati match solo a chi gestisce il match."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        match_id = kwargs.get("match_id")
        if match_id is None:
            abort(400)  # Bad request if match_id is missing
        from models.match.permessi import puo_gestire_punteggio

        if not puo_gestire_punteggio(current_user, match_id):
            abort(403)
        return f(*args, **kwargs)

    return decorated_function


def _venue_required(puo: Callable[[Any, int], bool]):
    """Il decoratore delle pagine di una sala: passa chi ``puo`` ammette."""

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login"))

            venue_id = kwargs.get("venue_id")
            if venue_id is None:
                abort(400)  # Bad request if venue_id is missing

            if not puo(current_user, venue_id):
                abort(403)

            return f(*args, **kwargs)

        return decorated_function

    return decorator


#: Permette l'accesso solo a chi gestisce la venue specificata.
venue_manager_required = _venue_required(lambda u, vid: u.can_manage_venue(vid))

#: Come sopra, più chi ha aggiunto la sala finché non ha un gestore (ADR-101).
venue_editor_required = _venue_required(lambda u, vid: u.can_edit_venue(vid))


def examiner_required(f):
    """Permette l'accesso solo a chi ha il grant esaminatore attivo (ADR-041).

    Ruolo ortogonale: guarda ``role_grant``, non ``user.role``. Admin passa,
    come per ``is_venue_manager``.

    Chi non è autenticato passa dal login, non da un 403: non ha *ancora* il
    ruolo, non gli è stato *negato*. Il controllo sta qui e non è delegato a un
    ``@login_required`` sopra, così il decoratore regge da solo se un domani
    qualcuno lo applica senza — stessa scelta di ``feature_required`` e
    ``venue_manager_required``.
    """

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        if not getattr(current_user, "is_examiner", False):
            abort(403)
        return f(*args, **kwargs)

    return decorated_function


# --------------------------------------------------------------------------
# Gamification progression (layer L2 di ADR-031)
# --------------------------------------------------------------------------


def feature_required(feature_code: str):
    """Richiede che la feature di gamification sia sbloccata per l'utente.

    Fino a qui ``can_access`` era chiamata **solo nei template**: la voce di
    menu spariva, ma una POST diretta all'endpoint passava lo stesso
    (``player.request_director`` ne è l'esempio storico). Questo decoratore
    porta lo stesso controllo lato server.

    Delega a ``User.can_access``, quindi rispetta già i due bypass previsti:
    ``gamification_override`` (la via di debug, US-D1) e admin.

    ⚠️ ``UnlockEngine`` è **fail-open** sui codici feature non ancora seminati:
    se la migration di seed non è girata, questo decoratore non blocca nessuno.
    Non è una difesa di sicurezza — quella è ADR-028 (endpoint non listato in
    ``ENDPOINT_ROLES`` = admin-only in produzione). Serve a non far accedere
    per URL a una funzione che l'utente non ha ancora sbloccato.
    """

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login"))
            if not current_user.can_access(feature_code):
                abort(403)
            return f(*args, **kwargs)

        return decorated_function

    return decorator


def rack_manager_required(f):
    """Richiede che l'utente possa gestire la gara collegata al rack.

    Delegates to puo_gestire_gara(), which handles
    both standalone garas and campionato garas.
    """

    @wraps(f)
    def decorated_function(*args, **kwargs):
        from models import Rack  # Local import to avoid circular dependency
        from models.competition.direzione import puo_gestire_gara

        rack_id = kwargs.get("rack_id")
        rack = db.get_or_404(Rack, rack_id)
        gara_id = rack.match.gara_id

        if not puo_gestire_gara(current_user, gara_id):
            abort(403)
        return f(*args, **kwargs)

    return decorated_function


def trio_manager_required(f):
    """Accesso a admin / direttore per trio.

    Supports both standalone garas and campionato garas by using
    puo_gestire_gara, which handles both cases.
    """

    @wraps(f)
    def decorated_function(*args, **kwargs):
        from models import TrioMatch  # Local import to avoid circular dependency
        from models.competition.direzione import puo_gestire_gara

        trio_id = kwargs.get("trio_id")
        trio = db.get_or_404(TrioMatch, trio_id)
        gara_id = trio.match.gara_id

        # Use gara-level permission check which handles both standalone and
        # campionato garas
        if not puo_gestire_gara(current_user, gara_id):
            abort(403)

        return f(*args, **kwargs)

    return decorated_function


# --------------------------------------------------------------------------
# Player access decorators
# --------------------------------------------------------------------------


def player_only(f):
    """Blocca l'accesso admin a route dedicate ai player."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if current_user.is_authenticated and current_user.is_admin:
            flash(
                "Funzionalità riservata ai giocatori. "
                "Utilizzare la dashboard amministratore.",
                "warning",
            )
            return redirect(url_for("dashboard.dashboard"))
        return f(*args, **kwargs)

    return decorated_function


def player_required(f):
    """Permette l'accesso solo a giocatori iscritti alla gara specificata."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        from models import Inscription  # Local import to avoid circular dependency

        gara_id = kwargs.get("gara_id")
        if not gara_id:
            abort(400)  # Bad request if gara_id is missing

        # Check if user is enrolled in this gara
        inscription = Inscription.query.filter_by(
            user_id=current_user.id, gara_id=gara_id
        ).first()

        if not inscription:
            flash("Non sei iscritto a questa gara.", "error")
            return redirect(url_for("dashboard.dashboard"))

        return f(*args, **kwargs)

    return decorated_function


def match_player_required(f):
    """Permette l'accesso solo ai giocatori della partita specificata."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        from models import Match  # Local import to avoid circular dependency

        match_id = kwargs.get("match_id")
        if not match_id:
            abort(400)  # Bad request if match_id is missing

        # Check if user is a player in this match
        match = db.session.get(Match, match_id)
        if not match:
            abort(404)

        if current_user.id not in [match.player1_id, match.player2_id]:
            flash("Non sei un giocatore di questa partita.", "error")
            return redirect(url_for("dashboard.dashboard"))

        return f(*args, **kwargs)

    return decorated_function


def trio_player_required(f):
    """Permette l'accesso solo ai giocatori di un match trio (tramite match_id)."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        from models import Match  # Local import to avoid circular dependency

        match_id = kwargs.get("match_id")
        if not match_id:
            abort(400)  # Bad request if match_id is missing

        # Get the match and check it's a trio
        match = db.session.get(Match, match_id)
        if not match:
            abort(404)

        if not match.is_trio or not match.trio_match:
            abort(400)  # Not a trio match

        # Check if user is one of the 3 players in the trio
        trio = match.trio_match
        if current_user.id not in [trio.player1_id, trio.player2_id, trio.player3_id]:
            flash("Non sei un giocatore di questa partita trio.", "error")
            return redirect(url_for("dashboard.dashboard"))

        return f(*args, **kwargs)

    return decorated_function


def inscription_owner_required(f):
    """Permette l'accesso solo al proprietario dell'iscrizione specificata."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        from models import Inscription  # Local import to avoid circular dependency

        inscription_id = kwargs.get("inscription_id")
        if not inscription_id:
            abort(400)  # Bad request if inscription_id is missing

        # Check if user is the owner of this inscription
        inscription = db.session.get(Inscription, inscription_id)
        if not inscription:
            abort(404)

        if current_user.id != inscription.user_id:
            flash("Non sei il proprietario di questa iscrizione.", "error")
            return redirect(url_for("dashboard.dashboard"))

        return f(*args, **kwargs)

    return decorated_function


def challenge_player_required(f):
    """Permette l'accesso solo ai giocatori della sfida specificata."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        from models import Challenge  # Local import to avoid circular dependency

        challenge_id = kwargs.get("challenge_id")
        if not challenge_id:
            abort(400)  # Bad request if challenge_id is missing

        # Check if user has access to this challenge
        challenge = db.session.get(Challenge, challenge_id)
        if not challenge:
            abort(404)

        # For now, allow all authenticated players to access challenges
        # This could be extended to check if the user is enrolled in a gara
        # that uses this challenge
        return f(*args, **kwargs)

    return decorated_function


def challenge_attempt_player_required(f):
    """Permette l'accesso solo al proprietario del tentativo di sfida specificato."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        from models import ChallengeAttempt  # Local import to avoid circular dependency

        attempt_id = kwargs.get("attempt_id")
        if not attempt_id:
            abort(400)  # Bad request if attempt_id is missing

        # Check if user is the owner of this attempt
        attempt = db.session.get(ChallengeAttempt, attempt_id)
        if not attempt:
            abort(404)

        if current_user.id != attempt.user_id:
            flash("Non sei il proprietario di questo tentativo.", "error")
            return redirect(url_for("dashboard.dashboard"))

        return f(*args, **kwargs)

    return decorated_function


def individual_match_player_required(f):
    """Permette l'accesso solo ai giocatori della partita individuale specificata."""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))

        from models import IndividualMatch  # Local import to avoid circular dependency

        match_id = kwargs.get("match_id")
        if not match_id:
            abort(400)  # Bad request if match_id is missing

        # Check if user is a player in this individual match
        match = db.session.get(IndividualMatch, match_id)
        if not match:
            abort(404)

        if current_user.id not in [match.player1_id, match.player2_id]:
            flash("Non sei un giocatore di questa partita.", "error")
            return redirect(url_for("dashboard.dashboard"))

        return f(*args, **kwargs)

    return decorated_function


# --------------------------------------------------------------------------
# Permission helper class
# --------------------------------------------------------------------------


class UserPermissions:
    """Helper centralizzato per logica di interfaccia / visibilità.

    This class provides static methods for common permission checks
    used in templates and routes.
    """

    @staticmethod
    def can_inscribe_to_gara():
        """Check if current user can inscribe to garas."""
        return current_user.is_authenticated and not current_user.is_admin

    @staticmethod
    def can_view_profile():
        """Check if current user can view their profile."""
        return current_user.is_authenticated and not current_user.is_admin

    @staticmethod
    def show_admin_management():
        """Check if admin management UI should be shown."""
        return current_user.is_authenticated and current_user.is_admin

    @staticmethod
    def show_director_management():
        """Check if director management UI should be shown."""
        if not current_user.is_authenticated:
            return False

        # Check standard role
        if current_user.is_director:
            return True

        # Check gamification features that enable management UIs
        if hasattr(current_user, "can_access"):
            # If user can create championship OR manage availability, show management UI
            if current_user.can_access("create_campionato") or current_user.can_access(
                "manage_availability"
            ):
                return True

        return False

    @staticmethod
    def get_default_dashboard():
        """Get the default dashboard route for current user."""
        if current_user.is_authenticated:
            return (
                "dashboard.dashboard" if current_user.is_admin else "player.dashboard"
            )
        return "main.index"


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

__all__ = [
    # Role-based
    "admin_required",
    "director_required",
    "director_or_admin_required",
    # Entity management
    "campionato_manager_required",
    "gara_manager_required",
    "match_manager_required",
    "venue_editor_required",
    "venue_manager_required",
    "examiner_required",
    "rack_manager_required",
    "trio_manager_required",
    # Gamification progression
    "feature_required",
    # Player access
    "player_only",
    "player_required",
    "match_player_required",
    "trio_player_required",
    "inscription_owner_required",
    "challenge_player_required",
    "challenge_attempt_player_required",
    "individual_match_player_required",
    # Helper class
    "UserPermissions",
]
