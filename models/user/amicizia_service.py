"""Le regole dell'amicizia (ADR-122).

Si chiede e si accetta, e vale in tutti e due i versi. Accettare avvisa chi ha
chiesto; rifiutare e togliere non avvisano nessuno. Dopo un no può richiedere
solo chi ha rifiutato.

Per ora l'amicizia serve a una cosa sola: il livello «amici» della privacy
(ADR-121). Non apre le schede di allenamento, che hanno i loro lettori
(ADR-069).
"""

from __future__ import annotations

from enum import Enum
from typing import Collection, List, Optional

from flask_babel import gettext as _

from ..base import db, utc_now
from ..exceptions import NotFoundError, ValidationError
from ..transaction.manager import transactional
from .amicizia import Amicizia, StatoAmicizia
from .models import User
from .role_enum import UserRole

#: Quanti risultati mostra la ricerca: chi ne trova di più deve restringere.
MAX_RISULTATI = 20


class Rapporto(Enum):
    """A che punto è l'amicizia, vista da uno dei due."""

    #: Si può chiedere.
    NESSUNO = "nessuno"
    #: Ha già chiesto: anche dopo un no, che non gli viene detto.
    CHIESTA = "chiesta"
    #: L'altro ha chiesto e aspetta una risposta.
    DA_RISPONDERE = "da_rispondere"
    AMICI = "amici"


class AmiciziaService:
    """Chiedere, rispondere, togliere, e sapere chi è amico di chi."""

    # ─────────────────────────── letture ───────────────────────────

    @staticmethod
    def sono_amici(user_id: int, altro_id: int) -> bool:
        riga = AmiciziaService._fra(user_id, altro_id)
        return riga is not None and riga.is_accettata

    @staticmethod
    def rapporto(user_id: int, altro_id: int) -> Rapporto:
        """A che punto è l'amicizia con ``altro_id``, vista da ``user_id``."""
        riga = AmiciziaService._fra(user_id, altro_id)
        if riga is None:
            return Rapporto.NESSUNO
        if riga.is_accettata:
            return Rapporto.AMICI
        if riga.richiedente_id == user_id:
            return Rapporto.CHIESTA
        if riga.stato == StatoAmicizia.IN_ATTESA.value:
            return Rapporto.DA_RISPONDERE
        return Rapporto.NESSUNO

    @staticmethod
    def di(user_id: int) -> List[Amicizia]:
        """Tutte le righe di una persona, dalla più recente."""
        return (
            Amicizia.query.filter(AmiciziaService._riguarda(user_id))
            .order_by(Amicizia.updated_at.desc(), Amicizia.id.desc())
            .all()
        )

    @staticmethod
    def richieste_da_valutare(user_id: int) -> int:
        """Quante persone aspettano una risposta da ``user_id``."""
        return Amicizia.query.filter_by(
            destinatario_id=user_id, stato=StatoAmicizia.IN_ATTESA.value
        ).count()

    @staticmethod
    def cerca(testo: str, escludi: Collection[int] = ()) -> List[User]:
        """Le persone con un account il cui nome utente contiene ``testo``."""
        domanda = (testo or "").strip()
        if len(domanda) < 2:
            return []
        return (
            User.query.filter(
                User.username.icontains(domanda, autoescape=True),
                User.id.notin_(list(escludi)),
                *AmiciziaService._ha_un_account(),
            )
            .order_by(User.username)
            .limit(MAX_RISULTATI)
            .all()
        )

    @staticmethod
    def invitabili(user_ids: Collection[int]) -> List[User]:
        """Fra ``user_ids``, chi ha un account a cui chiedere l'amicizia."""
        return User.query.filter(
            User.id.in_(list(user_ids)), *AmiciziaService._ha_un_account()
        ).all()

    # ─────────────────────────── azioni ────────────────────────────

    @staticmethod
    @transactional(domain="user")
    def chiedi(user_id: int, altro_id: int) -> Rapporto:
        """Chiede l'amicizia, e dice a che punto è dopo averlo fatto.

        Se l'altro l'aveva già chiesta, chiedere è dire di sì. Chi ha già
        chiesto non riscrive a nessuno, nemmeno dopo un no.

        Raises:
            ValidationError: a sé stessi
            NotFoundError: l'altro non ha un account
        """
        if user_id == altro_id:
            raise ValidationError(_("Non puoi chiedere l'amicizia a te stesso."))
        if not AmiciziaService.invitabili([altro_id]):
            raise NotFoundError(_("Questa persona non ha un account."))

        prima = AmiciziaService.rapporto(user_id, altro_id)
        if prima is Rapporto.DA_RISPONDERE:
            AmiciziaService.accetta(user_id, altro_id)
            return Rapporto.AMICI
        if prima is not Rapporto.NESSUNO:
            return prima

        # Qui una riga c'è solo se è stato ``user_id`` a dire di no.
        riga = AmiciziaService._fra(user_id, altro_id)
        if riga is None:
            riga = Amicizia()
            db.session.add(riga)
        riga.richiedente_id = user_id
        riga.destinatario_id = altro_id
        riga.stato = StatoAmicizia.IN_ATTESA.value
        riga.risposta_il = None
        db.session.flush()
        AmiciziaService._avvisa_richiesta(riga)
        return Rapporto.CHIESTA

    @staticmethod
    @transactional(domain="user")
    def accetta(user_id: int, altro_id: int) -> None:
        riga = AmiciziaService._da_rispondere(user_id, altro_id)
        riga.stato = StatoAmicizia.ACCETTATA.value
        riga.risposta_il = utc_now()
        AmiciziaService._avvisa_accettazione(riga)

    @staticmethod
    @transactional(domain="user")
    def rifiuta(user_id: int, altro_id: int) -> None:
        """Dice di no, senza che nessuno lo venga a sapere."""
        riga = AmiciziaService._da_rispondere(user_id, altro_id)
        riga.stato = StatoAmicizia.RIFIUTATA.value
        riga.risposta_il = utc_now()

    @staticmethod
    @transactional(domain="user")
    def togli(user_id: int, altro_id: int) -> None:
        """Toglie un amico, senza avvisarlo. Dopo, ognuno può richiedere."""
        riga = AmiciziaService._fra(user_id, altro_id)
        if riga is None or not riga.is_accettata:
            raise ValidationError(_("Questa persona non è fra i tuoi amici."))
        db.session.delete(riga)

    @staticmethod
    def fondi(source_id: int, target_id: int) -> None:
        """Prepara le amicizie di due account che diventano uno.

        Dopo, spostare ``source_id`` su ``target_id`` non crea né un'amicizia
        con sé stessi né due righe per la stessa coppia: fra due righe resta
        quella più avanti. Si chiama dentro la transazione dell'unione.
        """
        forza = [
            StatoAmicizia.RIFIUTATA.value,
            StatoAmicizia.IN_ATTESA.value,
            StatoAmicizia.ACCETTATA.value,
        ]
        for riga in AmiciziaService.di(source_id):
            altro_id = riga.altro_id(source_id)
            if altro_id == target_id:
                db.session.delete(riga)
                continue
            doppia = AmiciziaService._fra(target_id, altro_id)
            if doppia is not None:
                debole = min(doppia, riga, key=lambda r: forza.index(r.stato))
                db.session.delete(debole)
        db.session.flush()

    # ─────────────────────────── interni ───────────────────────────

    @staticmethod
    def _riguarda(user_id: int):
        return db.or_(
            Amicizia.richiedente_id == user_id, Amicizia.destinatario_id == user_id
        )

    @staticmethod
    def _fra(user_id: int, altro_id: int) -> Optional[Amicizia]:
        return Amicizia.query.filter(
            db.or_(
                db.and_(
                    Amicizia.richiedente_id == user_id,
                    Amicizia.destinatario_id == altro_id,
                ),
                db.and_(
                    Amicizia.richiedente_id == altro_id,
                    Amicizia.destinatario_id == user_id,
                ),
            )
        ).first()

    @staticmethod
    def _da_rispondere(user_id: int, altro_id: int) -> Amicizia:
        riga = AmiciziaService._fra(user_id, altro_id)
        if (
            riga is None
            or riga.destinatario_id != user_id
            or riga.stato != StatoAmicizia.IN_ATTESA.value
        ):
            raise ValidationError(_("Questa richiesta non c'è più."))
        return riga

    @staticmethod
    def _ha_un_account() -> tuple:
        """Le persone vere: fuori l'amministratore, che lavora sul sito, i
        fittizi delle prove (ADR-058) e i non registrati (ADR-085)."""
        return (
            User.role != UserRole.ADMIN.value,
            User.is_fittizio.is_(False),
            User.is_placeholder.is_(False),
            User.deleted_at.is_(None),
        )

    @staticmethod
    def _avvisa_richiesta(riga: Amicizia) -> None:
        from flask_babel import lazy_gettext as _l

        from ..notification.models import NotificationType
        from ..notification.services import NotificationService

        NotificationService.create_notification(
            user_id=riga.destinatario_id,
            notification_type=NotificationType.AMICIZIA_CHIESTA,
            title=_l("Richiesta di amicizia"),
            message=_l(
                "%(nome)s ti chiede l'amicizia.", nome=riga.richiedente.username
            ),
            action_url="/player/amici",
            action_text=_l("Rispondi"),
            related_entities={"user_id": riga.richiedente_id},
        )

    @staticmethod
    def _avvisa_accettazione(riga: Amicizia) -> None:
        from flask_babel import lazy_gettext as _l

        from ..notification.models import NotificationType
        from ..notification.services import NotificationService

        NotificationService.create_notification(
            user_id=riga.richiedente_id,
            notification_type=NotificationType.AMICIZIA_ACCETTATA,
            title=_l("Avete stretto amicizia"),
            message=_l(
                "%(nome)s ha accettato la tua richiesta di amicizia.",
                nome=riga.destinatario.username,
            ),
            action_url=f"/player/profile/{riga.destinatario_id}",
            action_text=_l("Apri il profilo"),
            related_entities={"user_id": riga.destinatario_id},
        )
