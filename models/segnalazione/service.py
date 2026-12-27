"""Segnalare un contenuto, e rimetterlo in vista (ADR-109).

Tre persone diverse lo nascondono, e chi lo cura lo rimette in vista
correggendolo o dicendo «È tutto a posto». La seconda volta decide un
amministratore. «È illegale» arriva subito all'amministratore, da chiunque.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, List, Optional

from flask import has_request_context, url_for
from flask_babel import gettext as _
from flask_babel import lazy_gettext as _l
from sqlalchemy.orm import joinedload

from models.base import db
from models.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from models.notification.models import NotificationPriority, NotificationType
from models.notification.services import NotificationService, TestoNotifica
from models.segnalazione.contenuti import Contenuto, trova_contenuto
from models.segnalazione.models import Motivo, SegnalazioneContenuto, TipoContenuto
from models.segnalazione.nomi import nascondi_nome, rimetti_nome
from models.segnalazione.regole import MOTIVI
from models.segnalazione.visibilita import (
    decide_amministratore,
    e_nascosto,
    rimetti_in_vista,
)
from models.transaction.manager import transactional
from models.user.models import User
from models.user.role_enum import UserRole

LUNGHEZZA_MASSIMA_TESTO = 1000


@transactional(domain="segnalazione")
def segnala(
    tipo: TipoContenuto,
    contenuto_id: int,
    motivo: str,
    chi: Optional[User] = None,
    testo: str = "",
) -> SegnalazioneContenuto:
    """Registra la segnalazione e, alla terza persona, nasconde il contenuto.

    ``chi`` è None per chi non ha un account, che può dire solo «È illegale».
    """
    contenuto = contenuto_o_errore(tipo, contenuto_id)
    perche = _motivo_valido(tipo, motivo)
    testo = testo.strip()[:LUNGHEZZA_MASSIMA_TESTO]
    _verifica_chi_segnala(contenuto, perche, chi, testo)

    era_nascosto = e_nascosto(tipo, contenuto_id)
    segnalazione = SegnalazioneContenuto(
        tipo=tipo.value,
        contenuto_id=contenuto_id,
        user_id=chi.id if chi is not None else None,
        motivo=perche.value,
        testo=testo or None,
    )
    db.session.add(segnalazione)
    db.session.flush()

    if perche is Motivo.ILLEGALE:
        _avvisa(
            _amministratori(),
            contenuto,
            _l("«%(nome)s» segnalato come illegale", nome=contenuto.nome),
            _l("Guarda che cosa ha scritto chi l'ha segnalato."),
            urgente=True,
        )
    elif perche is Motivo.DATI_SBAGLIATI:
        _avvisa(
            contenuto.curatori or _amministratori(),
            contenuto,
            _l(
                "«%(nome)s»: qualcuno dice che i dati sono sbagliati",
                nome=contenuto.nome,
            ),
            _l("Controlla la scheda e correggila se serve. Intanto resta visibile."),
        )
    if not era_nascosto and e_nascosto(tipo, contenuto_id):
        _appena_nascosto(contenuto)
    return segnalazione


@transactional(domain="segnalazione")
def tutto_a_posto(tipo: TipoContenuto, contenuto_id: int, chi: User) -> None:
    """Rimette il contenuto in vista così com'è."""
    contenuto = contenuto_o_errore(tipo, contenuto_id)
    _verifica_chi_rimette(contenuto, chi)
    if tipo is TipoContenuto.NOME:
        rimetti_nome(_persona(contenuto_id))
    rimetti_in_vista(tipo, contenuto_id)


@transactional(domain="segnalazione")
def scegli_nome(user_id: int, nome: str, chi: User) -> None:
    """Un nome nuovo al posto di quello nascosto."""
    from models.user.profile_service import UserProfileService

    contenuto = contenuto_o_errore(TipoContenuto.NOME, user_id)
    _verifica_chi_rimette(contenuto, chi)
    try:
        UserProfileService.update_user(user_id, username=nome)
    except ValueError as errore:
        raise ValidationError(str(errore)) from errore


@dataclass(frozen=True)
class ContenutoSegnalato:
    """Una riga dell'elenco dell'amministratore."""

    contenuto: Contenuto
    segnalazioni: List[SegnalazioneContenuto]
    nascosto: bool
    #: Tocca all'amministratore: è la seconda volta, o qualcuno lo dice illegale.
    da_decidere: bool


def elenco_per_amministratore() -> List[ContenutoSegnalato]:
    """I contenuti con segnalazioni aperte, prima quelli che lo aspettano."""
    per_contenuto: dict[tuple[str, int], List[SegnalazioneContenuto]] = {}
    for s in _aperte_con_chi().all():
        per_contenuto.setdefault((s.tipo, s.contenuto_id), []).append(s)

    righe = []
    for (valore, contenuto_id), segnalazioni in per_contenuto.items():
        tipo = TipoContenuto(valore)
        contenuto = trova_contenuto(tipo, contenuto_id)
        if contenuto is None:  # nel frattempo è stato tolto
            continue
        nascosto = e_nascosto(tipo, contenuto_id)
        righe.append(
            ContenutoSegnalato(
                contenuto=contenuto,
                segnalazioni=segnalazioni,
                nascosto=nascosto,
                da_decidere=any(s.motivo == Motivo.ILLEGALE.value for s in segnalazioni)
                or (nascosto and decide_amministratore(tipo, contenuto_id)),
            )
        )
    return sorted(righe, key=lambda r: (not r.da_decidere, not r.nascosto))


def segnalazioni_aperte(
    tipo: TipoContenuto, contenuto_id: int
) -> List[SegnalazioneContenuto]:
    return _aperte_con_chi().filter_by(tipo=tipo.value, contenuto_id=contenuto_id).all()


def contenuto_o_errore(tipo: TipoContenuto, contenuto_id: int) -> Contenuto:
    contenuto = trova_contenuto(tipo, contenuto_id)
    if contenuto is None:
        raise NotFoundError(_("Questo contenuto non c'è più."))
    return contenuto


@dataclass(frozen=True)
class Riquadro:
    """Che cosa mostra di «Segnala» la pagina di un contenuto."""

    #: Chi la guarda la può segnalare.
    segnalabile: bool
    #: Il contenuto è nascosto, e chi guarda lo cura.
    avviso: bool


def riquadro(tipo: str, contenuto_id: int, chi: Any) -> Riquadro:
    che_cosa = TipoContenuto(tipo)
    contenuto = trova_contenuto(che_cosa, contenuto_id)
    if contenuto is None:
        return Riquadro(segnalabile=False, avviso=False)
    lo_cura = contenuto.curato_da(chi)
    return Riquadro(
        segnalabile=not lo_cura,
        avviso=lo_cura and e_nascosto(che_cosa, contenuto_id),
    )


# ── le verifiche ────────────────────────────────────────────────────────────


def _motivo_valido(tipo: TipoContenuto, valore: str) -> Motivo:
    for motivo in MOTIVI[tipo]:
        if motivo.value == valore:
            return motivo
    raise ValidationError(_("Scegli il motivo."))


def _verifica_chi_segnala(
    contenuto: Contenuto, motivo: Motivo, chi: Optional[User], testo: str
) -> None:
    if motivo is Motivo.ILLEGALE and not testo:
        raise ValidationError(_("Scrivi che cosa c'è di illegale."))
    if chi is None:
        if motivo is not Motivo.ILLEGALE:
            raise PermissionDeniedError(_("Per segnalare devi entrare."))
        return
    if any(c.id == chi.id for c in contenuto.curatori):
        raise PermissionDeniedError(_("È un contenuto tuo: puoi correggerlo."))
    if motivo is not Motivo.ILLEGALE and not chi.is_verified:
        raise PermissionDeniedError(
            _("Per segnalare serve un'email verificata: la confermi dal profilo.")
        )
    gia_fatta = SegnalazioneContenuto.query.filter_by(
        tipo=contenuto.tipo.value, contenuto_id=contenuto.id, user_id=chi.id
    ).first()
    if gia_fatta is not None:
        raise ConflictError(_("L'hai già segnalato."))


def _verifica_chi_rimette(contenuto: Contenuto, chi: User) -> None:
    if not contenuto.curato_da(chi):
        raise PermissionDeniedError(_("Può farlo solo chi cura questo contenuto."))
    if not chi.is_admin and decide_amministratore(contenuto.tipo, contenuto.id):
        raise PermissionDeniedError(_("È la seconda volta: decide un amministratore."))


# ── gli effetti ─────────────────────────────────────────────────────────────


def _appena_nascosto(contenuto: Contenuto) -> None:
    if contenuto.tipo is TipoContenuto.NOME:
        nascondi_nome(_persona(contenuto.id))
    tocca_ad_admin = decide_amministratore(contenuto.tipo, contenuto.id)
    _avvisa(
        contenuto.curatori,
        contenuto,
        _l("«%(nome)s» è nascosto: l'hanno segnalato in tre", nome=contenuto.nome),
        (
            _l("È la seconda volta: ora lo guarda un amministratore.")
            if tocca_ad_admin
            else _l("Correggilo, o rimettilo in vista se è tutto a posto.")
        ),
    )
    if tocca_ad_admin or not contenuto.curatori:
        _avvisa(
            _amministratori(),
            contenuto,
            _l("«%(nome)s» è nascosto e aspetta te", nome=contenuto.nome),
            _l("L'hanno segnalato tre persone. Decidi se rimetterlo in vista."),
        )


def _avvisa(
    destinatari: Iterable[Any],
    contenuto: Contenuto,
    titolo: TestoNotifica,
    messaggio: TestoNotifica,
    urgente: bool = False,
) -> None:
    for destinatario in destinatari:
        NotificationService.create_notification(
            user_id=destinatario.id,
            notification_type=NotificationType.CONTENUTO_SEGNALATO,
            title=titolo,
            message=messaggio,
            priority=(
                NotificationPriority.HIGH if urgente else NotificationPriority.NORMAL
            ),
            action_url=_indirizzo_dell_avviso(contenuto),
            action_text=_l("Guarda"),
        )


def _indirizzo_dell_avviso(contenuto: Contenuto) -> str:
    if has_request_context():
        return url_for(
            "segnala.avviso", tipo=contenuto.tipo.value, contenuto_id=contenuto.id
        )
    return f"/segnala/{contenuto.tipo.value}/{contenuto.id}/avviso"


def _amministratori() -> List[User]:
    return User.query.filter_by(role=UserRole.ADMIN.value).all()


def _persona(user_id: int) -> User:
    persona = db.session.get(User, user_id)
    assert persona is not None  # l'ha già trovata `trova_contenuto`
    return persona


def _aperte_con_chi() -> Any:
    return (
        db.session.query(SegnalazioneContenuto)
        .options(joinedload(SegnalazioneContenuto.user))
        .filter(SegnalazioneContenuto.chiusa_at.is_(None))
        .order_by(SegnalazioneContenuto.id)
    )
