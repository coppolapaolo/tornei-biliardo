"""L'handicap a triangoli: chi è di categoria inferiore parte in vantaggio.

ADR-095, regola in ``SPECIFICHE.md``, sezione «Match». Le categorie hanno un
**livello** (1 è la più forte) e fra due giocatori la differenza dei livelli è
il vantaggio di chi è più debole: il suo punteggio comincia da lì. Si giocano
comunque tutti gli ``r`` triangoli della gara, quindi la partita finisce quando
la somma dei due punteggi fa ``r`` più il vantaggio (``Distance.score_limit``).

Il vantaggio si scrive sulla partita quando nasce, come le altre sue regole
(ADR-075): cambiare la categoria di un iscritto, o il livello di una categoria,
vale per le partite dei turni successivi.
"""

from __future__ import annotations

from typing import Any, Iterable, List, Tuple

from flask_babel import gettext as _
from sqlalchemy.orm import Session

from models.exceptions import ConflictError


def vantaggi(livello1: int, livello2: int) -> Tuple[int, int]:
    """Da quanto partono i due giocatori, dati i livelli delle loro categorie."""
    return max(0, livello1 - livello2), max(0, livello2 - livello1)


# ── Alla nascita della partita ──────────────────────────────────────────────


def fissa_vantaggio(session: Session, match: Any, gara: Any) -> None:
    """Scrive sulla partita il vantaggio di partenza, e ci fa partire il punteggio.

    Legge le categorie già fissate sulla partita. Una partita che nasce a
    tavolino tiene il suo punteggio, ``r``–0: non si gioca, quindi il vantaggio
    non entra; resta scritto, e vale se il direttore la azzera per giocarla.
    """
    if not (match.has_handicap and gara.handicap_in_triangoli):
        return
    if match.is_bye or match.is_trio or match.is_multi_set or match.is_race_to:
        return

    from models.match.regole_fissate import leggi_categorie

    categorie = leggi_categorie(match) or {}
    livello1 = _livello(session, categorie.get(match.player1_id))
    livello2 = _livello(session, categorie.get(match.player2_id))
    if livello1 is None or livello2 is None:
        return

    match.player1_handicap, match.player2_handicap = vantaggi(livello1, livello2)
    da_giocare = match.winner_id is None and not (
        match.player1_score or match.player2_score
    )
    if da_giocare:
        match.player1_score, match.player2_score = match.start_scores


def _livello(session: Session, categoria_id: Any) -> Any:
    from models.categoria.models import Categoria

    categoria = session.get(Categoria, categoria_id) if categoria_id else None
    return categoria.livello if categoria is not None else None


def verifica_punteggio(match: Any, player1_score: int, player2_score: int) -> None:
    """Nessuno può avere meno del vantaggio da cui è partito."""
    for punti, partenza in zip((player1_score, player2_score), match.start_scores):
        if punti < partenza:
            raise ValueError(
                _(
                    "Chi parte da %(n)s non può avere meno di %(n)s triangoli",
                    n=partenza,
                )
            )


# ── Le condizioni sulla gara ────────────────────────────────────────────────


def errori_di_configurazione(gara: Any) -> List[str]:
    """Cosa, nelle regole della gara, non va d'accordo con questo handicap.

    Il vantaggio ha senso dove i triangoli da giocare sono un numero fisso, in
    una partita fra due giocatori che può finire pari: «al N», set, trio e
    tabelloni restano fuori (ADR-095).
    """
    from models.competition.fase_finale_service import ha_fase_finale
    from models.matchmaking.configuration import BRACKET_STRATEGIES, OddNumberPolicy

    if not gara.handicap_in_triangoli:
        return []

    errori = []
    if gara.is_race_to or gara.is_multi_set:
        errori.append(_messaggio_triangoli_esatti())
    if gara.odd_number_policy == OddNumberPolicy.TRIO.value:
        errori.append(
            str(_("l'handicap in triangoli non si può usare con il trio: scegli la X"))
        )
    if gara.matchmaking_strategy in BRACKET_STRATEGIES or ha_fase_finale(gara):
        errori.append(
            str(
                _(
                    "l'handicap in triangoli ammette il pareggio, quindi non si "
                    "può usare con un tabellone"
                )
            )
        )
    return errori


def _messaggio_triangoli_esatti() -> str:
    return str(
        _(
            "l'handicap in triangoli vuole un numero esatto di triangoli, "
            "senza set: non «al N»"
        )
    )


def verifica_avvio(gara: Any, turni: Iterable[int]) -> None:
    """Prima di creare le partite: i vantaggi si devono poter calcolare tutti.

    Rifiuta il turno se un iscritto non ha la categoria, se una categoria in
    uso non ha il livello, o se le regole del turno non ammettono il vantaggio.
    """
    if not gara.handicap_in_triangoli:
        return

    from models.categoria.service import CategoriaService
    from models.competition.round_creation import resolve_round_overrides

    for turno in turni:
        regole = resolve_round_overrides(gara, turno)
        if regole["round_is_race_to"] or regole["round_is_multi_set"]:
            raise ConflictError(
                _(
                    "Il turno %(turno)s non può partire: %(motivo)s.",
                    turno=turno,
                    motivo=_messaggio_triangoli_esatti(),
                )
            )

    motivi = CategoriaService.mancanze_per_il_vantaggio(gara)
    if motivi:
        raise ConflictError(
            _(
                "Il turno non può partire, perché l'handicap in triangoli si "
                "calcola dalle categorie. %(motivi)s",
                motivi=" ".join(motivi),
            )
        )
