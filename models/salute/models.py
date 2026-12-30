"""Che cosa si salva sulla salute del sito (ADR-127)."""

from __future__ import annotations

from models.base import BaseModel, db

#: La riga di `TempiDelGiorno` che riassume tutte le pagine.
TUTTE = ""


class TempiDelGiorno(BaseModel):
    """Quanto si è aspettato in un giorno, su una pagina o su tutte."""

    __tablename__ = "tempi_del_giorno"
    __table_args__ = (
        db.UniqueConstraint("giorno", "endpoint", name="uq_tempi_del_giorno"),
    )

    id = db.Column(db.Integer, primary_key=True)
    giorno = db.Column(db.Date, nullable=False)
    #: `TUTTE` per il riassunto del giorno.
    endpoint = db.Column(db.String(80), nullable=False)
    richieste = db.Column(db.Integer, nullable=False)
    #: Quante hanno superato il limite di due secondi.
    lente = db.Column(db.Integer, nullable=False)
    #: In secondi.
    mediana = db.Column(db.Float, nullable=False)
    #: Una richiesta su venti ha aspettato di più.
    p95 = db.Column(db.Float, nullable=False)

    def __repr__(self) -> str:
        return f"<TempiDelGiorno {self.giorno} {self.endpoint}: {self.mediana}>"


class ErroriDelGiorno(BaseModel):
    """Quante volte in un giorno una pagina ha risposto con un errore."""

    __tablename__ = "errori_del_giorno"
    __table_args__ = (
        db.UniqueConstraint(
            "giorno", "stato", "endpoint", "da_endpoint", name="uq_errori_del_giorno"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    giorno = db.Column(db.Date, nullable=False)
    stato = db.Column(db.Integer, nullable=False)
    #: Vuoto se l'indirizzo non è di nessuna pagina.
    endpoint = db.Column(db.String(80), nullable=False, default="")
    #: La nostra pagina da cui si veniva; vuoto se da fuori.
    da_endpoint = db.Column(db.String(80), nullable=False, default="")
    volte = db.Column(db.Integer, nullable=False)

    def __repr__(self) -> str:
        return f"<ErroriDelGiorno {self.giorno} {self.stato} {self.endpoint}>"


class MancataConsegna(BaseModel):
    """Un'email o un avviso sul telefono che non è partito. Non dice a chi."""

    __tablename__ = "mancata_consegna"

    id = db.Column(db.Integer, primary_key=True)
    #: Un valore di `Canale`.
    canale = db.Column(db.String(10), nullable=False)
    motivo = db.Column(db.String(80), nullable=False)

    def __repr__(self) -> str:
        return f"<MancataConsegna {self.canale}: {self.motivo}>"
