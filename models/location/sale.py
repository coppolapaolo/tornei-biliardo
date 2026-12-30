"""Le regole delle sale, in un posto solo (ADR-102).

Una sala nuova la aggiunge chi organizza una gara, e si usa subito: nessuno la
deve approvare. Qui stanno le tre domande che prima ogni pagina si faceva da
sé, ognuna con il suo filtro:

* quali sale si possono **scegliere** in un modulo (`sale_attive`,
  `elenco_per_i_moduli`): tutte quelle attive;
* quali si mostrano **fra le vicine** (`fra_le_vicine`): quelle in cui si è
  giocato, più quelle verificate o aggiunte dall'amministratore;
* quale sala **indica un testo** scritto a mano (`trova_sala`): una sala è un
  nome più una città.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, List, Optional

from flask_babel import gettext as _

from models.base import db
from models.location.models import BilliardHall
from models.location.services import LocationService
from models.segnalazione.models import TipoContenuto
from models.segnalazione.visibilita import in_elenco
from models.user.models import User
from utils.geo import normalizza_nome_citta


def chiave_nome(nome: Optional[str]) -> str:
    """Il nome come si confronta: contano solo lettere e cifre.

    «Bingostar», «Bingo-Star» e «bingo star» sono la stessa sala. Gli accenti
    cadono come nei nomi delle città. La stessa chiave la calcola
    `static/js/campo_sala.js` mentre si scrive.
    """
    return normalizza_nome_citta(nome).replace(" ", "")


# ── scegliere una sala ──────────────────────────────────────────────────────


@dataclass(frozen=True)
class SalaInElenco:
    """Una voce dell'elenco delle sale in un modulo."""

    id: int
    etichetta: str
    citta: str
    tavoli: int


def sale_attive() -> List[BilliardHall]:
    """Le sale che si possono scegliere, per nome."""
    return (
        BilliardHall.query.filter_by(is_active=True)
        .filter(in_elenco(TipoContenuto.SALA, BilliardHall.id))
        .order_by(BilliardHall.name, BilliardHall.id)
        .all()
    )


def _nome_e_citta(sala: BilliardHall) -> str:
    return f"{sala.name} ({sala.city})" if sala.city else sala.name


def elenco_per_i_moduli() -> List[SalaInElenco]:
    """Le sale da proporre mentre si scrive.

    Due sale con lo stesso nome si distinguono dalla città: solo loro la
    portano nell'etichetta, e `trova_sala` la sa rileggere.
    """
    sale = sale_attive()
    quante = Counter(chiave_nome(s.name) for s in sale)
    return [
        SalaInElenco(
            id=s.id,
            etichetta=(_nome_e_citta(s) if quante[chiave_nome(s.name)] > 1 else s.name),
            citta=s.city or "",
            tavoli=s.number_of_tables or 0,
        )
        for s in sale
    ]


def trova_sala(testo: Optional[str], citta: Optional[str] = None):
    """La sala indicata da ``testo``, o None se non c'è.

    ``testo`` è un nome o un'etichetta di `elenco_per_i_moduli`. Con la città
    vale la sala di quella città o, se manca, una con lo stesso nome che non
    ne ha ancora una. Senza città vale la prima con quel nome. Fra due sale
    uguali vince quella attiva.
    """
    chiave = chiave_nome(testo)
    if not chiave:
        return None
    omonime = [
        s
        for s in BilliardHall.query.order_by(
            BilliardHall.is_active.desc(), BilliardHall.id
        )
        if chiave in (chiave_nome(s.name), chiave_nome(_nome_e_citta(s)))
    ]
    # «Stella Udine» è prima la sala che si chiama così, poi la Stella di Udine.
    omonime.sort(key=lambda s: chiave_nome(s.name) != chiave)
    dove = normalizza_nome_citta(citta)
    if not dove:
        return omonime[0] if omonime else None
    for cercata in (dove, ""):
        for sala in omonime:
            if normalizza_nome_citta(sala.city) == cercata:
                return sala
    return None


def verifica_nome_e_citta(
    nome: str, citta: Optional[str], sala: Optional[BilliardHall] = None
) -> None:
    """Solleva `ValueError` se un'altra sala attiva ha quel nome in quella città.

    ``sala`` è quella che si sta correggendo: se nome e città restano i suoi
    non c'è niente da controllare, così un doppione nato prima di questa regola
    si può ancora correggere.
    """
    chiave = (chiave_nome(nome), normalizza_nome_citta(citta))
    if sala is not None and chiave == (
        chiave_nome(sala.name),
        normalizza_nome_citta(sala.city),
    ):
        return
    for altra in sale_attive():
        if altra is not sala and chiave == (
            chiave_nome(altra.name),
            normalizza_nome_citta(altra.city),
        ):
            raise ValueError(
                _(
                    "C'è già una sala con questo nome in questa città: %(nome)s.",
                    nome=altra.name,
                )
            )


# ── la sala scritta in un modulo di gara ────────────────────────────────────


@dataclass(frozen=True)
class SalaIndicata:
    """La sala che un modulo indica; ``nuova`` se è nata adesso."""

    sala: BilliardHall
    nuova: bool = False


def trova_o_aggiungi(
    nome: Optional[str],
    citta: Optional[str],
    tavoli: Optional[str],
    autore_id: int,
) -> Optional[SalaIndicata]:
    """La sala con quel nome in quella città, aggiunta se non c'è ancora.

    None se il nome è vuoto. La sala nuova è attiva da subito. Una sala che
    c'era già ma non aveva la città prende quella indicata adesso: senza, le
    sue gare non hanno un posto sulla mappa.
    """
    pulito = " ".join((nome or "").split())
    if not pulito:
        return None
    sala = trova_sala(pulito, citta)
    if sala is not None:
        if citta and not sala.city:
            LocationService.update_billiard_hall(
                sala.id, autore=db.session.get(User, autore_id), city=citta
            )
        return SalaIndicata(sala)

    from models.competition.models import Gara

    nomi_dei_tavoli = Gara.parse_tables_input(tavoli) if tavoli else None
    # «3» è un numero di tavoli, «2,3,5» sono i loro nomi.
    elencati = bool(tavoli) and not str(tavoli).strip().isdigit()
    nuova = LocationService.create_billiard_hall(
        name=pulito,
        city=citta,
        added_by_id=autore_id,
        number_of_tables=len(nomi_dei_tavoli) if nomi_dei_tavoli else None,
        table_names=nomi_dei_tavoli if elencati else None,
    )
    return SalaIndicata(nuova, nuova=True)


# ── le sale vicine ──────────────────────────────────────────────────────────


def fra_le_vicine() -> Any:
    """Condizione SQL: la sala si mostra fra quelle vicine.

    Una sala aggiunta da un utente ci entra quando ci si è giocato. Prima si
    vede solo la sua gara. Quelle verificate e quelle aggiunte
    dall'amministratore, che non hanno `added_by_id`, ci stanno da subito.
    """
    return db.and_(
        BilliardHall.is_active.is_(True),
        in_elenco(TipoContenuto.SALA, BilliardHall.id),
        db.or_(
            BilliardHall.verified.is_(True),
            BilliardHall.added_by_id.is_(None),
            ci_si_gioca(),
        ),
    )


def ci_si_gioca() -> Any:
    """Condizione SQL: nella sala c'è stata una gara conclusa, o una sfida
    confermata (ADR-083)."""
    from models.campionato.models import Campionato
    from models.certificazione import VISTA_PREDEFINITA, sfide_della_vista
    from models.competition.models import Gara
    from models.individual_match.models import IndividualMatch
    from models.status_enum import GaraStatus

    # La sala di una gara è la sua o, se manca, quella del campionato.
    sala_della_gara = db.func.coalesce(
        Gara.billiard_hall_id, Campionato.default_venue_id
    )
    con_una_gara = (
        db.session.query(sala_della_gara)
        .select_from(Gara)
        .outerjoin(Campionato, Campionato.id == Gara.campionato_id)
        .filter(
            Gara.status == GaraStatus.COMPLETED.value,
            Gara.is_prova.is_(False),
            Gara.deleted_at.is_(None),
            sala_della_gara.isnot(None),
        )
    )
    con_una_sfida = db.session.query(IndividualMatch.billiard_hall_id).filter(
        IndividualMatch.billiard_hall_id.isnot(None),
        sfide_della_vista(VISTA_PREDEFINITA),
    )
    return db.or_(BilliardHall.id.in_(con_una_gara), BilliardHall.id.in_(con_una_sfida))
