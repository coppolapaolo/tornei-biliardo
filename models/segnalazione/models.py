"""La segnalazione di un contenuto: che cosa, chi, perché, quando (ADR-109)."""

from __future__ import annotations

from enum import Enum

from flask_babel import gettext as _

from models.base import BaseModel, db


class TipoContenuto(str, Enum):
    """Che cosa si può segnalare. Il valore sta in colonna e nell'indirizzo."""

    SALA = "sala"
    GARA = "gara"
    ESERCIZIO = "esercizio"
    NOME = "nome"


class Motivo(str, Enum):
    """Perché si segnala. Quali valgono per quale contenuto lo dice `regole.py`."""

    NON_ESISTE = "non_esiste"
    OFFENSIVO = "offensivo"
    NON_BILIARDO = "non_biliardo"
    ALTRA_PERSONA = "altra_persona"
    DATI_SBAGLIATI = "dati_sbagliati"
    ILLEGALE = "illegale"

    @property
    def display_name(self) -> str:
        return {
            Motivo.NON_ESISTE: _("Non esiste, è inventata"),
            Motivo.OFFENSIVO: _("È offensivo o fuori posto"),
            Motivo.NON_BILIARDO: _("Non è un esercizio di biliardo"),
            Motivo.ALTRA_PERSONA: _("Si spaccia per un'altra persona"),
            Motivo.DATI_SBAGLIATI: _("I dati sono sbagliati"),
            Motivo.ILLEGALE: _("È illegale"),
        }[self]


class SegnalazioneContenuto(BaseModel):
    """Una persona segnala un contenuto, una volta sola.

    L'unicità è nello schema: chi ha già segnalato non conta di nuovo la
    seconda volta, e la fusione di due account (`UserMergeService`) la vede.
    ``user_id`` è vuoto quando segnala chi non ha un account, cosa ammessa solo
    per «È illegale».
    """

    __tablename__ = "segnalazione_contenuto"

    id = db.Column(db.Integer, primary_key=True)
    #: Un valore di `TipoContenuto`; con `contenuto_id` dice che cosa.
    tipo = db.Column(db.String(20), nullable=False)
    contenuto_id = db.Column(db.Integer, nullable=False)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    motivo = db.Column(db.String(20), nullable=False)
    #: Che cosa non va, con le parole di chi segnala. Facoltativo.
    testo = db.Column(db.Text, nullable=True)
    #: Quando il contenuto è stato corretto o rimesso in vista. Da allora la
    #: segnalazione non conta più.
    chiusa_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint(
            "tipo", "contenuto_id", "user_id", name="uq_segnalazione_persona_contenuto"
        ),
    )
