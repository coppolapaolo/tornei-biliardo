"""I filtri dello storico, letti dalla richiesta."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional


@dataclass
class HistoryFilters:
    """Filter parameters for history queries."""

    discipline: Optional[str] = None  # Discipline enum value (e.g., '8_ball')
    venue: Optional[str] = None  # Location string (partial match)
    opponent_id: Optional[int] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    result: Optional[str] = None  # 'won', 'lost', or None for all
    campionato_id: Optional[int] = None
    gara_id: Optional[int] = None
    completed_only: bool = True  # For gare: show only completed
    campionato_status: Optional[str] = None  # 'active' | 'completed' | None=all
    #: Da dove nasce la partita: 'campionato' | 'gara' | 'individuale'.
    #: `None` = tutte. Non è deducibile da `campionato_id`/`gara_id`, che
    #: selezionano UNA competizione: qui si sceglie il *tipo* di provenienza.
    context: Optional[str] = None

    @property
    def in_uso(self) -> bool:
        """Vero se chi legge ha ristretto l'elenco."""
        return self != HistoryFilters()

    @classmethod
    def from_request(cls, request_args: Any) -> "HistoryFilters":
        """Create filters from Flask request args."""
        return cls(
            discipline=request_args.get("discipline") or None,
            venue=request_args.get("venue") or None,
            opponent_id=request_args.get("opponent_id", type=int),
            date_from=cls._parse_date(request_args.get("date_from")),
            date_to=cls._parse_date(request_args.get("date_to")),
            result=request_args.get("result") or None,
            campionato_id=request_args.get("campionato_id", type=int),
            gara_id=request_args.get("gara_id", type=int),
            completed_only=request_args.get("completed_only", "true").lower() == "true",
            campionato_status=request_args.get("campionato_status") or None,
            context=request_args.get("context") or None,
        )

    @staticmethod
    def _parse_date(date_str: Optional[str]) -> Optional[date]:
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return None
