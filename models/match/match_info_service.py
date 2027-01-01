"""Le informazioni sulla partita: il link al video, la descrizione, la sala.

Un servizio solo per le due tabelle delle partite, perché la regola è la
stessa: sono informazioni **sulla** partita, non il suo risultato, quindi si
scrivono in ogni stato — il video arriva spesso giorni dopo la chiusura — e
non toccano punteggio, classifiche né ELO.

* **Sfida individuale** (`IndividualMatch`): video, descrizione e sala. Chi
  li scrive lo decide `IndividualMatch.can_edit_info`, il punto unico del
  permesso. Il cambio di sala resta scritto nella storia (ADR-075), perché
  sposta la partita nei conti delle due sale.
* **Partita di gara** (`Match`): solo il video. Lo scrivono i due giocatori
  (i tre, in un trio) e chi dirige la gara (`puo_gestire_gara`, che
  comprende l'admin).

Il link si valida e si normalizza in `utils/video_link.py`; la descrizione
qui, con :func:`normalize_description`, che usano anche l'avvio rapido e la
proposta.
"""

from __future__ import annotations

from typing import Any, Optional

from flask_babel import gettext as _

from ..base import db
from ..exceptions import NotFoundError, PermissionDeniedError, ValidationError
from ..transaction.manager import transactional

#: Una riga che dice che partita è, non un racconto.
DESCRIPTION_MAX_LENGTH = 200

#: Quanto è lunga la colonna `IndividualMatch.location`.
LOCATION_MAX_LENGTH = 255


def normalize_description(raw: Optional[str]) -> Optional[str]:
    """La descrizione pulita: spazi tolti, ``None`` se vuota.

    Solleva ``ValidationError`` oltre :data:`DESCRIPTION_MAX_LENGTH`
    caratteri: tagliarla in silenzio salverebbe una frase che nessuno ha
    scritto.
    """
    text = " ".join((raw or "").split())
    if not text:
        return None
    if len(text) > DESCRIPTION_MAX_LENGTH:
        raise ValidationError(
            _(
                "La descrizione può avere al massimo %(n)s caratteri.",
                n=DESCRIPTION_MAX_LENGTH,
            )
        )
    return text


def _cambia_sala(match: Any, nome: str, autore: Any) -> None:
    """Sposta la sfida nella sala scritta, e lo annota nella storia.

    Se il nome è quello che si leggeva già non si tocca niente: fra due sale
    omonime la ricerca per nome potrebbe scegliere l'altra.
    """
    from ..location.sale import chiave_nome, trova_sala
    from ..storia.models import SettingsChangeSource
    from ..storia.service import StoriaModificheService

    prima = match.location_display
    stessa_sala = match.billiard_hall and chiave_nome(nome) == chiave_nome(prima)
    if nome == prima or stessa_sala:
        return

    sala = trova_sala(nome)
    match.billiard_hall = sala
    match.location = sala.name if sala else (nome or None)
    StoriaModificheService.registra(
        cambi={"location": (prima, match.location_display)},
        individual_match_id=match.id,
        autore=autore,
        provenienza=SettingsChangeSource.SFIDA,
    )


def _is_player_of_gara_match(match: Any, user_id: int) -> bool:
    if match.is_player(user_id):
        return True
    trio = getattr(match, "trio_match", None)
    return trio is not None and user_id in (
        trio.player1_id,
        trio.player2_id,
        trio.player3_id,
    )


class MatchInfoService:
    """Scrive le informazioni sulle partite."""

    @staticmethod
    def can_edit_gara_match_video(match: Any, user: Any) -> bool:
        """I giocatori della partita e i direttori della sua gara."""
        from models.competition.direzione import puo_gestire_gara

        if user is None or not getattr(user, "is_authenticated", False):
            return False
        if _is_player_of_gara_match(match, user.id):
            return True
        return bool(match.gara_id and puo_gestire_gara(user, match.gara_id))

    @staticmethod
    @transactional(domain="individual_match")
    def update_individual_match_info(
        match_id: int,
        user: Any,
        video_url: Optional[str],
        description: Optional[str],
        location: Optional[str] = None,
    ):
        """Riscrive video, descrizione e sala; un campo vuoto li toglie.

        Con ``location`` a ``None`` la sala resta com'è. Tutto si valida
        **prima** di scrivere: un link sbagliato non cancella quello buono, né
        salva a metà il resto.
        """
        from utils.video_link import normalize_video_url

        from ..individual_match.match_models import IndividualMatch

        match = db.session.get(IndividualMatch, match_id)
        if match is None:
            raise NotFoundError(_("Sfida non trovata."))
        if not match.can_edit_info(user.id):
            raise PermissionDeniedError(
                _("Queste informazioni le scrivono i due giocatori della sfida.")
            )

        new_video = normalize_video_url(video_url)
        new_description = normalize_description(description)
        new_location = None if location is None else " ".join(location.split())
        if new_location and len(new_location) > LOCATION_MAX_LENGTH:
            raise ValidationError(_("Il nome della sala è troppo lungo."))

        match.video_url = new_video
        match.description = new_description
        if new_location is not None:
            _cambia_sala(match, new_location, user)
        return match

    @staticmethod
    @transactional(domain="match")
    def update_gara_match_video(match_id: int, user: Any, video_url: Optional[str]):
        """Riscrive il video della partita di gara; un campo vuoto lo toglie."""
        from utils.video_link import normalize_video_url

        from .models import Match

        match = db.session.get(Match, match_id)
        if match is None:
            raise NotFoundError(_("Partita non trovata."))
        if not MatchInfoService.can_edit_gara_match_video(match, user):
            raise PermissionDeniedError(
                _(
                    "Il video lo scrivono i giocatori della partita "
                    "e i direttori della gara."
                )
            )

        match.video_url = normalize_video_url(video_url)
        return match
