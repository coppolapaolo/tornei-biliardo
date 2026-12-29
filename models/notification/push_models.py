"""I dispositivi a cui spedire gli avvisi push (ADR-114)."""

from __future__ import annotations

from enum import Enum

from ..base import BaseModel, db


class CriterioEsclusione(Enum):
    """In base a che cosa una persona toglie un avviso."""

    GRUPPO = "gruppo"  # `GruppoAvvisi.chiave`
    # I tratti di una sfida (`models/individual_match/avvisi.py`).
    SALA = "sala"  # `BilliardHall.id`
    GIORNO = "giorno"  # 0 = lunedì, nel fuso di chi riceve
    DISCIPLINA = "disciplina"  # `Discipline.value`
    GIOCATORE = "giocatore"  # `User.id` di chi propone


class PushSubscription(BaseModel):
    """Un browser che ha dato il permesso di ricevere avvisi.

    L'indirizzo (``endpoint``) lo assegna il servizio di push del browser
    (Google, Apple, Mozilla, Microsoft) e identifica il dispositivo: è unico, e
    se sullo stesso telefono entra un'altra persona la riga passa a lei. Le due
    chiavi cifrano il messaggio, che il servizio trasporta senza leggerlo.
    """

    __tablename__ = "push_subscription"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    endpoint = db.Column(db.Text, nullable=False, unique=True)
    p256dh = db.Column(db.String(120), nullable=False)
    auth = db.Column(db.String(40), nullable=False)

    def __repr__(self) -> str:
        return f"<PushSubscription {self.id} user={self.user_id}>"


class PushExclusion(BaseModel):
    """Un avviso che una persona non vuole sul telefono.

    Si salva ciò che si toglie, non ciò che si vuole: chi non ha scelto niente
    riceve tutto, e un tipo di notifica nuovo segue la scelta già fatta per il
    suo gruppo. Nell'app la notifica arriva comunque.
    """

    __tablename__ = "push_exclusion"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "criterio", "valore", name="uq_push_exclusion_scelta"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    #: Su che cosa si sceglie: un valore di `CriterioEsclusione`.
    criterio = db.Column(db.String(20), nullable=False)
    valore = db.Column(db.String(40), nullable=False)

    def __repr__(self) -> str:
        return f"<PushExclusion {self.user_id}: {self.criterio}={self.valore}>"
