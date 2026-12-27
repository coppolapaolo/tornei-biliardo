"""Un contenuto è nascosto? Una domanda sola per tutti gli elenchi (ADR-109).

La risposta si calcola: tre persone diverse dopo l'ultima rimessa in vista.
Questo modulo conosce solo la tabella delle segnalazioni, così lo può usare
ogni dominio senza dipendere dagli altri.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from models.base import db, utc_now
from models.segnalazione.models import Motivo, SegnalazioneContenuto, TipoContenuto
from models.segnalazione.regole import MOTIVI_CHE_NASCONDONO, PERSONE_PER_NASCONDERE

#: Le segnalazioni che portano a nascondere: di chi ha un account, e non quelle
#: su un dato sbagliato.
CONTA = db.and_(
    SegnalazioneContenuto.user_id.isnot(None),
    SegnalazioneContenuto.motivo.in_([m.value for m in MOTIVI_CHE_NASCONDONO]),
)


def in_elenco(tipo: TipoContenuto, colonna_id: Any) -> Any:
    """Condizione SQL: il contenuto con quell'id si mostra negli elenchi."""
    return colonna_id.notin_(
        select(SegnalazioneContenuto.contenuto_id)
        .where(
            SegnalazioneContenuto.tipo == tipo.value,
            SegnalazioneContenuto.chiusa_at.is_(None),
            CONTA,
        )
        .group_by(SegnalazioneContenuto.contenuto_id)
        .having(func.count() >= PERSONE_PER_NASCONDERE)
    )


def e_nascosto(tipo: TipoContenuto, contenuto_id: int) -> bool:
    return _quante(tipo, contenuto_id, chiuse=False) >= PERSONE_PER_NASCONDERE


def decide_amministratore(tipo: TipoContenuto, contenuto_id: int) -> bool:
    """Il contenuto è già tornato in vista una volta: ora tocca a un admin."""
    return _quante(tipo, contenuto_id, chiuse=True) >= PERSONE_PER_NASCONDERE


def rimetti_in_vista(tipo: TipoContenuto, contenuto_id: int) -> None:
    """Chiude tutte le segnalazioni aperte. Non controlla chi lo chiede."""
    _aperte(tipo, contenuto_id).update(
        {"chiusa_at": utc_now()}, synchronize_session=False
    )


def segna_corretto(tipo: TipoContenuto, contenuto_id: int) -> None:
    """Lo chiama chi salva una correzione al contenuto.

    Un contenuto nascosto torna in vista, se non è la seconda volta. Quando non
    è nascosto si chiudono solo gli avvisi sui dati sbagliati: le altre
    segnalazioni restano, o basterebbe salvare di continuo per azzerarle.
    """
    if e_nascosto(tipo, contenuto_id):
        if not decide_amministratore(tipo, contenuto_id):
            rimetti_in_vista(tipo, contenuto_id)
        return
    _aperte(tipo, contenuto_id).filter_by(motivo=Motivo.DATI_SBAGLIATI.value).update(
        {"chiusa_at": utc_now()}, synchronize_session=False
    )


def _aperte(tipo: TipoContenuto, contenuto_id: int) -> Any:
    return db.session.query(SegnalazioneContenuto).filter(
        SegnalazioneContenuto.tipo == tipo.value,
        SegnalazioneContenuto.contenuto_id == contenuto_id,
        SegnalazioneContenuto.chiusa_at.is_(None),
    )


def _quante(tipo: TipoContenuto, contenuto_id: int, chiuse: bool) -> int:
    chiusa_at = SegnalazioneContenuto.chiusa_at
    return (
        db.session.query(func.count(SegnalazioneContenuto.id))
        .filter(
            SegnalazioneContenuto.tipo == tipo.value,
            SegnalazioneContenuto.contenuto_id == contenuto_id,
            chiusa_at.isnot(None) if chiuse else chiusa_at.is_(None),
            CONTA,
        )
        .scalar()
    )
