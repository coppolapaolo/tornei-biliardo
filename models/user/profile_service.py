# models/user/profile_service.py
"""UserProfileService - User CRUD and authentication management.

This service extracts user profile management responsibilities from UserService
following Task 1.3 decomposition patterns.
"""

from typing import Optional, List, Dict, Any
from models.base import db
from models.exceptions import PermissionDeniedError, ValidationError
from models.user.models import PASSWORD_DA_RISCATTARE, User
from models.user.role_enum import UserRole
from models.transaction.manager import transactional, read_only
from models.user.tokens import UserToken
from models.shared.email_service import EmailService
from flask import current_app

from utils.indirizzo_pubblico import indirizzo_per_le_email
from flask_babel import gettext as _


class EmailGiaRegistrata(ValueError):
    """L'indirizzo di una registrazione appartiene già a qualcuno.

    È un `ValueError` come prima, per chi crea utenti da script o da test; la
    registrazione pubblica la cattura a parte e **non** lo dice a chi si sta
    registrando (`AttivazioneService.avvisa_registrazione_con_email_nota`).
    """


class UserProfileService:
    """Service for user profile management and authentication.

    **Responsibilities:**
    - User CRUD operations (create, read, update, delete)
    - User authentication and password management
    - User lookup and retrieval operations
    - Profile data management and validation

    **Transaction Management:**
    - Uses @transactional(domain="user") for state changes
    - Uses @read_only for query operations
    - Ensures atomicity of profile operations

    **Integration:**
    - Core foundation service for other user domain services
    - Provides authentication primitives for authorization
    - Supports user profile management workflows
    """

    # ---------------------------------------------------- non registrati

    @staticmethod
    def can_create_placeholder(user: Any) -> bool:
        """Chi può creare un giocatore non ancora registrato (ADR-085).

        I direttori — che iscrivono alla gara chi è in sala senza account — e
        gli istruttori, che segnano la partita di altri due. L'admin è un
        direttore anche qui: ``is_director`` non lo dice, quindi si scrive.
        """
        if user is None or getattr(user, "is_placeholder", False):
            return False
        return bool(user.is_admin or user.is_director or user.is_instructor)

    @staticmethod
    @transactional(domain="user")
    def create_placeholder(first_name: str, last_name: str, created_by: Any) -> User:
        """Crea un giocatore che gioca davvero ma non ha ancora un account.

        Nasce senza email e con una password che non vale niente
        (`PASSWORD_DA_RISCATTARE`): nessuno entra con lui, finché qualcuno
        non lo riscatta registrandosi. Lo username è il nome e cognome, reso
        unico; nome e cognome si salvano anche nell'anagrafica, cifrati come
        per chiunque, perché è da lì che chi si registra si riconoscerà.

        Raises:
            PermissionDeniedError: chi crea non è direttore, admin o istruttore.
            ValidationError: manca il nome o il cognome.
        """
        from models.user.username_libero import username_libero

        if not UserProfileService.can_create_placeholder(created_by):
            raise PermissionDeniedError(
                _("I giocatori non registrati li creano direttori e istruttori.")
            )
        nome = " ".join((first_name or "").split())
        cognome = " ".join((last_name or "").split())
        if not nome or not cognome:
            raise ValidationError(
                _("Scrivi nome e cognome del giocatore da aggiungere.")
            )
        if len(nome) > 100 or len(cognome) > 100:
            raise ValidationError(_("Nome e cognome sono troppo lunghi."))

        giocatore = User(
            username=username_libero(f"{nome} {cognome}"),
            email=None,
            role=UserRole.PLAYER.value,
            password_hash=PASSWORD_DA_RISCATTARE,
            is_verified=False,
            # Nessuno lo vedrà mai: chi lo riscatta fa l'onboarding del suo
            # account, non di questo.
            onboarding_completed=True,
            first_name=nome,
            last_name=cognome,
            is_placeholder=True,
            created_by_id=created_by.id,
        )
        db.session.add(giocatore)
        db.session.flush()
        return giocatore

    @staticmethod
    @transactional(domain="user")
    def create_user(
        username: str,
        email: str,
        password: str,
        role: str = "player",
        phone: Optional[str] = None,
        send_verification_email: bool = True,
    ) -> User:
        """Create new user with validation and proper transaction management.

        Args:
            username: Unique username for community identification
            email: User's email address (encrypted storage)
            password: Plain text password (will be hashed using User.set_password())
            role: User role in the community (admin, director, player)
            phone: Optional phone number (encrypted storage)

        Returns:
            User: Newly created user instance with hashed password

        Raises:
            ValueError: If validation fails, user already exists, or admin
                constraint violated

        Business Rules:
            - Only one active admin allowed in the system
            - Username must be unique (case-sensitive)
            - Email must be unique across all users
            - Password must be at least 6 characters
        """
        # Business constraint: single active administrator in the system
        if role == UserRole.ADMIN.value:
            exists_active_admin = (
                User.query.filter_by(role=UserRole.ADMIN.value)
                .filter(User.deleted_at.is_(None))
                .count()
            )
            if exists_active_admin > 0:
                raise ValueError("Esiste già un amministratore attivo.")

        # Validate role
        if role not in ["admin", "director", "player"]:
            raise ValueError(
                f"Invalid role: {role}. Must be one of: admin, director, player"
            )

        # Validate required fields
        if not username or not username.strip():
            raise ValueError("Username is required")

        # Block 'admin' variants
        if username.strip().lower() == "admin":
            raise ValueError(
                "Lo username 'admin' (e le sue varianti) è riservato al sistema."
            )

        if not email or not email.strip():
            raise ValueError("Email is required")

        if not password or len(password.strip()) < 6:
            raise ValueError("Password must be at least 6 characters")

        # Check for existing username (case sensitive)
        existing_user = User.query.filter(User.username == username.strip()).first()
        if existing_user:
            raise ValueError(f"Username '{username}' already exists")

        # L'email cifrata non si confronta in SQL: si cerca per `email_hash`
        # (issue #8). Prima si decifravano tutti gli utenti, uno per uno.
        #
        # Il messaggio non arriva mai a una pagina: la registrazione cattura
        # `EmailGiaRegistrata` e risponde come a una riuscita, per non dire a
        # chiunque quali indirizzi stanno sul sito (emendamento del 2026-10-19
        # all'ADR-086).
        if UserProfileService.get_user_by_email(email) is not None:
            raise EmailGiaRegistrata(f"Email '{email}' already exists")

        # Create new user
        user = User(
            username=username.strip(),
            email=email.strip(),
            role=role,
            phone=phone.strip() if phone else None,
        )
        user.set_password(password)

        # New users are not verified by default — even admin must verify
        # (kept consistent for predictability in the auth/recovery flow).
        user.is_verified = False

        db.session.add(user)
        db.session.flush()  # Need ID for token

        if send_verification_email:
            # Create verification token (saved in same transaction)
            token = UserToken.create_token(user.id, "verification")

            # Store data for post-commit email sending. The caller should
            # invoke send_pending_verification_email() after this returns.
            user._pending_verification_email = {
                "token": token,
                "base_url": indirizzo_per_le_email(),
            }

        return user

    @staticmethod
    def send_pending_verification_email(user: User) -> bool:
        """Send verification email for a user that was just created.

        This method should be called AFTER the transaction that created the user
        has been committed, to avoid holding database locks during email sending.

        Args:
            user: User instance with _pending_verification_email attribute set

        Returns:
            bool: True if email sent successfully, False otherwise
        """
        pending_data = getattr(user, "_pending_verification_email", None)
        if not pending_data:
            return False

        try:
            EmailService.send_verification_email(
                user, pending_data["token"], pending_data["base_url"]
            )
            # Clean up the temporary attribute
            delattr(user, "_pending_verification_email")
            return True
        except Exception:
            # Don't block if email fails, but log it
            return False

    @staticmethod
    @transactional(domain="user")
    def update_user(user_id: int, **kwargs) -> User:
        """Update user profile with validation and business rule enforcement.

        Args:
            user_id: ID of user to update
            **kwargs: Fields to update (username, email, phone)

        Returns:
            User: Updated user instance

        Raises:
            ValueError: If user not found, admin modification attempted, or
                validation fails

        Business Rules:
            - Admin users cannot be modified
            - Username uniqueness must be maintained
            - Only allowed fields can be updated
        """
        # Questi messaggi finiscono in un `flash()` (routes/player/profile.py),
        # quindi li legge l'utente: vanno tradotti come qualunque altro testo
        # d'interfaccia. Erano rimasti fuori — metà in inglese, metà in
        # italiano non marcato — perché nati come errori interni.
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError(_("Utente non trovato."))

        # Prevent modification of admin users
        if user.role == UserRole.ADMIN.value:
            raise ValueError(_("L'utente amministratore non è modificabile."))

        # Un campo obbligatorio passato vuoto è quasi sempre un form parziale,
        # non una volontà: prima veniva normalizzato a None più sotto, e
        # l'utente si ritrovava senza username (niente login) e senza email
        # (niente recupero password), in silenzio. Meglio rifiutare: chi
        # volesse davvero azzerarli passa dall'anonimizzazione, che è un'altra
        # operazione e ha le sue conseguenze.
        for campo, messaggio in (
            ("username", _("Il nome utente non può restare vuoto.")),
            ("email", _("L'indirizzo email non può restare vuoto.")),
        ):
            if campo in kwargs and not (kwargs[campo] or "").strip():
                raise ValueError(messaggio)

        # Validate username uniqueness if being updated
        if "username" in kwargs:
            new_username = kwargs["username"].strip()

            # Block 'admin' variants
            if new_username.lower() == "admin":
                raise ValueError(
                    _(
                        "Lo username «admin» (e le sue varianti) è riservato "
                        "al sistema."
                    )
                )

            existing_user = User.query.filter(
                User.username == new_username, User.id != user_id
            ).first()
            if existing_user:
                raise ValueError(
                    _("Lo username «%(nome)s» è già in uso.", nome=new_username)
                )

        # Update allowed fields, tracking whether the email actually changed
        # so we can revoke verification + queue a new verification email.
        # `squadra` è testo libero e la scrive solo il giocatore (US-1):
        # nessuna route di amministrazione passa da qui con quel campo.
        # `first_name`/`last_name`: anagrafica facoltativa, la scrive solo
        # l'interessato dal proprio profilo (issue #156).
        # `organization`: la scuola di chi insegna, dalla pagina dei ruoli
        # (ADR-069) — anche questa scritta solo dall'interessato.
        allowed_fields = [
            "username",
            "email",
            "phone",
            "home_city",
            # La città scelta dall'elenco (ADR-088): la scrive il campo città
            # del profilo insieme a `home_city`.
            "home_city_id",
            "squadra",
            "first_name",
            "last_name",
            "organization",
        ]
        email_changed = False
        for field, value in kwargs.items():
            if field in allowed_fields and hasattr(user, field):
                if isinstance(value, str):
                    new_value = value.strip() if value else None
                else:
                    new_value = value
                if field == "email":
                    current = (user.email or "").lower() if user.email else None
                    incoming = (
                        new_value.lower()
                        if isinstance(new_value, str) and new_value
                        else None
                    )
                    if current != incoming:
                        email_changed = True
                setattr(user, field, new_value)

        # Un indirizzo che è già di un altro account non si accetta: due
        # account con la stessa email si contendono il recupero password e
        # l'attivazione, e `get_user_by_email` ne troverebbe uno a caso. Prima
        # il controllo mancava del tutto. Qui scrive solo chi è collegato (o
        # l'admin), e il messaggio non dice di chi sia l'indirizzo
        # (emendamento del 2026-10-19 all'ADR-086).
        if email_changed and user.email:
            from utils.encryption import compute_email_hash

            altro = User.query.filter(
                User.email_hash == compute_email_hash(user.email),
                User.id != user.id,
            ).first()
            if altro is not None:
                raise ValueError(
                    _("Questo indirizzo email non si può usare: scrivine un altro.")
                )

        # Email change → email is no longer confirmed; queue a verification
        # email using the same pattern as create_user (sent post-commit).
        if email_changed:
            user.is_verified = False
            db.session.flush()  # ensure user.id is persisted before token FK
            token = UserToken.create_token(user.id, "verification")
            user._pending_verification_email = {
                "token": token,
                "base_url": indirizzo_per_le_email(),
            }

        return user

    @staticmethod
    @transactional(domain="user")
    def change_password(user_id: int, old_password: str, new_password: str) -> bool:
        """Change user password with validation and security checks.

        Args:
            user_id: ID of user changing password
            old_password: Current password for verification
            new_password: New password to set

        Returns:
            bool: True if password changed successfully, False if old password incorrect

        Raises:
            ValueError: If user not found, admin modification attempted, or new
                password invalid

        Security Rules:
            - Admin passwords cannot be changed through this method
            - Old password must be verified before change
            - New password must meet minimum length requirement
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("User not found")

        # Prevent admin password changes
        if user.role == UserRole.ADMIN.value:
            raise ValueError("Cannot change password for administrator user")

        # Validate old password
        if not user.check_password(old_password):
            return False

        # Validate new password
        if not new_password or len(new_password.strip()) < 6:
            raise ValueError("New password must be at least 6 characters")

        user.set_password(new_password)
        return True

    @staticmethod
    @transactional(domain="user")
    def soft_delete_user(user_id: int) -> None:
        """Soft delete user using SoftDeleteMixin functionality.

        Args:
            user_id: ID of user to soft delete

        Raises:
            ValueError: If user not found or admin deletion attempted

        Business Rules:
            - Admin users cannot be deleted
            - Uses soft delete to maintain audit trail
            - User data remains in database but marked as deleted
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("User not found")

        # Prevent admin deletion
        if user.role == UserRole.ADMIN.value:
            raise ValueError("Cannot delete administrator user")

        user.soft_delete()

    @staticmethod
    @transactional(domain="user")
    def anonymize_user(user_id: int, performed_by_id: Optional[int] = None) -> None:
        """Anonymize a user (GDPR soft delete with PII scrub).

        Unlike :meth:`soft_delete_user` (which only sets ``deleted_at``), this
        scrubs PII via :meth:`User.anonymize` (username → technical, email/phone
        → NULL, password invalidated).

        Args:
            user_id: ID of user to anonymize
            performed_by_id: ID of the admin performing the action (to block
                self-anonymization)

        Raises:
            ValueError: If user not found, admin target, or self-target
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("Utente non trovato")
        if user.role == UserRole.ADMIN.value:
            raise ValueError("Impossibile eliminare un utente amministratore")
        if performed_by_id is not None and performed_by_id == user_id:
            raise ValueError("Non puoi eliminare il tuo stesso account")
        if user.is_fittizio:
            # Non è una persona: se ne va con la sua prova, fisicamente.
            raise ValueError(
                "Un giocatore fittizio non si anonimizza: elimina la sua prova"
            )

        # Le prove di un direttore se ne vanno con lui (ADR-058), prima che
        # l'account perda il ruolo: dopo nessuno potrebbe più eliminarle.
        from models.prova.service import ProvaService

        ProvaService.elimina_prove_del_direttore(user_id)

        user.anonymize()

    @staticmethod
    @transactional(domain="user")
    def set_email_verified(user_id: int) -> User:
        """Mark a user's email as verified (manual admin action).

        Args:
            user_id: ID of user to verify

        Returns:
            User: The updated user

        Raises:
            ValueError: If user not found
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("Utente non trovato")
        user.is_verified = True
        return user

    @staticmethod
    @read_only(domain="user")
    def authenticate_user(username: str, password: str) -> Optional[User]:
        """Authenticate user credentials for login.

        Args:
            username: Username for authentication (case-insensitive)
            password: Plain text password to verify

        Returns:
            Optional[User]: User instance if authentication successful, None otherwise

        Security:
            - Uses secure password hashing verification
            - Case-insensitive username lookup
            - Returns None for invalid credentials (no detailed error info)
        """
        if not username or not password:
            return None

        user = User.query.filter(User.username == username.strip()).first()
        # Un giocatore non registrato non entra, qualunque cosa ci sia nella
        # sua colonna password (ADR-085).
        if user and not user.is_placeholder and user.check_password(password):
            return user
        return None

    @staticmethod
    @read_only(domain="user")
    def get_user_by_username(username: str) -> Optional[User]:
        """Get user by username with case-insensitive lookup.

        Args:
            username: Username to search for

        Returns:
            Optional[User]: User instance if found, None otherwise

        Search Behavior:
            - Case-insensitive matching (converts to lowercase)
            - Strips whitespace from input
            - Returns None for empty/None username
        """
        if not username:
            return None
        return User.query.filter(User.username == username.strip()).first()

    @staticmethod
    @read_only(domain="user")
    def get_user_by_email(email: str) -> Optional[User]:
        """Get user by email with encrypted field handling.

        Args:
            email: Email address to search for

        Returns:
            Optional[User]: User instance if found, None otherwise

        Implementation Notes:
            - Lookup O(1) su email_hash (HMAC deterministico), non piu' O(N)
              con decifratura di tutti gli utenti (issue #8)
            - Normalizzazione (lowercase + strip) dentro compute_email_hash
            - Returns None for empty/None email
        """
        if not email:
            return None
        from utils.encryption import compute_email_hash

        email_hash = compute_email_hash(email)
        if not email_hash:
            return None
        return User.query.filter(User.email_hash == email_hash).first()

    @staticmethod
    @read_only(domain="user")
    def get_all_users() -> List[User]:
        """Get all active users (excluding soft-deleted users).

        Returns:
            List[User]: List of all non-deleted users

        Soft Delete Handling:
            - Filters out users with deleted_at timestamp
            - Only returns currently active users
            - Maintains audit trail by keeping deleted users in database
            - Used for user listings and administrative views
        """
        return User.query.filter(User.deleted_at.is_(None)).all()

    @staticmethod
    @read_only(domain="user")
    def get_users_by_role(role: str) -> List[User]:
        """Get all active users by role.

        Args:
            role: User role to filter by ('admin', 'director', 'player')

        Returns:
            List[User]: List of active users with the specified role

        Role Filtering:
            - Filters by exact role match
            - Excludes soft-deleted users
            - Common roles: 'admin', 'director', 'player'
            - Used for role-based user management and statistics
        """
        return User.query.filter_by(role=role).filter(User.deleted_at.is_(None)).all()

    @staticmethod
    @read_only(domain="user")
    def get_user_detail_data(user_id: int) -> Dict[str, Any]:
        """Get comprehensive user data for profile display and analytics.

        Args:
            user_id: ID of user to retrieve data for

        Returns:
            Dict[str, Any]: Dictionary containing user, inscriptions, matches,
                and classifications

        Raises:
            ValueError: If user not found

        Data Structure:
            - user: User instance
            - inscriptions: Tournament registrations ordered by date
            - matches: User's matches ordered by recency
            - classifications: Tournament rankings ordered by date
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("User not found")

        # Import models needed for complex queries
        from models.competition.models import Gara, Inscription
        from models.match.models import Match
        from models.classification.models import Classification
        from models.campionato.models import Campionato

        # User's tournament inscriptions (chronologically ordered)
        inscriptions = (
            Inscription.query.filter_by(user_id=user_id)
            .join(Gara)
            .join(Campionato)
            .order_by(Campionato.created_at.desc(), Gara.number.desc())
            .all()
        )

        # User's completed matches (chronologically ordered)
        matches = (
            Match.query.filter(
                db.or_(Match.player1_id == user_id, Match.player2_id == user_id)
            )
            .join(Gara)
            .join(Campionato)
            .order_by(
                Campionato.created_at.desc(),
                Gara.number.desc(),
                Match.round_number.desc(),
            )
            .all()
        )

        # User's tournament classifications (chronologically ordered)
        classifications = (
            Classification.query.filter_by(user_id=user_id)
            .join(Campionato)
            .order_by(Campionato.created_at.desc())
            .all()
        )

        return {
            "user": user,
            "inscriptions": inscriptions,
            "matches": matches,
            "classifications": classifications,
        }

    @staticmethod
    @transactional(domain="user")
    def request_verification_email(user: User) -> bool:
        """Request a new verification email for an existing user.

        Args:
            user: User instance to send verification email to

        Returns:
            bool: True if email sent successfully, False otherwise
        """
        if user.is_verified:
            return False

        try:
            token = UserToken.create_token(user.id, "verification")
            # L'origine del link viene dalla configurazione, non dalla
            # richiesta: vedi `utils/indirizzo_pubblico.py`.
            EmailService.send_verification_email(user, token, indirizzo_per_le_email())
            return True
        except Exception:
            # Helper to log exception would be good here
            return False

    @staticmethod
    @transactional(domain="user")
    def verify_email(token_str: str) -> bool:
        """Verify user email using token.

        Args:
            token_str: Verification token string

        Returns:
            bool: True if verified successfully, False otherwise
        """
        token = UserToken.query.filter_by(
            token=token_str, token_type="verification"
        ).first()
        if not token or not token.is_valid():
            return False

        user = db.session.get(User, token.user_id)
        if not user:
            return False

        user.is_verified = True
        token.mark_as_used()
        return True

    @staticmethod
    @transactional(domain="user")
    def _prepara_reset_password(email: str) -> Optional[Any]:
        """Crea il token di reset e restituisce cosa serve per scrivere l'email.

        Sta separata dall'invio per una ragione precisa: `EmailService` fa
        partire l'invio **in un thread**, e finche' questa transazione non ha
        committato il token non esiste ancora sul database. Inviando da dentro,
        un commit fallito lascerebbe l'utente con in mano un link che non
        funzionera' mai — e un commit lento gli darebbe un link che «non vale»
        per qualche istante, senza spiegazione.

        E' lo stesso motivo per cui `create_user` non invia l'email di verifica
        da dentro la transazione ma la rimanda a `send_pending_verification_email`
        (vedi il commento li'): qui la lezione mancava.

        Returns:
            `(user_id, token, base_url)`; un `EmailDaSpedire` di attivazione
            se l'email e' di un non registrato; oppure `None` se quell'email
            non appartiene a nessuno — caso in cui non si invia niente e non
            si rivela niente.
        """
        user = UserProfileService.get_user_by_email(email)
        if not user:
            return None  # nessuna rivelazione: il chiamante risponde come sempre

        # Un non registrato con un'email vera non entrerebbe con la password
        # nuova: il login lo rifiuta (ADR-085). Il link giusto per lui è
        # l'attivazione, che lo fa diventare un account normale (emendamento
        # del 2026-10-19 all'ADR-086). Un non registrato che non si può
        # attivare — già riscattato, fittizio — non riceve niente.
        if user.is_placeholder or user.is_fittizio:
            from models.user.attivazione import AttivazioneService

            if not AttivazioneService.attivabile(user):
                return None
            return AttivazioneService.prepara_attivazione(user)

        # I link chiesti prima smettono di valere. Chiederne uno nuovo e'
        # spesso il gesto di chi teme che il primo sia finito dove non doveva
        # (email inoltrata, casella condivisa): lasciarli tutti attivi per 24
        # ore vanificherebbe proprio quel gesto.
        UserToken.query.filter_by(
            user_id=user.id, token_type="password_reset", is_used=False
        ).update({"is_used": True}, synchronize_session=False)

        token = UserToken.create_token(user.id, "password_reset")
        return user.id, token.token, indirizzo_per_le_email()

    @staticmethod
    def request_password_reset(email: str) -> bool:
        """Request password reset for user.

        Args:
            email: User email

        Returns:
            bool: True se la richiesta e' andata a buon fine — compreso il caso
                in cui quell'email non appartenga a nessuno, che deve essere
                indistinguibile dall'altro. False **solo** se l'email doveva
                partire e non e' partita.
        """
        preparazione = UserProfileService._prepara_reset_password(email)
        if preparazione is None:
            return True  # nessun utente con quell'email: nulla da inviare

        from models.user.attivazione import AttivazioneService, EmailDaSpedire

        if isinstance(preparazione, EmailDaSpedire):
            try:
                inviata = AttivazioneService.spedisci(preparazione)
            except Exception as e:
                current_app.logger.error(f"Attivazione: invio fallito ({e})")
                return False
            if not inviata:
                current_app.logger.error(
                    "Attivazione: l'email non e' partita "
                    f"(utente {preparazione.user_id}); servizio di posta "
                    "non disponibile?"
                )
            return inviata

        user_id, token, base_url = preparazione
        user = db.session.get(User, user_id)
        if user is None:  # pragma: no cover - l'abbiamo appena creato
            return False

        try:
            inviata = EmailService.send_password_reset_email(user, token, base_url)
        except Exception as e:
            current_app.logger.error(f"Reset password: invio fallito ({e})")
            return False

        if not inviata:
            # Prima questo esito veniva scartato, e chi aveva chiesto il reset
            # leggeva comunque «riceverai un link»: se la posta era rotta — o
            # non configurata affatto — il recupero password restava morto
            # senza un solo sintomo. Ora l'errore si vede nei log (GlitchTip) e
            # il chiamante lo riferisce a chi sta aspettando.
            current_app.logger.error(
                "Reset password: l'email non e' partita "
                f"(utente {user_id}); servizio di posta non disponibile?"
            )
        return inviata

    @staticmethod
    @transactional(domain="user")
    def reset_password_with_token(token_str: str, new_password: str) -> bool:
        """Reset password using token.

        Args:
            token_str: Reset token string
            new_password: New password

        Returns:
            bool: True if success, False otherwise
        """
        token = UserToken.query.filter_by(
            token=token_str, token_type="password_reset"
        ).first()
        if not token or not token.is_valid():
            return False

        user = db.session.get(User, token.user_id)
        if not user:
            return False

        if len(new_password.strip()) < 6:
            raise ValueError("Password must be at least 6 characters")

        user.set_password(new_password)
        token.mark_as_used()

        # Chi arriva qui ha letto un link recapitato a quella casella: ha
        # dimostrato di controllarla, che e' esattamente cio' che la verifica
        # dell'email accerta. Lasciarlo «non verificato» significava mostrargli
        # al login l'avviso «senza email confermata non potrai recuperare la
        # password» — proprio a chi l'aveva appena recuperata.
        user.is_verified = True

        # Gli altri link di reset ancora in giro non servono piu'.
        UserToken.query.filter(
            UserToken.user_id == user.id,
            UserToken.token_type == "password_reset",
            UserToken.is_used.is_(False),
        ).update({"is_used": True}, synchronize_session=False)

        # Le sessioni gia' aperte cadono da se': `User.get_id()` porta con se'
        # un'impronta di `password_hash`, che `set_password` ha appena
        # cambiato. Chi era dentro con la vecchia password si ritrova fuori —
        # ed e' il motivo per cui molta gente resetta la password.

        return True

    @staticmethod
    @transactional(domain="user")
    def set_password_as_admin(user_id: int, new_password: str, admin_id: int) -> bool:
        """Admin sets a new password for a user (no old password required).

        Args:
            user_id: ID of user to set password for
            new_password: New password to set
            admin_id: ID of admin performing the action (for audit logging)

        Returns:
            bool: True if password set successfully

        Raises:
            ValueError: If user not found, target is admin, or password too short
        """
        from flask import current_app

        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("Utente non trovato")

        if user.role == UserRole.ADMIN.value:
            raise ValueError(
                "Non è possibile modificare la password dell'amministratore"
            )

        if not new_password or len(new_password.strip()) < 6:
            raise ValueError("La password deve essere di almeno 6 caratteri")

        user.set_password(new_password)
        current_app.logger.info(f"Admin {admin_id} set password for user {user_id}")
        return True
