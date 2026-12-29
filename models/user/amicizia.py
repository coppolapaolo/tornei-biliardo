"""L'amicizia fra due giocatori: una richiesta e la sua risposta (ADR-122)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from ..base import BaseModel, db


class StatoAmicizia(Enum):
    IN_ATTESA = "in_attesa"
    ACCETTATA = "accettata"
    RIFIUTATA = "rifiutata"


class Amicizia(BaseModel):
    """Una riga per coppia di persone, chiunque dei due abbia chiesto.

    Il verso conta solo finché non c'è una risposta, e dopo un no: può
    richiedere solo chi ha rifiutato, cioè ``destinatario``. Accettata, vale
    allo stesso modo per tutti e due.
    """

    __tablename__ = "amicizia"

    id = db.Column(db.Integer, primary_key=True)
    richiedente_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    destinatario_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False, index=True
    )
    stato = db.Column(
        db.String(12), nullable=False, default=StatoAmicizia.IN_ATTESA.value
    )
    #: Quando è arrivato il sì o il no.
    risposta_il = db.Column(db.DateTime, nullable=True)

    richiedente = db.relationship("User", foreign_keys=[richiedente_id])
    destinatario = db.relationship("User", foreign_keys=[destinatario_id])

    __table_args__ = (
        db.CheckConstraint(
            "richiedente_id != destinatario_id", name="ck_amicizia_due_persone"
        ),
        # Unica **senza verso**: se i due si chiedono a vicenda resta una riga.
        db.Index(
            "uq_amicizia_coppia",
            db.func.min(richiedente_id, destinatario_id),
            db.func.max(richiedente_id, destinatario_id),
            unique=True,
        ),
    )

    @property
    def is_accettata(self) -> bool:
        return self.stato == StatoAmicizia.ACCETTATA.value

    def altro(self, user_id: int) -> Any:
        """L'altra persona della coppia."""
        if user_id == self.richiedente_id:
            return self.destinatario
        return self.richiedente

    def altro_id(self, user_id: int) -> int:
        if user_id == self.richiedente_id:
            return self.destinatario_id
        return self.richiedente_id
