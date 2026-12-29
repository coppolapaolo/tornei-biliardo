"""La sezione «Partite»: i conti sulle voci di un giocatore.

Funzioni pure: ricevono le voci già scelte, dalla più recente, e i passi
dell'Elo per partita.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from flask_babel import format_date
from flask_babel import gettext as _

from models.grafici.filo import Filo, filo
from models.grafici.sciame import Fatto, Sciame, sciame
from models.partite.conteggio import Esiti
from models.partite.voce import MatchEntry
from models.rating.rack_engine import probabilita_rack
from models.rating.storia import Passo
from models.statistiche.domanda import MIN_PARTITE
from models.status_enum import Discipline

#: Quante partite sta nella striscia delle ultime.
ULTIME = 10
#: Quanti avversari si elencano.
AVVERSARI = 5
#: Entro quanti punti di Elo due giocatori sono «alla pari».
ALLA_PARI = 50
#: Fin dove arriva il disegno: si allarga con le partite, fra questi due
#: limiti. Oltre il secondo le bilie stanno tutte sull'ultima colonna.
DIFFERENZA_MINIMA = 100
DIFFERENZA_MASSIMA = 250

Passi = Mapping[Tuple[str, int], Passo]

#: Quanto sposta un testa a testa ogni esito.
PASSO_DELL_ESITO = {"won": 1, "lost": -1, "tie": 0}


@dataclass(frozen=True)
class Avversario:
    id: int
    nome: str
    esiti: Esiti
    ultima: date
    filo: Filo


@dataclass(frozen=True)
class PerDisciplina:
    disciplina: Optional[Discipline]
    nome: str
    esiti: Esiti


@dataclass(frozen=True)
class Fascia:
    """Gli avversari di una forza: i risultati, e i triangoli contro le attese."""

    nome: str
    esiti: Esiti
    vinti: int
    giocati: int
    attesi: float

    @property
    def quota(self) -> int:
        return round(self.vinti / self.giocati * 100) if self.giocati else 0

    @property
    def quota_attesa(self) -> int:
        return round(self.attesi / self.giocati * 100) if self.giocati else 0


@dataclass(frozen=True)
class PerForza:
    sciame: Sciame
    fasce: List[Fascia]


@dataclass(frozen=True)
class Partite:
    esiti: Esiti
    in_gara: int
    sfide: int
    #: Dalla più vecchia: l'ultima giocata sta a destra.
    ultime: List[MatchEntry]
    ultimo_triangolo: Esiti
    per_forza: Optional[PerForza]
    avversari: List[Avversario]
    discipline: List[PerDisciplina]


def sezione_partite(
    voci: Sequence[MatchEntry],
    passi: Passi,
    giorno_di: Callable[[MatchEntry], date],
) -> Partite:
    sfide = sum(1 for v in voci if v.source == "individual")
    return Partite(
        esiti=esiti(voci),
        in_gara=len(voci) - sfide,
        sfide=sfide,
        ultime=list(reversed([v for v in voci if not v.is_trio][:ULTIME])),
        ultimo_triangolo=esiti(finite_all_ultimo(voci)),
        per_forza=per_forza(voci, passi, giorno_di),
        avversari=avversari(voci, giorno_di)[:AVVERSARI],
        discipline=per_disciplina(voci),
    )


def esiti(voci: Sequence[MatchEntry]) -> Esiti:
    return Esiti(
        vinte=sum(1 for v in voci if v.outcome == "won"),
        perse=sum(1 for v in voci if v.outcome == "lost"),
        pari=sum(1 for v in voci if v.outcome == "tie"),
    )


def finite_all_ultimo(voci: Sequence[MatchEntry]) -> List[MatchEntry]:
    """Le partite finite con un triangolo di scarto.

    Conta il punteggio, vantaggio dell'handicap compreso: a 5-4 l'ultimo
    triangolo ha deciso, chiunque fosse partito avanti. Fuori le partite a set,
    dove il punteggio conta i set, e quelle a tre.
    """
    return [
        v
        for v in voci
        if not (v.is_multi_set or v.is_trio)
        and v.my_score is not None
        and v.opponent_score is not None
        and abs(v.my_score - v.opponent_score) == 1
    ]


def avversari(
    voci: Sequence[MatchEntry], giorno_di: Callable[[MatchEntry], date]
) -> List[Avversario]:
    """Gli avversari a due, dal più affrontato."""
    gruppi: Dict[int, List[MatchEntry]] = {}
    for voce in voci:
        if len(voce.opponent_ids) == 1 and not voce.is_trio:
            gruppi.setdefault(voce.opponent_ids[0], []).append(voce)
    elenco = [
        Avversario(
            id=id_,
            nome=gruppo[0].opponents[0],
            esiti=esiti(gruppo),
            ultima=giorno_di(gruppo[0]),
            filo=filo([PASSO_DELL_ESITO[v.outcome] for v in reversed(gruppo)]),
        )
        for id_, gruppo in gruppi.items()
    ]
    return sorted(elenco, key=lambda a: a.esiti.giocate, reverse=True)


def per_disciplina(voci: Sequence[MatchEntry]) -> List[PerDisciplina]:
    """Una voce per disciplina, nell'ordine dell'enum; le ignote in fondo."""
    gruppi: Dict[Optional[Discipline], List[MatchEntry]] = {}
    for voce in voci:
        gruppi.setdefault(Discipline.normalize(voce.discipline), []).append(voce)
    ordine: List[Optional[Discipline]] = [*Discipline, None]
    return [
        PerDisciplina(
            disciplina=disciplina,
            nome=disciplina.display_name if disciplina else _("Non indicata"),
            esiti=esiti(gruppi[disciplina]),
        )
        for disciplina in ordine
        if disciplina in gruppi
    ]


def per_forza(
    voci: Sequence[MatchEntry],
    passi: Passi,
    giorno_di: Callable[[MatchEntry], date],
) -> Optional[PerForza]:
    """Le partite secondo l'Elo dell'avversario **quel giorno**.

    Entrano solo le partite che hanno mosso l'Elo: un forfait o un handicap fra
    categorie diverse non dicono chi è più forte (ADR-049).
    """
    misurate = [
        (voce, passo.avversario - passo.prima, passo)
        for voce in reversed(voci)
        if (passo := passi.get((voce.source, voce.match_id))) is not None
        and passo.avversario is not None
        and voce.outcome != "tie"
    ]
    if len(misurate) < MIN_PARTITE:
        return None
    return PerForza(
        sciame=sciame(
            [
                Fatto(
                    misura=differenza,
                    sopra=voce.outcome == "won",
                    testo=_racconto(voce, differenza, giorno_di(voce)),
                )
                for voce, differenza, _passo in misurate
            ],
            estremo=_estremo([differenza for _v, differenza, _p in misurate]),
            soglia=ALLA_PARI,
        ),
        fasce=[
            _fascia(nome, [m for m in misurate if nella_fascia(m[1])])
            for nome, nella_fascia in (
                (_("Meno forti"), lambda d: d < -ALLA_PARI),
                (_("Alla pari"), lambda d: abs(d) <= ALLA_PARI),
                (_("Più forti"), lambda d: d > ALLA_PARI),
            )
        ],
    )


def _estremo(differenze: Sequence[float]) -> float:
    piu_grande = max(abs(differenza) for differenza in differenze)
    return min(DIFFERENZA_MASSIMA, max(DIFFERENZA_MINIMA, piu_grande))


def _fascia(nome: str, misurate: Sequence[Tuple[MatchEntry, float, Passo]]) -> Fascia:
    giocati = [v.racks_won + v.racks_lost for v, _d, _p in misurate]
    return Fascia(
        nome=nome,
        esiti=esiti([voce for voce, _d, _p in misurate]),
        vinti=sum(voce.racks_won for voce, _d, _p in misurate),
        giocati=sum(giocati),
        # La stessa probabilità con cui il motore muove l'Elo (ADR-052): è sul
        # singolo triangolo, quindi anche le attese sono in triangoli.
        attesi=sum(
            quanti * probabilita_rack(0, differenza)
            for quanti, (_v, differenza, _p) in zip(giocati, misurate)
        ),
    )


def _racconto(voce: MatchEntry, differenza: float, giorno: date) -> str:
    con_segno = f"{round(differenza):+d}"
    return _(
        "%(giorno)s, %(nome)s: %(mio)s–%(suo)s, Elo %(differenza)s",
        giorno=format_date(giorno, "d MMM y"),
        nome=voce.opponents[0] if voce.opponents else "",
        mio=voce.my_score,
        suo=voce.opponent_score,
        differenza=con_segno,
    )
