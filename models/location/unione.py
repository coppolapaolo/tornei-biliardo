"""Unire due schede della stessa sala, e cancellare quelle mai usate (ADR-130).

Un doppione nasce quando chi organizza scrive il nome in un altro modo. Unirlo
porta tutto ciò che lo riguarda sulla sala che resta, e poi il doppione
sparisce. Cancellare è per una sala a cui non si appoggia niente: dove si è
giocato si spegne, altrimenti le partite perderebbero il loro luogo.

Che cosa punta a una sala lo dicono le chiavi esterne. Due riferimenti non sono
chiavi: il nome copiato in `location` da gare, sfide e playoff, e gli id scritti
nella storia delle modifiche.
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Dict, Iterator, List, Tuple

from flask_babel import gettext as _
from sqlalchemy import Table, and_, delete, exists, func, select, update

from models.base import db
from models.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from models.location.gestione import passa_gestione
from models.location.models import BilliardHall, UserLocationAvailability
from models.segnalazione.models import SegnalazioneContenuto, TipoContenuto
from models.shared.riferimenti import colonne_verso, sposta_riferimenti
from models.storia.models import (
    SettingsChange,
    SettingsChangeAction,
    SettingsChangeField,
    SettingsChangeSource,
)
from models.storia.service import StoriaModificheService
from models.transaction.manager import transactional
from models.user.models import User, VenueManagerRequest

logger = logging.getLogger(__name__)


class Uso(str, Enum):
    """Che cosa si appoggia a una sala."""

    GARE = "gare"
    SFIDE = "sfide"
    PROPOSTE = "proposte"
    CAMPIONATI = "campionati"
    PLAYOFF = "playoff"
    ESAMI = "esami"
    GESTORE = "gestore"
    STORIA = "storia"


#: La tabella che si appoggia alla sala, e come si chiama per chi legge. Un
#: esame passa da più tabelle: ognuna conta le sue righe.
USO_DELLA_TABELLA: Dict[str, Uso] = {
    "gara": Uso.GARE,
    "individual_match": Uso.SFIDE,
    "match_proposal": Uso.PROPOSTE,
    "campionato": Uso.CAMPIONATI,
    "playoff_configuration": Uso.PLAYOFF,
    "playoff_campionato": Uso.PLAYOFF,
    "exam_request": Uso.ESAMI,
    "exam_time_proposal": Uso.ESAMI,
    "exam_attempt": Uso.ESAMI,
    "venue_management": Uso.GESTORE,
}

#: Parlano della sala ma non la usano: spariscono con lei.
ACCESSORIE = frozenset(
    {
        UserLocationAvailability.__tablename__,
        VenueManagerRequest.__tablename__,
        SettingsChange.__tablename__,
    }
)

#: I campi della storia il cui valore è l'id di una sala.
CAMPI_CON_UNA_SALA = ("billiard_hall_id", "default_venue_id")


# ── che cosa si appoggia a una sala ─────────────────────────────────────────


def usi_della_sala(sala: BilliardHall) -> Dict[Uso, int]:
    """Quante righe si appoggiano alla sala, per tipo; vuoto se nessuna.

    Contano anche le gare cancellate e quelle di prova: la riga c'è, e senza
    la sala resterebbe a metà.
    """
    usi: Dict[Uso, int] = {}
    for tabella, condizione in _dove_si_usa(sala):
        quante = db.session.scalar(
            select(func.count()).select_from(tabella).where(condizione)
        )
        if quante:
            uso = USO_DELLA_TABELLA[tabella.name]
            usi[uso] = usi.get(uso, 0) + quante
    citazioni = db.session.scalar(
        select(func.count())
        .select_from(SettingsChangeField)
        .where(
            db.or_(
                _la_cita(SettingsChangeField.old_value, sala.id),
                _la_cita(SettingsChangeField.new_value, sala.id),
            )
        )
    )
    if citazioni:
        usi[Uso.STORIA] = citazioni
    return usi


def _dove_si_usa(sala: BilliardHall) -> Iterator[Tuple[Table, Any]]:
    """Le tabelle che usano una sala, e la condizione che trova le sue righe."""
    condizioni: Dict[str, Tuple[Table, Any]] = {}
    for tabella, colonna in colonne_verso(BilliardHall.__table__):
        if tabella.name not in ACCESSORIE:
            condizioni[tabella.name] = (tabella, colonna == sala.id)
    for tabella, solo_nome in _solo_per_nome(sala):
        _t, per_chiave = condizioni.get(tabella.name, (tabella, db.false()))
        condizioni[tabella.name] = (tabella, db.or_(per_chiave, solo_nome))
    yield from condizioni.values()


def _solo_per_nome(sala: BilliardHall) -> Iterator[Tuple[Table, Any]]:
    """Le righe che della sala hanno solo il nome: quelle più vecchie, e i
    playoff. Se un'altra sala si chiama uguale il nome non dice quale."""
    stesso_nome = exists().where(
        BilliardHall.name == sala.name, BilliardHall.id != sala.id
    )
    if db.session.scalar(select(stesso_nome)):
        return
    chiavi = {t.name: c for t, c in colonne_verso(BilliardHall.__table__)}
    for tabella in db.metadata.sorted_tables:
        if "location" not in tabella.c:
            continue
        condizione = tabella.c.location == sala.name
        if tabella.name in chiavi:
            condizione = and_(condizione, chiavi[tabella.name].is_(None))
        yield tabella, condizione


def _la_cita(valore: Any, sala_id: int) -> Any:
    return and_(
        SettingsChangeField.field.in_(CAMPI_CON_UNA_SALA), valore == str(sala_id)
    )


# ── unire ───────────────────────────────────────────────────────────────────


def altre_sale(sala: BilliardHall) -> List[BilliardHall]:
    """Le sale in cui si può unire ``sala``: prima quelle attive."""
    return (
        BilliardHall.query.filter(BilliardHall.id != sala.id)
        .order_by(BilliardHall.is_active.desc(), BilliardHall.name, BilliardHall.id)
        .all()
    )


@transactional(domain="location")
def unisci(doppione_id: int, resta_id: int, chi: User) -> BilliardHall:
    """Porta su ``resta_id`` tutto ciò che riguarda il doppione, e lo toglie.

    La scheda della sala che resta non cambia. Non si annulla.
    """
    _solo_amministratore(chi)
    if doppione_id == resta_id:
        raise ValidationError(_("Scegli due sale diverse."))
    doppione, resta = _sala(doppione_id), _sala(resta_id)
    nome = doppione.name

    _porta_il_nome(doppione, resta)
    passa_gestione(doppione, resta, chi)
    db.session.flush()
    for tabella, colonna in colonne_verso(BilliardHall.__table__):
        # La storia del doppione racconta una scheda che non c'è più.
        if tabella.name != SettingsChange.__tablename__:
            sposta_riferimenti(tabella, colonna, doppione_id, resta_id)
    for valore in (SettingsChangeField.old_value, SettingsChangeField.new_value):
        db.session.execute(
            update(SettingsChangeField)
            .where(_la_cita(valore, doppione_id))
            .values({valore: str(resta_id)})
            .execution_options(synchronize_session=False)
        )
    _togli(doppione_id)

    StoriaModificheService.registra(
        cambi={"sala_unita": (nome, None)},
        billiard_hall_id=resta_id,
        autore=chi,
        provenienza=SettingsChangeSource.SALA,
        azione=SettingsChangeAction.UNIONE,
    )
    logger.info("Sala %s unita alla sala %s da %s", doppione_id, resta_id, chi.id)
    return _sala(resta_id)


def _porta_il_nome(doppione: BilliardHall, resta: BilliardHall) -> None:
    """Riscrive il nome della sala dove è copiato accanto alla chiave."""
    for tabella, condizione in _dove_si_usa(doppione):
        if "location" in tabella.c:
            db.session.execute(
                update(tabella).where(condizione).values(location=resta.name)
            )


# ── cancellare ──────────────────────────────────────────────────────────────


@transactional(domain="location")
def cancella(sala_id: int, chi: User) -> str:
    """Toglie una sala a cui non si appoggia niente; torna il suo nome."""
    _solo_amministratore(chi)
    sala = _sala(sala_id)
    if usi_della_sala(sala):
        raise ConflictError(
            _(
                "%(nome)s è usata: uniscila a un'altra sala, o disattivala.",
                nome=sala.name,
            )
        )
    nome = sala.name
    _togli(sala_id)
    logger.info("Sala %s (%s) cancellata da %s", sala_id, nome, chi.id)
    return nome


def _togli(sala_id: int) -> None:
    """Cancella la sala con ciò che parla solo di lei.

    Le segnalazioni non hanno una chiave esterna, e SQLite può ridare l'id a
    una sala nuova: rimaste lì, nasconderebbero quella.
    """
    db.session.execute(
        delete(SegnalazioneContenuto)
        .where(
            SegnalazioneContenuto.tipo == TipoContenuto.SALA.value,
            SegnalazioneContenuto.contenuto_id == sala_id,
        )
        .execution_options(synchronize_session=False)
    )
    voci = select(SettingsChange.id).where(SettingsChange.billiard_hall_id == sala_id)
    db.session.execute(
        delete(SettingsChangeField)
        .where(SettingsChangeField.change_id.in_(voci))
        .execution_options(synchronize_session=False)
    )
    for tabella, colonna in colonne_verso(BilliardHall.__table__):
        if tabella.name in ACCESSORIE:
            db.session.execute(delete(tabella).where(colonna == sala_id))
    db.session.execute(
        delete(BilliardHall)
        .where(BilliardHall.id == sala_id)
        .execution_options(synchronize_session=False)
    )
    # Le scritture qui sopra non passano dagli oggetti già caricati.
    db.session.expire_all()


# ── guardie ─────────────────────────────────────────────────────────────────


def _solo_amministratore(chi: User) -> None:
    if not chi.is_admin:
        raise PermissionDeniedError(_("Può farlo solo un amministratore."))


def _sala(sala_id: int) -> BilliardHall:
    sala = db.session.get(BilliardHall, sala_id)
    if sala is None:
        raise NotFoundError(_("Sala non trovata"))
    return sala
