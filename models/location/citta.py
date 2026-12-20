"""L'elenco offline delle città (ADR-088).

Una riga per comune italiano, caricata dalla migration
``20261220_citta_e_zona`` dal file ``data/geonames/citta_it.tsv`` (GeoNames,
CC BY 4.0). Serve a due cose sole: cercare una città mentre si scrive e
trovare la città più vicina alla posizione del telefono. Le coordinate sono
quelle **della città**, mai di una persona (ADR-034).

La chiave primaria è il ``geonameid``: stabile fra un dump e l'altro, quindi
``User.home_city_id`` resta valido quando l'elenco si ricarica.
"""

from __future__ import annotations

from typing import Optional

from ..base import BaseModel, db


class Citta(BaseModel):
    """Un comune, con le coordinate del suo centro."""

    __tablename__ = "citta"

    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    nome = db.Column(db.String(120), nullable=False)
    # Minuscolo, senza accenti né apostrofi (`utils.geo.normalizza_nome_citta`):
    # è ciò su cui cerca la ricerca mentre si scrive.
    chiave = db.Column(db.String(120), nullable=False, index=True)
    provincia = db.Column(db.String(3), nullable=True)
    regione = db.Column(db.String(60), nullable=True)
    # Codice ISO del paese. Per ora solo "IT" (ADR-088): la colonna c'è perché
    # il giorno in cui si aggiunge un paese non serva cambiare lo schema.
    paese = db.Column(db.String(2), nullable=False, default="IT")
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    popolazione = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (db.Index("ix_citta_lat_lng", "latitude", "longitude"),)

    @property
    def etichetta(self) -> str:
        """«Bologna (BO)»: il nome con la sigla, che distingue gli omonimi."""
        return f"{self.nome} ({self.provincia})" if self.provincia else self.nome

    def come_dict(
        self, sale: int = 0, giocatori: Optional[int] = None, gare: int = 0
    ) -> dict:
        """La forma che la ricerca manda al browser."""
        return {
            "id": self.id,
            "nome": self.nome,
            "provincia": self.provincia or "",
            "regione": self.regione or "",
            "sale": sale,
            "giocatori": giocatori,
            "gare": gare,
        }

    def __repr__(self) -> str:  # pragma: no cover - debug
        return f"<Citta {self.id} {self.etichetta}>"
