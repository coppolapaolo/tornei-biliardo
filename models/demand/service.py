"""Service del segnale-domanda (ADR-036).

Crea richieste geolocalizzate, notifica i director sul fronte di salita ≥ soglia
(con cooldown anti-nag) e consuma le richieste quando una gara apre vicino.
Tutta la prossimità riusa ``utils.geo`` (bounding-box + haversine) e il
centroide città di ``AvailabilityService`` (ADR-034).
"""

from __future__ import annotations

from datetime import timedelta
from typing import List, Optional, Tuple

from flask_babel import lazy_gettext as _l

from models.base import db, utc_now
from models.transaction.manager import transactional
from models.demand.models import DemandSignal, DemandSignalStatus
from utils.geo import haversine_km, bounding_box, clamp_radius

# Tarature (ADR-036 Open Items §4) — affinare sui dati reali.
DEMAND_THRESHOLD = 6
DEMAND_EXPIRY_DAYS = 60
DEMAND_COOLDOWN_DAYS = 7
DEFAULT_DIRECTOR_RADIUS_KM = 30
# Finestra del prompt di riconferma prima della scadenza (open item 3).
DEMAND_REMINDER_WINDOW_DAYS = 7
# Un utente è "attivo" se ha avuto attività entro questi giorni: i suoi segnali
# vengono auto-rinnovati invece di ricevere il prompt di riconferma.
DEMAND_ACTIVE_WITHIN_DAYS = 30


class DemandSignalService:
    """Gestione dei segnali di domanda → director (ADR-036)."""

    # ── creazione ────────────────────────────────────────────────────────────

    @staticmethod
    def resolve_origin(
        user, near_lat=None, near_lng=None
    ) -> Optional[Tuple[float, float]]:
        """Origine della richiesta: GPS effimero se valido, else centroide
        ``home_city`` (ADR-034). Ritorna ``(lat, lng)`` o ``None``."""
        try:
            if near_lat is not None and near_lng is not None:
                return (float(near_lat), float(near_lng))
        except (TypeError, ValueError):
            pass

        from models.individual_match.availability_service import AvailabilityService

        return AvailabilityService.city_centroid_for(getattr(user, "home_city", None))

    @staticmethod
    @transactional(domain="demand")
    def create_signal(
        user_id: int,
        near_lat=None,
        near_lng=None,
        city: Optional[str] = None,
    ) -> DemandSignal:
        """Crea un segnale di domanda per ``user_id`` e valuta i trigger.

        Solleva ``ValueError`` se non si riesce a determinare una posizione
        (né GPS né ``home_city`` geocodificabile).
        """
        from models.user.models import User

        user = db.session.get(User, user_id)
        if user is None:
            raise ValueError(f"Utente {user_id} non trovato")

        origin = DemandSignalService.resolve_origin(user, near_lat, near_lng)
        if origin is None:
            raise ValueError(
                "Posizione non determinabile: concedi il GPS o imposta la "
                "tua città nel profilo."
            )

        lat, lng = origin
        signal = DemandSignal(
            user_id=user_id,
            latitude=lat,
            longitude=lng,
            city=(city or getattr(user, "home_city", None)),
            status=DemandSignalStatus.ACTIVE,
            expires_at=utc_now() + timedelta(days=DEMAND_EXPIRY_DAYS),
        )
        db.session.add(signal)
        db.session.flush()

        covered = DemandSignalService._notify_directors_rising_edge(signal)
        # Zona senza director: se la domanda locale tocca la soglia, l'avviso
        # va a chi l'ha chiesta, perché uno di loro può organizzare la gara
        # (ADR-036, emendamento del 2026-12-20; ADR-089).
        if not covered:
            DemandSignalService._maybe_notify_requesters_no_director(signal)
        return signal

    @staticmethod
    @transactional(domain="demand")
    def richiedi_in_citta(user_id: int, citta_id: int) -> Tuple[DemandSignal, bool]:
        """«Vorrei una gara qui» per una città dell'elenco (ADR-092).

        Una persona chiede una gara per una città una volta sola: se la
        richiesta c'è già ed è attiva non cambia niente; se era scaduta,
        consumata o ritirata si riaccende con una scadenza nuova. Ritorna la
        richiesta e ``True`` se da questa chiamata è diventata attiva — solo
        allora si guarda la soglia, così chi ripete il gesto non fa salire il
        conto né partire avvisi.

        Le coordinate sono quelle della città, mai di chi chiede (ADR-034).
        Solleva ``ValueError`` se la città non è nell'elenco.
        """
        from models.location.citta import Citta

        citta = db.session.get(Citta, citta_id)
        if citta is None:
            raise ValueError(f"Città {citta_id} non trovata")

        segnale = DemandSignal.query.filter_by(
            user_id=user_id, citta_id=citta.id
        ).first()
        if segnale is not None and segnale.is_active():
            return segnale, False

        scade = utc_now() + timedelta(days=DEMAND_EXPIRY_DAYS)
        if segnale is None:
            segnale = DemandSignal(user_id=user_id, citta_id=citta.id)
            db.session.add(segnale)
        segnale.latitude = citta.latitude
        segnale.longitude = citta.longitude
        segnale.city = citta.nome
        segnale.status = DemandSignalStatus.ACTIVE
        segnale.expires_at = scade
        segnale.reminded_at = None
        segnale.consumed_by_gara_id = None
        db.session.flush()

        covered = DemandSignalService._notify_directors_rising_edge(segnale)
        if not covered:
            DemandSignalService._maybe_notify_requesters_no_director(segnale)
        return segnale, True

    @staticmethod
    def ha_chiesto(user_id: int, citta_id: int) -> bool:
        """True se ``user_id`` ha una richiesta attiva per la città."""
        segnale = DemandSignal.query.filter_by(
            user_id=user_id, citta_id=citta_id
        ).first()
        return segnale is not None and segnale.is_active()

    # ── query di prossimità ────────────────────────────────────────────────

    @staticmethod
    def _active_signals_within(
        lat: float, lng: float, radius_km: float
    ) -> List[DemandSignal]:
        """Segnali attivi e non scaduti entro ``radius_km`` da ``(lat, lng)``."""
        min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
        now = utc_now()
        candidates = DemandSignal.query.filter(
            DemandSignal.status == DemandSignalStatus.ACTIVE,
            DemandSignal.expires_at > now,
            DemandSignal.latitude.between(min_lat, max_lat),
            DemandSignal.longitude.between(min_lng, max_lng),
        ).all()
        return [
            s
            for s in candidates
            if haversine_km(lat, lng, s.latitude, s.longitude) <= radius_km
        ]

    @staticmethod
    def count_active_within(lat: float, lng: float, radius_km: float) -> int:
        """Quante **persone** chiedono una gara entro il raggio.

        È il conto che decide la soglia (avviso ai director, anche alla
        promozione, e a chi ha chiesto nelle zone senza director) e quello
        mostrato sulla home pubblica come N/6: un punto solo, letto da tutti.
        Si contano gli utenti distinti, non le righe: da quando una richiesta
        è per città (ADR-092) una persona può averne in più comuni della
        stessa zona, e sei richieste sue in sei paesi vicini non sono sei
        persone.
        """
        return len(DemandSignalService._persone_entro(lat, lng, radius_km))

    @staticmethod
    def _persone_entro(lat: float, lng: float, radius_km: float) -> set:
        """Gli id delle persone con una richiesta attiva entro il raggio.

        È l'equivalente di ``SELECT DISTINCT user_id`` sui segnali attivi nel
        raggio; il filtro sulla distanza vera resta in Python, dopo il
        riquadro in SQL. Lo leggono il conto della soglia e l'avviso a chi ha
        chiesto, così i destinatari sono esattamente le persone contate.
        """
        min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
        righe = (
            db.session.query(
                DemandSignal.user_id, DemandSignal.latitude, DemandSignal.longitude
            )
            .filter(
                DemandSignal.status == DemandSignalStatus.ACTIVE,
                DemandSignal.expires_at > utc_now(),
                DemandSignal.latitude.between(min_lat, max_lat),
                DemandSignal.longitude.between(min_lng, max_lng),
            )
            .all()
        )
        return {
            user_id
            for user_id, s_lat, s_lng in righe
            if haversine_km(lat, lng, s_lat, s_lng) <= radius_km
        }

    # ── trigger director (fronte di salita ≥ soglia) ─────────────────────────

    @staticmethod
    def _notify_directors_rising_edge(new_signal: DemandSignal) -> bool:
        """Notifica i director la cui zona raggiunge (o supera) la soglia con
        questo nuovo segnale, nel rispetto del cooldown anti-nag.

        Ritorna ``True`` se almeno un director **copre** il punto del segnale
        (a prescindere dall'invio), così il chiamante sa se la zona ha un
        responsabile (vedi segnale-admin).
        """
        from models.user.models import User
        from models.user.role_enum import UserRole

        directors = User.query.filter(User.role == UserRole.DIRECTOR.value).all()

        now = utc_now()
        cooldown = timedelta(days=DEMAND_COOLDOWN_DAYS)
        covered = False

        for director in directors:
            origin = DemandSignalService._director_origin(director)
            if origin is None:
                continue
            radius = clamp_radius(
                director.signal_radius_km or DEFAULT_DIRECTOR_RADIUS_KM
            )
            d_lat, d_lng = origin
            # Il nuovo segnale deve cadere nella zona del director.
            if (
                haversine_km(d_lat, d_lng, new_signal.latitude, new_signal.longitude)
                > radius
            ):
                continue

            covered = True
            count_after = DemandSignalService.count_active_within(d_lat, d_lng, radius)
            # Soglia raggiunta o superata: notifica quando la zona è "calda".
            # Usiamo >= (non == esatto) perché il conteggio può *saltare* la
            # soglia (creazioni concorrenti, ricalcolo dopo scadenze/consumi):
            # con == esatto il director non verrebbe MAI avvisato in quei casi.
            # Lo spam è già evitato dal cooldown (signal_notified_at) sotto.
            if count_after < DEMAND_THRESHOLD:
                continue
            # Cooldown anti-nag.
            if director.signal_notified_at and (
                now - director.signal_notified_at < cooldown
            ):
                continue

            DemandSignalService._notify_director_threshold(director, count_after)
            director.signal_notified_at = now

        return covered

    @staticmethod
    @transactional(domain="demand")
    def evaluate_zone_for_new_director(director_id: int) -> bool:
        """Re-eval alla promozione player→director (ADR-036 open item 1).

        Si usa anche dentro una transazione già aperta, come la promozione in
        ``UserPermissionService``: lì diventa un savepoint, e un guasto della
        valutazione annulla solo quello (ADR-061). Fino al 2026-09-13 la
        promozione chiamava ``evaluate_zone_unmanaged`` per paura
        dell'annidamento.
        """
        return DemandSignalService.evaluate_zone_unmanaged(director_id)

    @staticmethod
    def evaluate_zone_unmanaged(director_id: int) -> bool:
        """Il corpo di ``evaluate_zone_for_new_director``, **senza**
        ``@transactional``: esegue le scritture (notifica +
        ``signal_notified_at``) nella transazione del chiamante. Ritorna True
        se ha notificato. Chi lo chiama da un ``try/except`` che deve isolare
        il proprio lavoro usi la variante decorata: un errore di flush
        catturato qui lascia la sessione da annullare.
        """
        from models.user.models import User

        director = db.session.get(User, director_id)
        if director is None:
            return False

        origin = DemandSignalService._director_origin(director)
        if origin is None:
            return False

        radius = clamp_radius(director.signal_radius_km or DEFAULT_DIRECTOR_RADIUS_KM)
        count = DemandSignalService.count_active_within(origin[0], origin[1], radius)
        if count < DEMAND_THRESHOLD:
            return False

        now = utc_now()
        cooldown = timedelta(days=DEMAND_COOLDOWN_DAYS)
        if director.signal_notified_at and (
            now - director.signal_notified_at < cooldown
        ):
            return False

        DemandSignalService._notify_director_threshold(director, count)
        director.signal_notified_at = now
        return True

    @staticmethod
    def _maybe_notify_requesters_no_director(new_signal: DemandSignal) -> int:
        """Avvisa chi ha chiesto una gara in una zona senza director, quando
        le persone sono abbastanza: uno di loro può organizzarla.

        Fino al 2026-12-20 l'avviso andava agli amministratori, perché
        reclutassero o promuovessero un director. Da quando chiunque organizza
        una gara singola (ADR-089) va alle persone che l'hanno chiesta, cioè
        quelle contate da ``count_active_within`` nel raggio di default
        attorno alla nuova richiesta (emendamento dell'ADR-036).

        Soglia con ``>=``, non uguaglianza esatta: il conto può **saltare** il
        valore soglia (5 → 7), e con ``==`` l'avviso non partirebbe mai.
        L'anti-spam sta nel cooldown, che qui è **per persona e per zona**:
        chi ha già ricevuto l'avviso per una zona che si sovrappone a questa
        non lo riceve di nuovo prima di ``DEMAND_COOLDOWN_DAYS``. Così chi si
        aggiunge dopo la soglia riceve il suo, una volta, senza farlo ripartire
        per gli altri — anche se ha chiesto per un comune vicino con un altro
        nome. Ritorna quante notifiche ha scritto.
        """
        lat, lng = new_signal.latitude, new_signal.longitude
        persone = DemandSignalService._persone_entro(
            lat, lng, DEFAULT_DIRECTOR_RADIUS_KM
        )
        count = len(persone)
        if count < DEMAND_THRESHOLD:
            return 0

        from models.user.models import User

        # Il filtro di sessione toglie gli utenti cancellati; i giocatori non
        # ancora registrati (ADR-085) non hanno un account con cui leggerla.
        destinatari = [
            u
            for u in User.query.filter(User.id.in_(persone)).all()
            if not u.is_placeholder
        ]
        gia_avvisati = DemandSignalService._avvisati_di_recente_vicino(
            [u.id for u in destinatari], lat, lng
        )
        destinatari = [u for u in destinatari if u.id not in gia_avvisati]
        if not destinatari:
            return 0

        from models.notification.models import NotificationType, NotificationPriority
        from models.notification.services import NotificationService
        from models.user.permissions import PermissionChecker

        citta = DemandSignalService._citta_della_zona(new_signal)
        zona = citta.nome if citta is not None else ""
        if zona:
            message = _l(
                "Siete in %(count)s a volere una gara nella zona di %(city)s. "
                "Uno di voi può organizzarla.",
                count=count,
                city=zona,
            )
        else:
            message = _l(
                "Siete in %(count)s a volere una gara nella vostra zona. "
                "Uno di voi può organizzarla.",
                count=count,
            )
        title = _l("Siete abbastanza per una gara")
        url_creazione = DemandSignalService._url_creazione_gara()

        scritte = 0
        for utente in destinatari:
            # Il collegamento porta alla creazione solo se questa persona può
            # davvero creare la gara; altrimenti l'avviso resta senza.
            puo_crearla = url_creazione is not None and (
                PermissionChecker.can_create_standalone_gara(utente)
            )
            try:
                notifica = NotificationService.create_notification(
                    user_id=utente.id,
                    notification_type=NotificationType.DEMAND_ZONE_ORGANIZE,
                    title=title,
                    message=message,
                    priority=NotificationPriority.NORMAL,
                    related_entities={
                        "citta_id": citta.id if citta is not None else None,
                        "count": count,
                        "lat": lat,
                        "lng": lng,
                    },
                    action_url=url_creazione if puo_crearla else None,
                    action_text=_l("Organizza una gara") if puo_crearla else None,
                )
            except Exception:
                import logging

                logging.getLogger(__name__).warning(
                    "Impossibile avvisare %s della domanda nella sua zona",
                    utente.id,
                )
                continue
            if notifica is not None:
                scritte += 1
        return scritte

    @staticmethod
    def _citta_della_zona(signal: DemandSignal):
        """La città dell'elenco che dà il nome alla zona dell'avviso.

        Mai ``signal.city``: è testo libero, scritto da chi crea la richiesta
        (il parametro ``city`` di ``create_signal``, o il nome della città del
        profilo), e da quando l'avviso va agli altri richiedenti chi fa
        scattare la soglia sceglierebbe cosa leggono. Si usa la città
        dell'elenco della richiesta (ADR-092) quando c'è, altrimenti la più
        vicina alle coordinate (ADR-088). Se nessuna delle due si trova,
        ``None``: il messaggio dice «nella vostra zona».
        """
        from models.location.citta import Citta
        from models.location.zona import ZonaService

        if signal.citta_id:
            citta = db.session.get(Citta, signal.citta_id)
            if citta is not None:
                return citta
        return ZonaService.citta_piu_vicina(signal.latitude, signal.longitude)

    @staticmethod
    def _url_creazione_gara() -> Optional[str]:
        """L'indirizzo della creazione di una gara singola, se costruibile.

        Fuori da una richiesta, per esempio in uno scheduled task senza
        ``SERVER_NAME``, ``url_for`` non sa costruirlo: allora l'avviso parte
        senza collegamento invece di non partire.
        """
        from flask import url_for

        try:
            return url_for("admin.competition.create_gara_standalone")
        except Exception:
            return None

    @staticmethod
    def _avvisati_di_recente_vicino(user_ids: List[int], lat: float, lng: float) -> set:
        """Chi, fra ``user_ids``, ha già ricevuto nel cooldown l'avviso per una
        zona che si sovrappone a quella centrata in ``(lat, lng)``.

        Due zone si sovrappongono quando i centri distano meno del raggio di
        default. Il nome della città non basta: da quando si chiede per città
        (ADR-092) sei persone possono chiedere per sei comuni vicini, e ogni
        comune rifarebbe partire l'avviso a tutti. Le notifiche nella finestra
        sono poche — una a testa per zona — quindi il filtro in Python basta.
        """
        if not user_ids:
            return set()
        from models.notification.models import Notification, NotificationType

        cutoff = utc_now() - timedelta(days=DEMAND_COOLDOWN_DAYS)
        recenti = Notification.query.filter(
            Notification.notification_type == NotificationType.DEMAND_ZONE_ORGANIZE,
            Notification.created_at >= cutoff,
            Notification.user_id.in_(user_ids),
        ).all()
        avvisati = set()
        for n in recenti:
            dati = n.get_related_entities()
            try:
                distanza = haversine_km(
                    lat, lng, float(dati["lat"]), float(dati["lng"])
                )
            except (KeyError, TypeError, ValueError):
                # Senza centro non si può dire dove fosse: meglio un avviso
                # in meno che uno ripetuto.
                avvisati.add(n.user_id)
                continue
            if distanza < DEFAULT_DIRECTOR_RADIUS_KM:
                avvisati.add(n.user_id)
        return avvisati

    @staticmethod
    def _director_origin(director) -> Optional[Tuple[float, float]]:
        """Il centro della zona del director.

        Prima la città scelta dall'elenco (ADR-088), che ha sempre le sue
        coordinate; poi, per chi ha solo il nome scritto a mano, il centroide
        delle sale con quel nome (ADR-034). Senza il primo passo un director
        di una città senza sale geolocalizzate non copriva nessuna zona, e
        l'avviso della soglia finiva altrove invece che a lui: agli admin fino
        al 2026-12-20, da allora a chi ha chiesto la gara.
        """
        citta_id = getattr(director, "home_city_id", None)
        if citta_id:
            from models.location.citta import Citta

            citta = db.session.get(Citta, citta_id)
            if citta is not None:
                return (citta.latitude, citta.longitude)

        from models.individual_match.availability_service import AvailabilityService

        return AvailabilityService.city_centroid_for(
            getattr(director, "home_city", None)
        )

    @staticmethod
    def _notify_director_threshold(director, count: int) -> None:
        """Notifica persistente azionabile (§11) al director."""
        from models.notification.services import NotificationService
        from models.notification.models import NotificationType, NotificationPriority

        try:
            NotificationService.create_notification(
                user_id=director.id,
                notification_type=NotificationType.DEMAND_THRESHOLD_REACHED,
                title=_l("C'è domanda nella tua zona!"),
                message=_l(
                    "%(count)s giocatori vorrebbero una gara vicino a te. "
                    "Potrebbe essere il momento di organizzarne una.",
                    count=count,
                ),
                priority=NotificationPriority.HIGH,
            )
        except Exception:
            import logging

            logging.getLogger(__name__).warning(
                "Impossibile notificare il director %s (soglia domanda)",
                director.id,
            )

    # ── consumo (gara aperta vicino) ─────────────────────────────────────────

    @staticmethod
    @transactional(domain="demand")
    def consume_signals_for_gara(
        gara_id: int,
        venue_lat: float,
        venue_lng: float,
        radius_km: Optional[int] = None,
    ) -> int:
        """Consuma i segnali attivi entro il raggio della sala della gara e
        notifica i giocatori ("gara aperta vicino a te"). Idempotente.

        Ritorna il numero di segnali consumati.
        """
        radius = clamp_radius(radius_km or DEFAULT_DIRECTOR_RADIUS_KM)
        signals = DemandSignalService._active_signals_within(
            venue_lat, venue_lng, radius
        )
        if not signals:
            return 0

        user_ids = []
        for s in signals:
            s.status = DemandSignalStatus.CONSUMED
            s.consumed_by_gara_id = gara_id
            user_ids.append(s.user_id)

        DemandSignalService._notify_players_gara_nearby(user_ids, gara_id)
        return len(signals)

    @staticmethod
    def _notify_players_gara_nearby(user_ids: List[int], gara_id: int) -> None:
        from flask import url_for
        from models.notification.factory import NotificationFactory
        from models.notification.models import NotificationType, NotificationPriority

        try:
            action_url = url_for("main.gara_detail_public", gara_id=gara_id)
        except Exception:
            action_url = None

        NotificationFactory.create_bulk_notification(
            user_ids=user_ids,
            notification_type=NotificationType.DEMAND_GARA_NEARBY,
            title=_l("Una gara è stata aperta vicino a te!"),
            message=_l(
                "La gara che aspettavi nella tua zona è stata pubblicata: "
                "dai un'occhiata e iscriviti."
            ),
            priority=NotificationPriority.HIGH,
            related_entities={"gara_id": gara_id},
            action_url=action_url,
            action_text=_l("Vedi la gara"),
        )

    # ── ciclo di vita scadenza (ADR-036 open item 3) ─────────────────────────

    @staticmethod
    @transactional(domain="demand")
    def expire_due_signals() -> int:
        """Marca EXPIRED i segnali attivi la cui scadenza è passata.

        Da chiamare via scheduled task. Ritorna il numero di segnali scaduti.
        """
        now = utc_now()
        due = DemandSignal.query.filter(
            DemandSignal.status == DemandSignalStatus.ACTIVE,
            DemandSignal.expires_at <= now,
        ).all()
        for s in due:
            s.status = DemandSignalStatus.EXPIRED
        return len(due)

    @staticmethod
    def _send_expiry_prompt(signal: DemandSignal) -> None:
        """Invia il prompt di riconferma per un singolo segnale (errori isolati)."""
        from models.notification.factory import NotificationFactory
        from models.notification.models import NotificationType, NotificationPriority

        try:
            NotificationFactory.create_bulk_notification(
                user_ids=[signal.user_id],
                notification_type=NotificationType.DEMAND_SIGNAL_EXPIRING,
                title=_l("La tua richiesta sta per scadere"),
                message=_l(
                    "La tua richiesta di una gara nella tua zona sta per "
                    "scadere. Confermala se ti interessa ancora."
                ),
                priority=NotificationPriority.NORMAL,
                related_entities={"demand_signal_id": signal.id},
                continue_on_error=True,
            )
        except Exception:
            pass  # un fallimento notifica non blocca il batch

    @staticmethod
    @transactional(domain="demand")
    def process_expiring_signals(
        within_days: int = DEMAND_REMINDER_WINDOW_DAYS,
        active_within_days: int = DEMAND_ACTIVE_WITHIN_DAYS,
    ) -> dict:
        """Gestisce i segnali prossimi alla scadenza (ADR-036 open item 3).

        Per ogni segnale attivo che scade entro ``within_days``:
        - se il proprietario è **attivo** (``last_active_at`` entro
          ``active_within_days``) → **auto-refresh** (estende, azzera reminder);
        - altrimenti, se non ancora avvisato → invia il **prompt di riconferma**.

        Ritorna ``{"refreshed": int, "reminded": int}``.
        """
        from models.user.models import User

        now = utc_now()
        horizon = now + timedelta(days=within_days)
        active_cutoff = now - timedelta(days=active_within_days)

        expiring = DemandSignal.query.filter(
            DemandSignal.status == DemandSignalStatus.ACTIVE,
            DemandSignal.expires_at > now,
            DemandSignal.expires_at <= horizon,
        ).all()

        refreshed = 0
        reminded = 0
        for s in expiring:
            owner = db.session.get(User, s.user_id)
            is_active = (
                owner is not None
                and owner.last_active_at is not None
                and owner.last_active_at >= active_cutoff
            )
            if is_active:
                s.expires_at = now + timedelta(days=DEMAND_EXPIRY_DAYS)
                s.reminded_at = None
                refreshed += 1
            elif s.reminded_at is None:
                DemandSignalService._send_expiry_prompt(s)
                s.reminded_at = now
                reminded += 1

        return {"refreshed": refreshed, "reminded": reminded}

    @staticmethod
    @transactional(domain="demand")
    def refresh_signal(signal_id: int, user_id: int) -> bool:
        """Rinnova (riconferma) un segnale attivo del proprietario.

        Estende ``expires_at`` di ``DEMAND_EXPIRY_DAYS`` da adesso e azzera il
        flag di promemoria. Ritorna True se rinnovato, False altrimenti (non
        trovato / non proprietario / non attivo).
        """
        signal = db.session.get(DemandSignal, signal_id)
        if signal is None or signal.user_id != user_id:
            return False
        if signal.status != DemandSignalStatus.ACTIVE:
            return False
        signal.expires_at = utc_now() + timedelta(days=DEMAND_EXPIRY_DAYS)
        signal.reminded_at = None
        return True
