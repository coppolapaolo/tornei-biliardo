"""Gli interventi dell'amministratore: quanto la community sta in piedi da sola.

È l'unico numero dei KPI che nessun fatto del dominio racconta, quindi è
l'unico che si registra apposta (ADR-100). Si registra che cosa è stato fatto,
quando e da quale amministratore, mai a chi: per contare non serve.
"""

from __future__ import annotations

import enum
from collections import Counter
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Mapping, Optional

from flask import current_app
from sqlalchemy import select

from models.base import BaseModel, db
from models.kpi.calendario import giorno_locale, lunedi
from models.transaction.manager import transactional


class Ambito(enum.Enum):
    """Di che cosa la community non ha potuto occuparsi da sola."""

    SALE = "sale"
    RUOLI = "ruoli"
    ACCOUNT = "account"
    GARE = "gare"


#: Le azioni riservate all'amministratore che valgono come interventi. La
#: configurazione della gamification non c'è: regola l'app, non aiuta nessuno.
#: Le due sul gestore di una sala le fa di norma lui (ADR-102): qui contano le
#: volte in cui è toccato all'amministratore.
INTERVENTI: Mapping[str, Ambito] = {
    "admin.venue.create_venue": Ambito.SALE,
    "admin.venue.delete_venue": Ambito.SALE,
    "admin.venue.activate_venue": Ambito.SALE,
    "admin.venue.toggle_venue_status": Ambito.SALE,
    "admin.venue.process_venue_manager_request": Ambito.RUOLI,
    "admin.venue.revoke_venue_manager": Ambito.RUOLI,
    "admin.user.approve_director_request": Ambito.RUOLI,
    "admin.user.reject_director_request": Ambito.RUOLI,
    "admin.user.process_director_request": Ambito.RUOLI,
    "admin.user.promote_director": Ambito.RUOLI,
    "admin.user.demote_director": Ambito.RUOLI,
    "admin.user.anonymize_user": Ambito.ACCOUNT,
    "admin.user.merge_users": Ambito.ACCOUNT,
    "admin.user.verify_user_email": Ambito.ACCOUNT,
    "admin.user.resend_verification": Ambito.ACCOUNT,
    "admin.user.set_user_password": Ambito.ACCOUNT,
    "admin.user.update_anagrafica": Ambito.ACCOUNT,
    "admin.user.toggle_gamification_override": Ambito.ACCOUNT,
    "admin.campionato.soft_delete_campionato": Ambito.GARE,
    "admin.competition.soft_delete_gara": Ambito.GARE,
    "admin.competition.create_new_challenge": Ambito.GARE,
}


class InterventoAdmin(BaseModel):
    """Un'azione dell'amministratore andata a buon fine; quando, è ``created_at``."""

    __tablename__ = "intervento_admin"
    __table_args__ = (db.Index("ix_intervento_admin_created_at", "created_at"),)

    id = db.Column(db.Integer, primary_key=True)
    endpoint = db.Column(db.String(100), nullable=False)
    admin_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


@dataclass(frozen=True)
class Interventi:
    #: Da quando si registrano: prima gli zeri non vogliono dire niente.
    dal: Optional[date]
    per_ambito: Dict[Ambito, List[int]]

    @property
    def per_settimana(self) -> List[int]:
        return [sum(conti) for conti in zip(*self.per_ambito.values())]


def registra_intervento(
    endpoint: Optional[str], metodo: str, stato: int, chi: Any
) -> None:
    """Da chiamare a risposta pronta: scrive solo se è un intervento riuscito.

    Un guasto qui non deve costare la risposta: l'azione è già stata salvata.
    """
    if endpoint not in INTERVENTI or metodo in ("GET", "HEAD") or stato >= 400:
        return
    if not (chi.is_authenticated and chi.is_admin):
        return
    try:
        _salva(endpoint, chi.id)
    except Exception:
        current_app.logger.warning("Intervento non registrato", exc_info=True)


@transactional(domain="kpi")
def _salva(endpoint: str, admin_id: int) -> None:
    db.session.add(InterventoAdmin(endpoint=endpoint, admin_id=admin_id))


def leggi_interventi(settimane: List[date]) -> Interventi:
    """Gli interventi per ambito, nell'ordine delle settimane richieste."""
    righe = db.session.execute(
        select(InterventoAdmin.endpoint, InterventoAdmin.created_at)
    ).all()
    conti = Counter(
        (INTERVENTI[endpoint], lunedi(giorno_locale(quando)))
        for endpoint, quando in righe
        if endpoint in INTERVENTI
    )
    return Interventi(
        dal=min((giorno_locale(quando) for _, quando in righe), default=None),
        per_ambito={a: [conti[a, s] for s in settimane] for a in Ambito},
    )
