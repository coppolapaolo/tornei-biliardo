"""
Module: models/individual_match/quick_match_service.py
Purpose: avvio rapido di una sfida individuale fra due giocatori già in sala.

Il percorso normale (proposta → accettazione → avvio) è pensato per **fissare
un appuntamento**: chiede quando, dove e come, e aspetta che l'altro dica di
sì. Chi ha già la stecca in mano non ha niente da fissare, e alla domanda
«quando?» può solo rispondere «adesso» (issue #176).

Qui la partita nasce **già iniziata**: si sceglie l'avversario e si è al
segnapunti. Il resto si precompila dall'ultima partita giocata, o dalla sala in
cui il giocatore risulta disponibile, o da un default di sistema.

Perché si può fare senza che l'avversario accetti: per le sfide individuali
l'ELO si muove **solo** sulla validazione bilaterale
(``RatingEventHandlers.handle_individual_match_completed`` ascolta
``IndividualMatchCompletedEvent``, emesso da ``IndividualMatch`` solo dopo che
entrambi hanno confermato). Una partita aperta contro qualcuno che non ha mai
giocato resta quindi senza effetti sul rating finché quel qualcuno non la
riconosce: l'accettazione non sparisce, si sposta alla fine, dove la domanda
ha una risposta che l'avversario conosce davvero — il punteggio.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from flask_babel import gettext as _

from ..base import db, utc_now
from ..exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from ..match.break_rules import (
    DEFAULT_BREAK_RULE,
    DEFAULT_START_RULE,
    BreakRule,
    StartRule,
)
from ..status_enum import Discipline, MatchStatus
from ..transaction.manager import transactional
from .models import IndividualMatch

logger = logging.getLogger(__name__)


class QuickMatchService:
    """Avvio rapido di una sfida individuale (issue #176)."""

    #: Configurazione di ripiego quando il giocatore non ha uno storico da cui
    #: dedurre le sue abitudini. Stessi valori del modulo di proposta.
    SYSTEM_DEFAULTS: Dict[str, Any] = {
        "billiard_hall_id": None,
        "location": "",
        "discipline": Discipline.EIGHT_BALL.value,
        "match_format": "single",
        "distance": 5,
        "is_race_to": True,
        "match_distance": None,
        "break_rule": DEFAULT_BREAK_RULE.value,
        "start_rule": DEFAULT_START_RULE.value,
    }

    # ------------------------------------------------------------------
    # Precompilazioni
    # ------------------------------------------------------------------
    @staticmethod
    def get_defaults(user_id: int) -> Dict[str, Any]:
        """Come si giocherà, salvo diverso avviso.

        Nell'ordine: l'ultima sfida individuale di questo giocatore (che è
        anche l'ultima sala in cui ha giocato), poi la sala in cui risulta
        disponibile, poi i default di sistema. La sala si cerca anche quando
        l'ultima sfida c'è ma non aveva un luogo: sono due domande diverse.
        """
        defaults = dict(QuickMatchService.SYSTEM_DEFAULTS)

        last = (
            IndividualMatch.query.filter(
                db.or_(
                    IndividualMatch.player1_id == user_id,
                    IndividualMatch.player2_id == user_id,
                )
            )
            .order_by(IndividualMatch.created_at.desc())
            .first()
        )

        if last is not None:
            defaults.update(
                {
                    "billiard_hall_id": last.billiard_hall_id,
                    "location": last.location or "",
                    "discipline": last.discipline or defaults["discipline"],
                    "break_rule": last.break_rule or defaults["break_rule"],
                    "start_rule": last.start_rule or defaults["start_rule"],
                }
            )
            if last.distance is None:
                defaults["match_format"] = "free"
                defaults["distance"] = None
            elif last.is_multi_set:
                defaults["match_format"] = "multi"
                defaults["distance"] = last.distance
                defaults["match_distance"] = last.match_distance or 3
            else:
                defaults["match_format"] = "single"
                defaults["distance"] = last.distance
                defaults["is_race_to"] = bool(last.is_race_to)

        if not defaults["billiard_hall_id"] and not defaults["location"]:
            venue = QuickMatchService._available_venue(user_id)
            if venue is not None:
                defaults["billiard_hall_id"] = venue.id
                defaults["location"] = venue.name

        return defaults

    @staticmethod
    def _available_venue(user_id: int):
        """La sala in cui il giocatore si è dichiarato disponibile.

        Se ne ha più d'una vince quella dove ha giocato più di recente
        (``last_played_at``); a parità, l'ultima toccata. Restituisce la
        ``BilliardHall``, non la disponibilità: al chiamante serve il nome.
        """
        from ..location.models import BilliardHall, UserLocationAvailability

        availability = (
            UserLocationAvailability.query.filter_by(user_id=user_id, is_available=True)
            .order_by(
                UserLocationAvailability.last_played_at.desc().nullslast(),
                UserLocationAvailability.updated_at.desc(),
            )
            .first()
        )
        if availability is None:
            return None
        return db.session.get(BilliardHall, availability.billiard_hall_id)

    # ------------------------------------------------------------------
    # Avvio
    # ------------------------------------------------------------------
    @staticmethod
    def find_open_match(user_id: int, opponent_id: int) -> Optional[IndividualMatch]:
        """La sfida che questi due stanno già giocando, se c'è.

        Serve contro il doppio tocco: due partite in corso fra le stesse due
        persone non esistono al biliardo, e la seconda resterebbe lì a sporcare
        lo storico di entrambi.

        Conta solo una sfida che ``user_id`` **non ha ancora firmato**. Chi ha
        firmato ha chiuso la sua parte: la sfida aspetta l'avversario, e se
        quello non usa l'app la firma può non arrivare mai. Restituirgliela
        voleva dire non poter più segnare una partita contro di lui (richiesta
        del 2026-10-06, UC2 di ``docs/usecases/sfide-e-certificazione.md``).
        L'avversario che deve firmare invece la ritrova, ed è giusto: è proprio
        quella da chiudere.
        """
        return (
            IndividualMatch.query.filter(
                IndividualMatch.status == MatchStatus.IN_PROGRESS,
                # Quella segnata da un terzo non è la «loro» partita in corso:
                # l'avvio rapido non deve riportarli lì (ADR-084).
                IndividualMatch.scorer_id.is_(None),
                db.or_(
                    db.and_(
                        IndividualMatch.player1_id == user_id,
                        IndividualMatch.player2_id == opponent_id,
                        IndividualMatch.player1_confirmed.is_(False),
                    ),
                    db.and_(
                        IndividualMatch.player1_id == opponent_id,
                        IndividualMatch.player2_id == user_id,
                        IndividualMatch.player2_confirmed.is_(False),
                    ),
                ),
            )
            .order_by(IndividualMatch.created_at.desc())
            .first()
        )

    # ------------------------------------------------------------------
    # Chi si può sfidare (ADR-085, emendamento del 2026-10-18)
    # ------------------------------------------------------------------
    @staticmethod
    def can_be_opponent(user: Any) -> bool:
        """Se ``user`` si può scegliere come avversario dell'avvio rapido.

        Chiunque giochi: ogni giocatore registrato, e i giocatori non
        registrati (ADR-085). Non l'admin, che non gioca, né i giocatori
        fittizi delle competizioni di prova.

        Chi viene
        scelto conferma o rifiuta il risultato come ogni avversario.
        """
        if user is None or getattr(user, "deleted_at", None) is not None:
            return False
        if getattr(user, "is_fittizio", False) or getattr(user, "is_admin", False):
            return False
        return True

    @staticmethod
    def can_create_opponent(user: Any) -> bool:
        """Se ``user`` può creare dall'avvio rapido un avversario non registrato.

        Il permesso dell'ADR-085 (`can_create_placeholder`: direttori e
        istruttori), **senza l'admin**: l'admin non gioca, e qui il giocatore
        nasce per giocare contro chi lo crea. Chi non può crearlo può comunque
        sceglierne uno già esistente (`can_be_opponent`).
        """
        from ..user.profile_service import UserProfileService

        if user is None or getattr(user, "is_admin", False):
            return False
        return UserProfileService.can_create_placeholder(user)

    @staticmethod
    def _avversario(user_id: int, opponent: Any):
        """L'avversario scelto: un id, o un ``NuovoGiocatore`` da creare."""
        from ..user.models import User
        from .scored_match_service import NuovoGiocatore

        if isinstance(opponent, NuovoGiocatore):
            creatore = db.session.get(User, user_id)
            if not QuickMatchService.can_create_opponent(creatore):
                raise PermissionDeniedError(
                    _(
                        "Un giocatore non registrato lo aggiungono direttori e "
                        "istruttori: cercalo fra i giocatori, se c'è già."
                    )
                )
            from ..user.profile_service import UserProfileService

            return UserProfileService.create_placeholder(
                opponent.first_name, opponent.last_name, creatore
            )

        if opponent == user_id:
            raise ValidationError(_("Non puoi giocare contro te stesso."))
        avversario = db.session.get(User, opponent)
        if avversario is None or avversario.deleted_at is not None:
            raise NotFoundError(_("Giocatore non trovato."))

        # Stesso filtro dell'elenco avversari e della ricerca giocatori.
        if not QuickMatchService.can_be_opponent(avversario):
            raise ConflictError(
                _(
                    "%(name)s non si può scegliere come avversario.",
                    name=avversario.username,
                )
            )
        return avversario

    @staticmethod
    @transactional(domain="individual_match")
    def start(
        user_id: int,
        opponent_id: Any,
        config: Optional[Dict[str, Any]] = None,
    ) -> IndividualMatch:
        """Crea una sfida **già in corso** fra i due giocatori.

        ``config`` accetta le stesse chiavi di :meth:`get_defaults`; quelle
        assenti (o ``None``) si prendono da lì. Con ``config`` vuoto la
        chiamata è quella dell'avvio rapido puro: chi gioca, e basta.

        ``opponent_id`` è l'id dell'avversario, oppure un ``NuovoGiocatore``:
        nome e cognome di chi si ha davanti e non ha un account, che nasce
        qui non registrato (ADR-085, emendamento del 2026-10-18). Lo crea solo
        chi passa :meth:`can_create_opponent`.

        Se una sfida fra i due è già in corso, restituisce quella invece di
        aprirne un'altra.
        """
        from .scored_match_service import NuovoGiocatore

        # Che partita è («Finale della prima giornata…»): facoltativa, e non
        # fa parte delle precompilazioni — ogni partita ha la sua.
        from ..match.match_info_service import normalize_description
        from .pending_confirmation import PendingConfirmationService

        description = normalize_description((config or {}).get("description"))

        if isinstance(opponent_id, NuovoGiocatore):
            # Il blocco prima di creare: chi deve firmare non apre sfide, e
            # un giocatore nato per una sfida che non parte resterebbe orfano.
            PendingConfirmationService.ensure_none_pending(user_id)
            opponent = QuickMatchService._avversario(user_id, opponent_id)
        else:
            opponent = QuickMatchService._avversario(user_id, opponent_id)

            existing = QuickMatchService.find_open_match(user_id, opponent.id)
            if existing is not None:
                return existing

            # Solo **dopo** la guardia sul doppio avvio: se la partita che
            # aspetta la firma è proprio contro chi hai davanti, riaprirla è il
            # modo di chiuderla, non una sfida nuova (2026-09-14).
            PendingConfirmationService.ensure_none_pending(user_id)
        opponent_id = opponent.id

        settings = QuickMatchService._resolve_config(user_id, config)

        match = IndividualMatch(
            proposal_id=None,
            player1_id=user_id,
            player2_id=opponent_id,
            billiard_hall_id=settings["billiard_hall_id"],
            location=settings["location"] or None,
            # "Adesso" è la risposta che l'issue voleva smettere di chiedere.
            scheduled_at=utc_now(),
            status=MatchStatus.SCHEDULED,
            discipline=settings["discipline"],
            distance=settings["distance"],
            is_race_to=settings["is_race_to"],
            break_rule=settings["break_rule"],
            start_rule=settings["start_rule"],
            is_multi_set=settings["is_multi_set"],
            match_distance=settings["match_distance"],
            is_race_to_sets=True if settings["is_multi_set"] else None,
            description=description,
        )
        db.session.add(match)
        # flush prima di `start_match()`: nel multi-set quello crea il primo set,
        # che ha bisogno dell'id della partita.
        db.session.flush()

        # Nasce SCHEDULED e parte subito: la transizione è quella di sempre, non
        # una scorciatoia che scrive lo stato a mano (nel multi-set apre il set).
        match.start_match()

        # Il non registrato non riceve niente (ADR-085): non lo si avvisa.
        if not opponent.is_placeholder:
            QuickMatchService._notify_opponent(match, user_id, opponent_id)
        return match

    # ------------------------------------------------------------------
    # Interni
    # ------------------------------------------------------------------
    @staticmethod
    def settings_of(match: "IndividualMatch") -> Dict[str, Any]:
        """Come si gioca una sfida che esiste già, nella forma del modulo.

        Serve alla correzione: lì la base non sono le abitudini del giocatore
        ma **questa** partita, e i campi che il modulo non manda devono restare
        quelli che sono, non tornare all'ultima partita giocata.
        """
        if match.distance is None:
            match_format = "free"
        elif match.is_multi_set:
            match_format = "multi"
        else:
            match_format = "single"

        return {
            "billiard_hall_id": match.billiard_hall_id,
            "location": match.location or "",
            "discipline": match.discipline,
            "match_format": match_format,
            "distance": match.distance,
            "match_distance": match.match_distance,
            "break_rule": match.break_rule,
            "start_rule": match.start_rule,
            "is_race_to": match.is_race_to,
        }

    @staticmethod
    def _resolve_config(
        user_id: int, config: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Fonde quello che è stato scelto con quello che si dà per scontato."""
        return QuickMatchService.resolve_settings(
            QuickMatchService.get_defaults(user_id), config
        )

    @staticmethod
    def resolve_settings(
        base: Dict[str, Any], config: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Normalizza «come si gioca» a partire da una base qualunque.

        Unico posto in cui un modulo diventa configurazione di partita: lo
        usano l'avvio rapido (base = le abitudini del giocatore) e la
        correzione di una sfida già aperta (base = la partita stessa). Due
        moduli che chiedono le stesse cose devono validarle allo stesso modo,
        o divergono al primo caso limite — è la stessa ragione per cui gare e
        campionati hanno un solo `FormParser`.
        """
        scelti = {k: v for k, v in (config or {}).items() if v is not None}
        settings = {**base, **scelti}
        if QuickMatchService._cambia_sala(base, scelti):
            settings["billiard_hall_id"] = None

        # `.value` e non il membro: la colonna `discipline` è una `db.String`.
        discipline = Discipline.normalize(settings["discipline"])
        if discipline is None:
            raise ValidationError(_("Disciplina non riconosciuta."))
        settings["discipline"] = discipline.value

        match_format = settings.get("match_format") or "single"
        if match_format not in ("single", "multi", "free"):
            raise ValidationError(_("Formato di gioco non riconosciuto."))

        if match_format == "free":
            settings["distance"] = None
            settings["is_multi_set"] = False
            settings["match_distance"] = None
            settings["is_race_to"] = True
        elif match_format == "multi":
            settings["distance"] = QuickMatchService._positive(
                settings.get("distance"), 5, _("triangoli per set")
            )
            settings["is_multi_set"] = True
            settings["match_distance"] = QuickMatchService._positive(
                settings.get("match_distance"), 3, _("set da vincere")
            )
            settings["is_race_to"] = True
        else:
            settings["distance"] = QuickMatchService._positive(
                settings.get("distance"), 5, _("triangoli")
            )
            settings["is_multi_set"] = False
            settings["match_distance"] = None
            settings["is_race_to"] = bool(settings.get("is_race_to", True))

        settings["location"] = (settings.get("location") or "").strip()
        settings["billiard_hall_id"] = QuickMatchService._resolve_venue(settings)
        # Le due regole passano dall'enum e non da un `or "alternate"` scritto
        # qui: un valore ignoto — un form vecchio, una chiamata a mano — ricade
        # sul default invece di finire in colonna e rendere illeggibile la
        # deduzione di chi apre (ADR-056).
        settings["break_rule"] = (
            BreakRule.normalize(settings.get("break_rule")) or DEFAULT_BREAK_RULE
        ).value
        settings["start_rule"] = (
            StartRule.normalize(settings.get("start_rule")) or DEFAULT_START_RULE
        ).value
        return settings

    @staticmethod
    def _cambia_sala(base: Dict[str, Any], scelti: Dict[str, Any]) -> bool:
        """Se chi compila ha scritto un'altra sala, e l'id di partenza non vale.

        I moduli mandano solo il nome. L'id della base si tiene finché il nome
        resta quello: fra due sale omonime dice quale delle due è.
        """
        from ..location.sale import chiave_nome

        if "location" not in scelti or "billiard_hall_id" in scelti:
            return False
        return chiave_nome(scelti["location"]) != chiave_nome(base.get("location"))

    @staticmethod
    def _resolve_venue(settings: Dict[str, Any]) -> Optional[int]:
        """La sala scritta a mano diventa una FK se una sala con quel nome c'è.

        Stessa regola del modulo di proposta: il testo libero resta comunque
        (`location`), la FK è un di più quando la sala è già in anagrafica.
        """
        from ..location.models import BilliardHall
        from ..location.sale import trova_sala

        location = settings.get("location") or ""
        hall_id = settings.get("billiard_hall_id")

        if hall_id:
            hall = db.session.get(BilliardHall, int(hall_id))
            if hall is not None:
                # Il nome della sala vince sul testo: se il giocatore ne ha
                # scelta una dall'elenco, `location` deve dire la stessa cosa.
                if not location or location != hall.name:
                    settings["location"] = hall.name
                return hall.id
            return None

        if location:
            venue = trova_sala(location)
            if venue is not None:
                settings["location"] = venue.name
                return venue.id
        return None

    @staticmethod
    def _positive(value: Any, fallback: int, label: str) -> int:
        try:
            number = int(value) if value is not None else fallback
        except (TypeError, ValueError):
            raise ValidationError(_("Valore non valido per %(field)s.", field=label))
        if number < 1:
            raise ValidationError(
                _("Il numero di %(field)s deve essere almeno 1.", field=label)
            )
        return number

    @staticmethod
    def _notify_opponent(
        match: IndividualMatch, user_id: int, opponent_id: int
    ) -> None:
        """Avvisa l'avversario che una partita con lui è aperta.

        Tipo ``MATCH_ACCEPTED`` e non un tipo nuovo: la colonna
        ``Notification.notification_type`` è una ``db.Enum`` senza
        ``values_callable`` (quindi persiste i **nomi**) e ogni tipo si porta
        dietro preferenze e template. Il senso è comunque quello: una sfida che
        vi riguarda entrambi è appena partita.

        Un errore qui non deve impedire di giocare: la notifica è un di più, la
        partita è il fatto.
        """
        from ..notification.factory import NotificationFactory
        from ..notification.models import NotificationPriority, NotificationType
        from ..user.models import User

        from flask_babel import lazy_gettext as _l

        try:
            starter = db.session.get(User, user_id)
            starter_name = starter.username if starter else None
            location_text = match.location_display or ""

            def messaggio() -> str:
                # Composto nella lingua dell'avversario (ADR-062).
                loc_suffix = (
                    " " + _("a %(loc)s", loc=location_text) if location_text else ""
                )
                return _(
                    "%(player)s ha aperto una partita con te%(location)s. "
                    "A fine partita dovrai confermare il risultato.",
                    player=starter_name or _("Un giocatore"),
                    location=loc_suffix,
                )

            NotificationFactory.create_bulk_notification(
                user_ids=[opponent_id],
                notification_type=NotificationType.MATCH_ACCEPTED,
                title=_l("Partita iniziata!"),
                message=messaggio,
                priority=NotificationPriority.HIGH,
                action_url=f"/match/matches/{match.id}",
                action_text=_l("Vai alla partita"),
            )
        except Exception:  # pragma: no cover - la notifica non blocca il gioco
            logger.warning(
                "Notifica di avvio rapido non inviata per il match %s", match.id
            )
