"""La sezione «Direzioni»: le gare di chi le organizza, viste dal suo lato.

Conta le gare **concluse** di cui la persona è titolare, le stesse di «Gare
dirette» nel profilo. Gli iscritti sono quelli rimasti dentro: chi era ancora in
lista d'attesa non c'è mai stato. Le finali dei playoff hanno solo invitati,
quindi non dicono niente né su chi torna né su quando ci si iscrive.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from itertools import accumulate
from statistics import median
from typing import Collection, Dict, FrozenSet, List, Optional, Sequence, Tuple

from flask_babel import format_date
from flask_babel import gettext as _
from flask_babel import ngettext

from models.grafici.anticipo import Anticipo, anticipo
from models.grafici.colonne import Colonne, Pila, colonne
from models.grafici.linea import Campione, Linea, linea
from models.grafici.serate import QuadranteSerate, quadrante_serate

#: Quante gare entrano nelle colonne e quante serate nel quadrante.
ULTIME_GARE = 12
ULTIME_SERATE = 8
#: Con meno iscritti da seguire si mostrano i conti e non la percentuale.
MIN_ISCRITTI = 5
#: Sotto questo numero di serate non si dice quanto durano di solito.
MIN_SERATE = 3
#: Chi manca: è venuto almeno tante volte, e non si vede da tante gare.
MIN_VOLTE = 3
GARE_DI_ASSENZA = 2
#: Una serata ha una durata credibile, in minuti. Più corta vuol dire che i
#: risultati sono stati scritti tutti insieme; più lunga, che la gara è durata
#: giorni o che qualcuno l'ha chiusa la mattina dopo.
SERATA_PIU_CORTA = 60
SERATA_PIU_LUNGA = 12 * 60
GIORNATA = 24 * 60
#: Fino a quest'ora è ancora la serata di ieri.
ALBA = 6 * 60
#: Una partita più corta è stata scritta a cose fatte.
PARTITA_PIU_CORTA = 3
#: Un punto del voto ogni tanti giudizi nuovi: con uno solo, dalla differenza
#: fra due punti si leggerebbe il voto di una persona.
GIUDIZI_PER_PUNTO = 3


@dataclass(frozen=True)
class GaraDiretta:
    """Una gara conclusa, coi fatti che servono alla pagina."""

    gara_id: int
    nome: str
    giorno: date
    finale: bool
    iscritti: FrozenSet[int]
    #: Per ogni iscrizione, quanti giorni prima della gara è arrivata.
    anticipi: Tuple[int, ...] = ()
    ritirati: int = 0
    in_attesa: int = 0
    #: Prima partita cominciata e ultima finita, in minuti dalla mezzanotte.
    orario: Optional[Tuple[int, int]] = None
    #: Quanto è durata ogni partita, in minuti.
    partite: Tuple[int, ...] = ()
    voti: Tuple[int, ...] = ()


@dataclass(frozen=True)
class Ritorno:
    tornati: int
    iscritti: int

    @property
    def percentuale(self) -> Optional[int]:
        if self.iscritti < MIN_ISCRITTI:
            return None
        return round(self.tornati / self.iscritti * 100)


@dataclass(frozen=True)
class Durata:
    minuti: int

    @property
    def testo(self) -> str:
        """Uguale in ogni lingua: «4 h 05»."""
        return f"{self.minuti // 60} h {self.minuti % 60:02d}"


@dataclass(frozen=True)
class Serata:
    gara: GaraDiretta
    #: Minuti dalla mezzanotte; dopo le 24 se si è cominciato a notte fonda.
    inizio: int
    durata: Durata
    #: I minuti di una partita tipica, se le partite hanno un orario credibile.
    partita: Optional[int]


@dataclass(frozen=True)
class Serate:
    #: Dalla più vecchia, le ultime ``ULTIME_SERATE``.
    ultime: List[Serata]
    disegno: QuadranteSerate
    di_solito: Optional[Durata]


@dataclass(frozen=True)
class Iscrizioni:
    disegno: Optional[Anticipo]
    #: Il numero di giorni in cui è arrivata almeno la metà delle iscrizioni.
    meta_entro: Optional[int]
    ritirati: int
    in_attesa: int


@dataclass(frozen=True)
class Direzioni:
    gare: int
    iscrizioni: int
    colonne: Optional[Colonne]
    ritorno: Ritorno
    #: Chi non si vede da due gare, dal più assiduo.
    assenti: List[int]
    serate: Optional[Serate]
    quando: Iscrizioni
    voto: Optional[Linea]


def sezione_direzioni(
    tutte: Sequence[GaraDiretta], user_id: int, dal: Optional[date]
) -> Direzioni:
    """``tutte`` sono le gare dirette da sempre, dalla più vecchia.

    Servono tutte anche per un periodo breve: dire chi viene per la prima volta
    vuol dire guardare anche le gare di prima.
    """
    gare = [g for g in tutte if dal is None or g.giorno >= dal]
    return Direzioni(
        gare=len(gare),
        iscrizioni=sum(len(g.iscritti) for g in gare),
        colonne=_persone(tutte, gare, user_id),
        ritorno=ritorno(tutte, gare, user_id),
        assenti=assenti(tutte, user_id),
        serate=serate(gare),
        quando=_iscrizioni(gare),
        voto=andamento_del_voto(tutte, dal),
    )


def _regolari(gare: Sequence[GaraDiretta]) -> List[GaraDiretta]:
    return [g for g in gare if not g.finale]


def alla_prima_gara(
    tutte: Sequence[GaraDiretta], user_id: int
) -> Dict[int, FrozenSet[int]]:
    """Per ogni gara, chi non era mai venuto a una gara di questa persona."""
    viste = {user_id}
    nuove = {}
    for gara in tutte:
        nuove[gara.gara_id] = frozenset(gara.iscritti - viste)
        viste |= gara.iscritti
    return nuove


def _persone(
    tutte: Sequence[GaraDiretta], gare: Sequence[GaraDiretta], user_id: int
) -> Optional[Colonne]:
    prime = alla_prima_gara(tutte, user_id)
    pile = []
    for gara in gare[-ULTIME_GARE:]:
        nuove = len(prime[gara.gara_id])
        pile.append(
            Pila(
                giorno=gara.giorno,
                gia_viste=len(gara.iscritti) - nuove,
                nuove=nuove,
                testo=_(
                    "%(nome)s, %(giorno)s: %(iscritti)s, "
                    "%(nuovi)s alla prima gara con te",
                    nome=gara.nome,
                    giorno=format_date(gara.giorno, "d MMM y"),
                    iscritti=ngettext(
                        "%(num)s iscritto", "%(num)s iscritti", len(gara.iscritti)
                    ),
                    nuovi=nuove,
                ),
            )
        )
    return colonne(pile)


def ritorno(
    tutte: Sequence[GaraDiretta], gare: Sequence[GaraDiretta], user_id: int
) -> Ritorno:
    """Quanti iscritti di queste gare c'erano anche alla gara dopo.

    L'ultima gara non ha un dopo e non conta. Chi dirige c'è sempre: contarlo
    alzerebbe il numero senza dire niente.
    """
    scelte = {g.gara_id for g in gare}
    regolari = _regolari(tutte)
    tornati = iscritti = 0
    for gara, dopo in zip(regolari, regolari[1:]):
        if gara.gara_id not in scelte:
            continue
        persone = gara.iscritti - {user_id}
        iscritti += len(persone)
        tornati += len(persone & dopo.iscritti)
    return Ritorno(tornati, iscritti)


def assenti(tutte: Sequence[GaraDiretta], user_id: int) -> List[int]:
    """Chi veniva e non si vede da due gare, dal più assiduo.

    Non dipende dal periodo: è una domanda su adesso.
    """
    regolari = _regolari(tutte)
    volte = Counter(chi for gara in regolari for chi in gara.iscritti)
    recenti: Collection[int] = {
        chi for gara in regolari[-GARE_DI_ASSENZA:] for chi in gara.iscritti
    } | {user_id}
    return [
        chi
        for chi, quante in sorted(volte.items(), key=lambda v: (-v[1], v[0]))
        if quante >= MIN_VOLTE and chi not in recenti
    ]


def serate(gare: Sequence[GaraDiretta]) -> Optional[Serate]:
    """Quanto durano le serate di cui si conoscono inizio e fine."""
    misurate: List[Serata] = []
    for gara in gare:
        if gara.orario is None:
            continue
        inizio, fine = gara.orario
        minuti = fine - inizio
        if not SERATA_PIU_CORTA <= minuti <= SERATA_PIU_LUNGA:
            continue
        credibili = [m for m in gara.partite if m >= PARTITA_PIU_CORTA]
        misurate.append(
            Serata(
                gara=gara,
                inizio=_nella_giornata(inizio),
                durata=Durata(minuti),
                partita=round(median(credibili)) if credibili else None,
            )
        )
    ultime = misurate[-ULTIME_SERATE:]
    disegno = quadrante_serate([(s.inizio, s.inizio + s.durata.minuti) for s in ultime])
    if disegno is None:
        return None
    return Serate(
        ultime=ultime,
        disegno=disegno,
        di_solito=(
            Durata(round(median(s.durata.minuti for s in misurate)))
            if len(misurate) >= MIN_SERATE
            else None
        ),
    )


def _nella_giornata(minuti: int) -> int:
    """L'ora d'inizio, qualunque giorno sia stata giocata davvero la gara.

    Prima delle sei è ancora la sera prima: conta come le ore dopo le 24.
    """
    ora = minuti % GIORNATA
    return ora + GIORNATA if ora < ALBA else ora


def _iscrizioni(gare: Sequence[GaraDiretta]) -> Iscrizioni:
    anticipi = sorted(max(0, a) for g in _regolari(gare) for a in g.anticipi)
    return Iscrizioni(
        disegno=anticipo(Counter(anticipi)),
        meta_entro=(
            anticipi[(len(anticipi) - 1) // 2]
            if len(anticipi) >= MIN_ISCRITTI
            else None
        ),
        ritirati=sum(g.ritirati for g in gare),
        in_attesa=sum(g.in_attesa for g in gare),
    )


def andamento_del_voto(
    tutte: Sequence[GaraDiretta], dal: Optional[date]
) -> Optional[Linea]:
    """La media di tutti i giudizi, gara dopo gara.

    Un punto compare solo quando sono arrivati almeno ``GIUDIZI_PER_PUNTO``
    giudizi dal punto prima.
    """
    campioni = []
    letti = 0
    somme = accumulate(sum(g.voti) for g in tutte)
    conti = accumulate(len(g.voti) for g in tutte)
    for gara, somma, quanti in zip(tutte, somme, conti):
        if quanti - letti < GIUDIZI_PER_PUNTO:
            continue
        letti = quanti
        if dal is None or gara.giorno >= dal:
            testo = ngettext("%(num)s giudizio", "%(num)s giudizi", quanti)
            campioni.append(Campione(gara.giorno, somma / quanti, testo))
    return linea(campioni)
