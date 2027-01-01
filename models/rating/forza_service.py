"""La forza per l'handicap di una gara, letta dalle partite già giocate.

Qui si decide **chi parte da dove** e **quali partite insegnano**; il conto sta
in `forza.py`. Decisione: `docs/adr/ADR-131-handicap-in-triangoli-per-elo.md`.

* Ogni giocatore parte dal livello della sua categoria nella gara. Gli
  avversari di ieri che oggi non sono iscritti partono dall'ultima categoria
  che hanno avuto, cercata per nome fra quelle della gara.
* Insegnano le partite che muovono l'ELO, e quindi anche quelle fra pari
  categoria in una gara con l'handicap al tavolo: lì nessuno concede niente. In
  più quelle fra categorie diverse
  giocate con i triangoli di vantaggio: lì i triangoli sono veri. Mai quelle
  con l'handicap concordato al tavolo, che di solito cambia il triangolo.

Non si salva niente: il vantaggio si fissa sulla partita quando nasce (ADR-075),
e una forza salvata resterebbe indietro a ogni risultato corretto.
"""

from __future__ import annotations

from typing import Any, Dict

from models.base import db, utc_now
from models.status_enum import MatchStatus

from . import rack_engine
from .eligibility import RatingEligibility, RatingExclusion
from .forza import Forze


def forze_per_la_gara(gara: Any) -> Forze:
    """Le forze di tutti i giocatori, viste con le categorie di questa gara."""
    from models.match.models import Rack

    from .calculation_service import RatingCalculationService

    forze = Forze(partenze(gara))
    partite, categorie, garanzia = RatingCalculationService.storia_delle_gare()
    adesso = utc_now()
    # In una query sola quello che `Match.is_walkover` chiede partita per
    # partita: il ricalcolo dell'ELO è raro, questo succede a ogni turno.
    con_triangoli = {
        match_id
        for (match_id,) in db.session.query(Rack.match_id)
        .filter(Rack.is_deleted.is_(False))
        .distinct()
    }
    for partita in partite:
        a_due = not (partita.is_trio or partita.is_multi_set)
        a_tavolino = (
            partita.status == MatchStatus.CLOSED_UNILATERALLY.value
            and partita.winner_id is not None
            and partita.id not in con_triangoli
        )
        motivo = RatingEligibility.exclusion_reason(
            partita,
            categorie,
            is_walkover=a_tavolino if a_due else None,
            adesso=adesso,
            garanzia=garanzia,
        )
        if motivo is None or _ha_triangoli_veri(partita, motivo):
            _impara(forze, partita)
    return forze


def _ha_triangoli_veri(partita: Any, motivo: RatingExclusion) -> bool:
    return (
        motivo is RatingExclusion.HANDICAP_DIFFERENT_CATEGORY
        and partita.handicap_in_triangoli
    )


def _impara(forze: Forze, partita: Any) -> None:
    from .calculation_service import RatingCalculationService

    if partita.is_trio and partita.trio_match:
        scontri = RatingCalculationService.scontri_del_trio(partita.trio_match)
        forze.impara_insieme(scontri)
        return
    vinti_uno, vinti_due = RatingCalculationService.triangoli_vinti(partita)
    forze.impara(partita.player1_id, partita.player2_id, vinti_uno, vinti_due)


def partenze(gara: Any) -> Dict[int, float]:
    """Da dove parte ogni giocatore di cui si conosce la categoria.

    La categoria più debole della gara parte da dove parte l'ELO, le altre più
    su di `handicap_points_per_level` per ogni livello. Contano le differenze:
    lo zero è arbitrario.
    """
    from models.categoria.models import Categoria
    from models.categoria.service import CategoriaService
    from models.competition.models import Inscription

    livelli = {
        categoria.normalized_name: categoria.livello
        for categoria in CategoriaService.list_for_gara(gara, include_inactive=True)
        if categoria.livello is not None
    }
    if not livelli:
        return {}
    ultimo = max(livelli.values())
    righe = (
        db.session.query(Inscription.user_id, Categoria.normalized_name)
        .join(Categoria, Categoria.id == Inscription.categoria_id)
        # Dell'elenco conta l'ultima riga di ognuno: in fondo l'iscrizione a
        # questa gara, che vince sulle altre.
        .order_by(Inscription.gara_id == gara.id, Inscription.id)
        .all()
    )
    return {
        user_id: rack_engine.PARTENZA
        + (ultimo - livelli[nome]) * gara.effective_handicap_points_per_level
        for user_id, nome in {user_id: nome for user_id, nome in righe}.items()
        if nome in livelli
    }
