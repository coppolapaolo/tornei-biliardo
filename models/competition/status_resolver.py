# models/competition/status_resolver.py
"""
Resolves the real status of a Gara by examining match completion,
round progress, and inscription deadlines.

Extracted from Gara model to follow Single Responsibility Principle.
The Gara model delegates to this module via proxy methods for backward compatibility.
"""

from typing import Any

from models.base import utc_now
from models.match.turni import turni_chiusi
from models.status_enum import GaraStatus, ProvaDerivedStatus


def _ha_un_altro_turno(gara: Any, current_round: int) -> bool:
    """C'e' un turno dopo questo?

    Non basta confrontare con `rounds_count`: nel doppio KO la bella sta un
    turno oltre quelli programmati e si gioca solo se la finale la vince chi
    arrivava dal losers bracket. La domanda va girata alla strategia, che e'
    l'unica a saperlo — e che risponde interrogando chi quel turno lo
    costruisce, senza una seconda copia del criterio.

    Si arriva qui **solo** quando il conteggio programmato e' esaurito, cioe'
    a gara finita: negli elenchi di gare nessuno paga la lettura dei nodi.
    """
    from models.matchmaking.bootstrap import strategy_for_gara

    strategia = strategy_for_gara(gara)
    if strategia is None:
        return False
    return strategia.has_round(gara, current_round + 1)


class GaraStatusResolver:
    """Resolves derived status for a Gara based on match and round state."""

    @staticmethod
    def resolve(gara: Any) -> str:
        """Determine the real status of a gara, considering rounds and inscriptions.

        Args:
            gara: A Gara instance (or duck-typed object with status, matches, etc.)

        Returns:
            The resolved status string (GaraStatus or ProvaDerivedStatus value).
        """
        status = getattr(gara, "status", None)

        if status == GaraStatus.PLAYING.value:
            return GaraStatusResolver._resolve_playing(gara)
        elif status == GaraStatus.INSCRIPTION.value:
            return GaraStatusResolver._resolve_inscription(gara)

        return status or ""

    @staticmethod
    def _resolve_playing(gara: Any) -> str:
        """Resolve status for a gara in PLAYING state."""
        matches_list = getattr(gara, "matches", []) or []
        if not matches_list:
            return GaraStatus.PLAYING.value

        chiusi = turni_chiusi(matches_list)
        turni = {m.round_number for m in matches_list}
        rounds_count = getattr(gara, "rounds_count", 0) or 0

        # Tutti i turni previsti hanno partite, e sono tutti chiusi.
        if turni == chiusi and len(turni) == rounds_count == max(turni):
            if _ha_un_altro_turno(gara, rounds_count):
                return ProvaDerivedStatus.ROUND_COMPLETED.value
            return ProvaDerivedStatus.TOURNAMENT_COMPLETED.value

        current_round = getattr(gara, "current_round", 0) or 0
        if current_round in chiusi:
            if current_round < rounds_count or _ha_un_altro_turno(gara, current_round):
                return ProvaDerivedStatus.ROUND_COMPLETED.value
            return ProvaDerivedStatus.TOURNAMENT_COMPLETED.value

        return GaraStatus.PLAYING.value

    @staticmethod
    def _resolve_inscription(gara: Any) -> str:
        """Resolve status for a gara in INSCRIPTION state."""
        now = utc_now()
        inscription_start = getattr(gara, "inscription_start", None)
        if inscription_start and now < inscription_start:
            return ProvaDerivedStatus.INSCRIPTION_NOT_YET_OPEN.value
        inscription_end = getattr(gara, "inscription_end", None)
        if inscription_end and now > inscription_end:
            return ProvaDerivedStatus.INSCRIPTION_CLOSED.value
        return GaraStatus.INSCRIPTION.value


# Status badge configuration for UI presentation
STATUS_BADGE_MAP: dict[str, dict[str, str]] = {
    GaraStatus.SETUP.value: {"class": "bg-warning", "text": "Setup"},
    GaraStatus.INSCRIPTION.value: {"class": "bg-info", "text": "Iscrizioni Aperte"},
    # Stessa etichetta usata da StatusPresenter.gara: le due mappe coprono
    # punti diversi della UI e mostrare due nomi per lo stesso stato confonde
    # (issue #65).
    ProvaDerivedStatus.INSCRIPTION_NOT_YET_OPEN.value: {
        "class": "bg-secondary",
        "text": "Iscrizioni Programmate",
    },
    ProvaDerivedStatus.INSCRIPTION_CLOSED.value: {
        "class": "bg-secondary",
        "text": "Iscrizioni Chiuse",
    },
    "ready_to_start": {"class": "bg-primary", "text": "Pronta per Iniziare"},
    GaraStatus.PLAYING.value: {"class": "bg-success", "text": "In Corso"},
    GaraStatus.AWAITING_SSR.value: {"class": "bg-warning", "text": "Spareggi"},
    GaraStatus.COMPLETED.value: {"class": "bg-dark", "text": "Completata"},
    ProvaDerivedStatus.ROUND_COMPLETED.value: {
        "class": "bg-info",
        "text": "Turno Completato",
    },
    ProvaDerivedStatus.TOURNAMENT_COMPLETED.value: {
        "class": "bg-dark",
        "text": "Gara Completata",
    },
}

_DEFAULT_BADGE: dict[str, str] = {"class": "bg-secondary", "text": "Sconosciuto"}


def get_status_badge(gara: Any) -> dict[str, str]:
    """Get badge display info for a gara's real status.

    Args:
        gara: A Gara instance (or duck-typed object).

    Returns:
        Dict with 'class' (CSS class) and 'text' (display label).
    """
    real_status = GaraStatusResolver.resolve(gara)
    return STATUS_BADGE_MAP.get(real_status, _DEFAULT_BADGE)
