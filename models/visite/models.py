"""I conteggi delle visite (ADR-126)."""

from __future__ import annotations

from models.base import BaseModel, db


class VisiteDelGiorno(BaseModel):
    """Quante visite in un giorno, da una provenienza, su una pagina d'ingresso.

    Solo conteggi: da qui non si risale a nessuno.
    """

    __tablename__ = "visite_del_giorno"
    __table_args__ = (
        db.UniqueConstraint(
            "giorno",
            "provenienza",
            "endpoint",
            "oggetto_id",
            name="uq_visite_del_giorno",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    #: In ora italiana, come i giorni dei KPI.
    giorno = db.Column(db.Date, nullable=False)
    #: Un valore di `Provenienza`.
    provenienza = db.Column(db.String(20), nullable=False)
    endpoint = db.Column(db.String(80), nullable=False)
    #: La gara o il campionato della pagina; 0 se di nessuno, perché un NULL
    #: sfuggirebbe al vincolo.
    oggetto_id = db.Column(db.Integer, nullable=False, default=0)
    visite = db.Column(db.Integer, nullable=False)

    def __repr__(self) -> str:
        return f"<VisiteDelGiorno {self.giorno} {self.endpoint}: {self.visite}>"
