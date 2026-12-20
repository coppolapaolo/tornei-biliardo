"""Il modulo della gara singola: Semplice o Completo (ADR-090).

Il modulo semplice **precompila soltanto**: chiede cinque cose (quando, dove,
disciplina, formato, distanza), lascia a tutto il resto i valori di partenza
del modulo completo e invia lo stesso modulo, che passa dallo stesso parser
(`GaraFormParser`) e dagli stessi controlli. Non è una seconda strada di
creazione: è lo stesso principio dei preset (ADR-082).

Qui vivono le sole regole del modulo semplice che non sono valori di un campo:

* quale modulo si apre (`modulo_di_partenza`), e dove si ricorda la scelta
  (`User.modulo_gara`, sul DB: si ritrova su un altro telefono);
* i due formati che offre, coi loro limiti di iscritti (`FORMATI_SEMPLICI`);
* il nome della gara, che il modulo semplice non chiede (`nome_composto`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Any, Optional

from flask_babel import format_date, gettext as _
from sqlalchemy import func, or_, select

from models.base import db
from models.matchmaking.configuration import MatchmakingStrategy, minimum_players_for
from models.status_enum import Discipline
from models.transaction.manager import transactional


class ModuloGara(str, Enum):
    """Le due forme del modulo della gara singola."""

    SEMPLICE = "semplice"
    COMPLETA = "completa"

    @classmethod
    def normalize(cls, valore: Any) -> Optional["ModuloGara"]:
        """Il membro per un valore qualunque; `None` sull'ignoto."""
        try:
            return cls(str(valore or "").strip().lower())
        except ValueError:
            return None


@dataclass(frozen=True)
class FormatoSemplice:
    """Un formato del modulo semplice e i limiti di iscritti che porta."""

    strategia: MatchmakingStrategy
    min_iscritti: int
    max_iscritti: int


#: Il minimo di iscritti del girone del semplice.
GIRONE_SEMPLICE_MIN = 3

#: I due formati del modulo semplice, nell'ordine in cui si mostrano.
#:
#: * **Girone all'italiana** — «tutti contro tutti, da 3 a 8 giocatori»: il
#:   minimo è il più piccolo girone che il dominio accetta
#:   (`RoundRobinStrategy.min_players`; con 3 giocatori si giocano 3 turni e
#:   ognuno riposa una volta, SPECIFICHE.md «Strategia di abbinamento»). Il
#:   modulo completo continua a partire da `DEFAULT_MIN_PARTICIPANTS`: il 3 è
#:   una scelta del semplice, decisa dal committente il 2026-12-20.
#: * **Eliminazione diretta** — «chi perde esce, da 4 a 32 giocatori»: il
#:   minimo è il pavimento del formato (`minimum_players_for`, cioè il
#:   tabellone più piccolo), il massimo i posti del tabellone.
FORMATI_SEMPLICI: tuple[FormatoSemplice, ...] = (
    FormatoSemplice(
        strategia=MatchmakingStrategy.ROUND_ROBIN,
        min_iscritti=GIRONE_SEMPLICE_MIN,
        max_iscritti=8,
    ),
    FormatoSemplice(
        strategia=MatchmakingStrategy.DIRECT_ELIMINATION,
        min_iscritti=minimum_players_for(MatchmakingStrategy.DIRECT_ELIMINATION.value),
        max_iscritti=32,
    ),
)

#: Le discipline del modulo semplice, nell'ordine della tavola.
DISCIPLINE_SEMPLICI: tuple[Discipline, ...] = (
    Discipline.NINE_BALL,
    Discipline.EIGHT_BALL,
    Discipline.TEN_BALL,
)

#: La distanza da cui parte il contatore del modulo semplice: «al 5».
DISTANZA_SEMPLICE = 5


def ha_gia_creato_una_gara(user_id: int) -> bool:
    """Se l'utente ha già creato almeno una gara vera.

    Conta le gare singole che dirige e le gare dei campionati che dirige. Le
    competizioni di prova (ADR-058) non contano: si fanno proprio per
    imparare.
    """
    from models.campionato.models import Campionato
    from models.competition.models import Gara
    from models.user.models import DirectorAssignment

    campionati_diretti = select(DirectorAssignment.entity_id).where(
        DirectorAssignment.user_id == user_id,
        DirectorAssignment.entity_type == "campionato",
    )
    campionati_veri = select(Campionato.id).where(
        Campionato.id.in_(campionati_diretti),
        Campionato.is_prova.is_(False),
    )
    quante = db.session.execute(
        select(func.count(Gara.id)).where(
            Gara.is_prova.is_(False),
            or_(
                Gara.director_id == user_id,
                Gara.campionato_id.in_(campionati_veri),
            ),
        )
    ).scalar_one()
    return quante > 0


def modulo_di_partenza(user: Any) -> ModuloGara:
    """Il modulo che si apre: la scelta ricordata, altrimenti dall'esperienza.

    Chi non ha mai scelto parte dal completo se ha già creato una gara, dal
    semplice altrimenti.
    """
    scelto = ModuloGara.normalize(getattr(user, "modulo_gara", None))
    if scelto is not None:
        return scelto
    if ha_gia_creato_una_gara(user.id):
        return ModuloGara.COMPLETA
    return ModuloGara.SEMPLICE


@transactional(domain="user")
def ricorda_modulo(user: Any, valore: Any) -> ModuloGara:
    """Salva sull'utente il modulo scelto. Un valore ignoto si rifiuta."""
    modulo = ModuloGara.normalize(valore)
    if modulo is None:
        raise ValueError(_("Modulo sconosciuto: %(v)s", v=valore))
    if user.modulo_gara != modulo.value:
        user.modulo_gara = modulo.value
    return modulo


def nome_composto(disciplina: Any, giorno: date) -> str:
    """Il nome della gara del modulo semplice: «Palla 9 del 12 agosto».

    Da disciplina e data, nella lingua di chi crea la gara (è lui a vederlo
    per primo, e lo può cambiare dalla modifica).
    """
    membro = Discipline.normalize(disciplina)
    nome_disciplina = membro.display_name if membro else str(disciplina)
    return _(
        "%(disciplina)s del %(data)s",
        disciplina=nome_disciplina,
        data=format_date(giorno, "d MMMM"),
    )
