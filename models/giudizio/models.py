"""Il giudizio di un giocatore su una gara conclusa (ADR-091).

Una riga per giocatore e per gara, con una di due forme:

* **un voto** da 1 a 5 bilie, più etichette facoltative prese da un
  vocabolario fisso (`EtichettaGiudizio`);
* **«la gara non si è giocata»**: niente voto, niente etichette.

L'unicità sta nello schema e non in un `if`: `UserMergeService` decide dallo
schema come spostare le righe quando due account si fondono, e un'unicità che
vivesse solo in Python gli sarebbe invisibile (CLAUDE.md, «Contare su un `if`
applicativo per l'unicità di una riga»). Anche la forma sta nello schema: un
voto fuori scala o una segnalazione con un voto sono rifiutati dal database.
"""

from __future__ import annotations

import json
from enum import Enum
from typing import List

from flask_babel import lazy_gettext as _l

from models.base import BaseModel, db


class EtichettaGiudizio(str, Enum):
    """Le etichette facoltative del giudizio: un vocabolario fisso.

    Il valore è quello che finisce su DB; il nome mostrato è `display_name`,
    tradotto. Niente testo libero, di proposito: un testo libero va moderato,
    e una frase cattiva su una persona è un problema che queste quattro parole
    non possono creare.
    """

    PUNTUALE = "puntuale"
    BEN_ORGANIZZATA = "ben_organizzata"
    TAVOLI_A_POSTO = "tavoli_a_posto"
    BEL_CLIMA = "bel_clima"

    @property
    def display_name(self) -> str:
        nomi = {
            EtichettaGiudizio.PUNTUALE: _l("Puntuale"),
            EtichettaGiudizio.BEN_ORGANIZZATA: _l("Ben organizzata"),
            EtichettaGiudizio.TAVOLI_A_POSTO: _l("Tavoli a posto"),
            EtichettaGiudizio.BEL_CLIMA: _l("Bel clima"),
        }
        return str(nomi[self])


class GiudizioGara(BaseModel):
    """Il giudizio di un giocatore su una gara: un voto, o una segnalazione."""

    __tablename__ = "giudizio_gara"

    id = db.Column(db.Integer, primary_key=True)
    gara_id = db.Column(
        db.Integer,
        db.ForeignKey("gara.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    #: Da 1 a 5; NULL quando il giocatore dice che la gara non si è giocata.
    voto = db.Column(db.Integer, nullable=True)
    #: «La gara non si è giocata».
    non_giocata = db.Column(db.Boolean, nullable=False, default=False)
    #: Le etichette scelte, come lista JSON di valori di `EtichettaGiudizio`.
    etichette_json = db.Column(db.Text, nullable=False, default="[]")

    gara = db.relationship("Gara")
    user = db.relationship("User")

    __table_args__ = (
        db.UniqueConstraint("gara_id", "user_id", name="uq_giudizio_gara_user"),
        db.CheckConstraint(
            # `voto IS NOT NULL` serve: in SQL un CHECK che vale NULL passa,
            # e senza la condizione un voto mancante sarebbe ammesso.
            "(non_giocata = 0 AND voto IS NOT NULL AND voto BETWEEN 1 AND 5) "
            "OR (non_giocata = 1 AND voto IS NULL)",
            name="ck_giudizio_gara_forma",
        ),
    )

    @property
    def etichette(self) -> List[EtichettaGiudizio]:
        """Le etichette scelte, nell'ordine del vocabolario.

        Un valore che il vocabolario non conosce più si salta invece di
        sollevare: la riga resta leggibile anche se un giorno una voce cambia.
        """
        try:
            valori = set(json.loads(self.etichette_json or "[]"))
        except (TypeError, ValueError):
            return []
        return [e for e in EtichettaGiudizio if e.value in valori]

    def __repr__(self) -> str:  # pragma: no cover - banale
        forma = "non giocata" if self.non_giocata else f"voto {self.voto}"
        return f"<GiudizioGara Gara#{self.gara_id} User#{self.user_id}: {forma}>"


class GaraContesa(BaseModel):
    """La contesa di una gara: l'avviso agli amministratori è partito.

    Una riga per gara, scritta quando le segnalazioni «non si è giocata»
    raggiungono la soglia. Serve a non mandare l'avviso due volte: il conto
    delle segnalazioni può scendere e risalire — la riassegnazione della
    partecipazione (ADR-048) cancella il giudizio dell'account sbagliato — e
    contare non basta a sapere se l'avviso è già partito.
    """

    __tablename__ = "gara_contesa"

    id = db.Column(db.Integer, primary_key=True)
    gara_id = db.Column(
        db.Integer,
        db.ForeignKey("gara.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    #: Quando gli amministratori sono stati avvisati.
    avvisata_at = db.Column(db.DateTime, nullable=False)


class GiudizioAttivazione(BaseModel):
    """Il momento in cui il giudizio dopo la gara è arrivato su questo database.

    Una riga sola (`id = 1`), scritta dalla migration che crea le tabelle del
    giudizio: la seconda esecuzione non la sposta. Si giudicano solo le gare
    concluse da quel momento in poi (ADR-091, decisione del committente del
    2026-12-20): una gara conclusa prima non chiede niente a nessuno.

    Il confine non è una data scritta nel codice perché ogni database —
    produzione, sviluppo, una copia — riceve la funzione in un momento suo.
    """

    __tablename__ = "giudizio_attivazione"

    id = db.Column(db.Integer, primary_key=True)
    attivato_at = db.Column(db.DateTime, nullable=False)
