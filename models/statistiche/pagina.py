"""Le sezioni della pagina, composte per una `Domanda`."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from models.base import db
from models.challenge.vocabulary import CategoryAxis
from models.giudizio.service import VotoOrganizzatore, voto_di_chi_organizza
from models.grafici.anno import Quadrante, quadrante
from models.partite.conteggio import Esiti
from models.partite.lettura import partite_di
from models.partite.voce import MatchEntry
from models.player.runout_stats import Runout, runout_di
from models.rating.storia import SISTEMA_DELLA_VISTA, Passo, storia_di
from models.statistiche.allenamento import (
    Allenamento,
    giorni_di_allenamento,
    sezione_allenamento,
)
from models.statistiche.direzioni import Direzioni, sezione_direzioni
from models.statistiche.domanda import Domanda
from models.statistiche.elo import CurvaElo, curva_elo
from models.statistiche.fatti import FattoInCifre, fatti
from models.statistiche.gare_dirette import gare_dirette
from models.statistiche.gare import Gare, sezione_gare
from models.statistiche.partite import Partite, esiti, sezione_partite
from models.statistiche.tpa import SezioneTpa, sezione_tpa
from models.storico.gare import classifiche_finali
from models.user.models import User

#: Quanti nomi si leggono fra chi non si vede da due gare.
QUANTI_ASSENTI = 5


@dataclass(frozen=True)
class PaginaPanoramica:
    elo: Optional[CurvaElo]
    anno: Quadrante
    fatti: List[FattoInCifre]
    esiti: Esiti
    gare: int
    giorni_di_allenamento: int

    @property
    def vuota(self) -> bool:
        return not (self.esiti.giocate or self.giorni_di_allenamento)


@dataclass(frozen=True)
class PaginaPartite:
    partite: Partite
    tpa: Optional[SezioneTpa]
    runout: Runout

    @property
    def vuota(self) -> bool:
        return not self.partite.esiti.giocate and self.tpa is None


@dataclass(frozen=True)
class PaginaGare:
    gare: Gare

    @property
    def vuota(self) -> bool:
        return not self.gare.piazzamenti


@dataclass(frozen=True)
class PaginaAllenamento:
    allenamento: Allenamento

    @property
    def vuota(self) -> bool:
        return not self.allenamento.giorni


@dataclass(frozen=True)
class PaginaDirezioni:
    direzioni: Direzioni
    voto: VotoOrganizzatore
    #: Chi non si vede da due gare: i primi nomi, e quanti altri.
    assenti: List[User]
    altri_assenti: int

    @property
    def vuota(self) -> bool:
        return not self.direzioni.gare


def pagina_panoramica(domanda: Domanda) -> PaginaPanoramica:
    tutte, voci, storia, passi = _partite_e_storia(domanda)
    allenamenti = giorni_di_allenamento(domanda)
    giorni = {domanda.giorno_di(voce) for voce in tutte}
    dal, oggi = domanda.dal_per_l_anno, domanda.oggi
    return PaginaPanoramica(
        elo=curva_elo(domanda, storia),
        anno=quadrante(
            fuori={g for g in giorni if dal <= g <= oggi},
            dentro={g for g in allenamenti if dal <= g <= oggi},
        ),
        fatti=fatti(voci, passi, domanda.giorno_di),
        esiti=esiti(voci),
        gare=len({voce.gara_id for voce in voci} - {None}),
        giorni_di_allenamento=len(allenamenti),
    )


def pagina_partite(domanda: Domanda) -> PaginaPartite:
    _tutte, voci, _storia, passi = _partite_e_storia(domanda)
    tpa = sezione_tpa(domanda)
    return PaginaPartite(
        partite=sezione_partite(voci, passi, domanda.giorno_di),
        tpa=tpa,
        runout=runout_di(domanda.user_id, voci, tpa.numeri if tpa else None),
    )


def pagina_gare(domanda: Domanda) -> PaginaGare:
    voci = nel_periodo(domanda, partite_di(domanda.user_id, vista=domanda.vista))
    giocate = {voce.gara_id for voce in voci if voce.gara_id is not None}
    return PaginaGare(
        gare=sezione_gare(
            voci, classifiche_finali(giocate), domanda.user_id, domanda.giorno_di
        )
    )


def pagina_allenamento(domanda: Domanda, asse: CategoryAxis) -> PaginaAllenamento:
    return PaginaAllenamento(sezione_allenamento(domanda, asse))


def pagina_direzioni(domanda: Domanda) -> PaginaDirezioni:
    direzioni = sezione_direzioni(gare_dirette(domanda), domanda.user_id, domanda.dal)
    assenti = _persone(direzioni.assenti)
    return PaginaDirezioni(
        direzioni=direzioni,
        voto=voto_di_chi_organizza(domanda.user_id),
        assenti=assenti[:QUANTI_ASSENTI],
        altri_assenti=max(0, len(assenti) - QUANTI_ASSENTI),
    )


def _persone(ids: List[int]) -> List[User]:
    """Le persone di questi id, nello stesso ordine, senza gli account eliminati."""
    trovate = {
        u.id: u for u in db.session.scalars(db.select(User).where(User.id.in_(ids)))
    }
    return [trovate[chi] for chi in ids if chi in trovate]


def nel_periodo(domanda: Domanda, voci: List[MatchEntry]) -> List[MatchEntry]:
    return [v for v in voci if domanda.comprende(domanda.giorno_di(v))]


def _partite_e_storia(
    domanda: Domanda,
) -> Tuple[
    List[MatchEntry], List[MatchEntry], List[Passo], Dict[Tuple[str, int], Passo]
]:
    """Tutte le partite, quelle del periodo, la storia dell'Elo e i suoi passi."""
    tutte = partite_di(domanda.user_id, vista=domanda.vista)
    voci = nel_periodo(domanda, tutte)
    storia = storia_di(domanda.user_id, SISTEMA_DELLA_VISTA[domanda.vista])
    return tutte, voci, storia, {passo.partita: passo for passo in storia}
