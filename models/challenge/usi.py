"""Gli usi di un esercizio fuori dal catalogo (ADR-098).

Un esercizio si prova anche in gara, al posto della X e negli esami. Il
catalogo deve tenerne conto (quanti l'hanno provato, che cosa mostra lo
storico, quali prove non può toccare) senza conoscere quei domini: ognuno
descrive il proprio uso con una sottoclasse di ``UsoDegliEsercizi``, e
``models/__init__.py`` le registra tutte.

Se un esercizio è usato da qualche parte lo dice invece lo schema
(``e_usato``): così vale anche per una tabella aggiunta domani.
"""

from __future__ import annotations

from typing import Any, Collection, Dict, List, NamedTuple, Optional, Set, Tuple

from sqlalchemy import exists, select

from ..base import db
from .models import Challenge

#: Le tabelle che descrivono l'esercizio e spariscono con lui. Ogni altra
#: chiave esterna verso ``challenge`` è un uso.
_TABELLE_DELL_ESERCIZIO = {
    "challenge_category",
    "challenge_favorite",
    "challenge_rating",
    "challenge_variant",
}


class ProveDiGiocatore(NamedTuple):
    """Quante prove concluse ha un giocatore su un esercizio."""

    challenge_id: int
    user_id: int
    quante: int


class UsoDegliEsercizi:
    """Che cosa fa degli esercizi un altro dominio.

    I default dicono «niente»: una sottoclasse ridefinisce solo ciò che la
    riguarda.
    """

    #: Se le sue prove sono allenamento: contano fra chi ha provato
    #: l'esercizio, e quindi può votarlo. Un esame è una valutazione, e no.
    e_allenamento: bool = True

    def prove_concluse(self, challenge_ids: Collection[int]) -> List[ProveDiGiocatore]:
        """Le prove concluse tenute in tabelle proprie, non in quelle del catalogo."""
        return []

    def voci_di_storico(self, user_id: int) -> List[Dict[str, Any]]:
        """Le stesse prove come le mostra lo storico (``voce_di_storico``)."""
        return []

    def prove_vincolate(self, user_id: int) -> Dict[int, Optional[str]]:
        """Le ``ChallengeAttempt`` del giocatore che valgono qui, col nome della gara.

        Stanno fra le prove del catalogo ma non sono sue: da lì non si
        chiudono, non si annullano e non si riprendono.
        """
        return {}

    def esercizio_ritirato(self, challenge: Challenge) -> None:
        """L'esercizio non si propone più: chi l'aveva scelto si regola."""


_usi: Tuple[UsoDegliEsercizi, ...] = ()


def registra_usi(*usi: UsoDegliEsercizi) -> None:
    """Dichiara gli usi dell'applicazione. La chiama ``models/__init__.py``."""
    global _usi
    _usi = usi


def usi_registrati() -> Tuple[UsoDegliEsercizi, ...]:
    return _usi


def prove_vincolate(user_id: int) -> Dict[int, Optional[str]]:
    """Le prove del giocatore che appartengono a una gara, in tutti gli usi."""
    vincolate: Dict[int, Optional[str]] = {}
    for uso in _usi:
        vincolate.update(uso.prove_vincolate(user_id))
    return vincolate


def giocatori_in_allenamento(challenge_ids: Set[int]) -> List[ProveDiGiocatore]:
    """Chi si è allenato su questi esercizi fuori dal catalogo."""
    return [
        prove
        for uso in _usi
        if uso.e_allenamento
        for prove in uso.prove_concluse(challenge_ids)
    ]


def ritira(challenge: Challenge) -> None:
    """Avvisa ogni uso che l'esercizio è uscito dal catalogo."""
    for uso in _usi:
        uso.esercizio_ritirato(challenge)


def e_usato(challenge_id: int) -> bool:
    """Se qualcosa si romperebbe cancellando davvero l'esercizio.

    Si legge dallo schema, come fa ``UserMergeService``: un elenco scritto a
    mano ha già dimenticato cinque posti (l'esercizio della X, quello dello
    spareggio, esami, schede e obiettivi), e lì la cancellazione toglieva la
    riga o azzerava la scelta.
    """
    chiavi = (
        colonna
        for tabella in db.metadata.sorted_tables
        if tabella.name not in _TABELLE_DELL_ESERCIZIO
        for colonna in tabella.columns
        if colonna.references(Challenge.__table__.c.id)
    )
    return any(
        db.session.scalar(select(exists().where(colonna == challenge_id)))
        for colonna in chiavi
    )
