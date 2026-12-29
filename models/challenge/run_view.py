"""La prova in corso, colpo per colpo: ciò che si vede mentre si tira (ADR-066).

Il posto di mezzo della cornice (`execution_view`) mostra «le prove di oggi»
finché una prova non è aperta; da lì in poi mostra **questa**, che parla di
colpi invece che di prove. Sola lettura: chi registra è `ShotRunService`.

Il confronto resta con se stessi e col prima: a quanto si arriva di solito
dopo altrettanti colpi, dalla media delle prove già chiuse.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from flask_babel import gettext as _

from .dispersion import read_dispersion
from .draw_spec import JOIN, Outcome, parse_draw_spec
from .execution_view import decimal_label
from .models import ChallengeAttempt
from .shot_service import ShotRun
from .target import Target, target_from_scene

#: Con meno colpi imbucati di così la nuvola non ha ancora una direzione.
MIN_PER_LA_TENDENZA = 3


@dataclass(frozen=True)
class ShotMark:
    """Un colpo: il suo posto, l'esito, i punti, e dove si è fermata la bianca.

    `x` e `y` restano `None` sul colpo non imbucato — non ha un punto d'arrivo —
    ed è il motivo per cui la nuvola sul panno mostra **solo** le imbucate.
    """

    position: int
    made: bool
    points: int
    x: Optional[float] = None
    y: Optional[float] = None
    #: Con estrazione: che cosa era uscito, e come è andata.
    prompt: Optional[str] = None
    outcome_label: Optional[str] = None


@dataclass(frozen=True)
class RunProgress:
    """La prova in corso: i colpi, i punti, la frase, la tendenza."""

    sentence: str
    #: Dove si ferma più spesso la battente, quando c'è una direzione.
    tendenza: Optional[str]
    shots: List[ShotMark]
    total: int
    shots_count: int
    is_full: bool
    target: Optional[Target]
    # Con estrazione (#452): la consegna in attesa e la scala fra cui scegliere.
    # `None` e lista vuota su ogni altro modo.
    prompt: Optional[str] = None
    outcomes: Sequence[Outcome] = ()
    #: La variante con cui la prova è stata aperta: vale per tutti i suoi colpi.
    variant_id: Optional[int] = None

    @property
    def can_undo(self) -> bool:
        return bool(self.shots)

    @property
    def prompt_lead(self) -> str:
        """La prima voce della consegna: quella grande, «3 o più sponde»."""
        return (self.prompt or "").split(JOIN)[0]

    @property
    def prompt_rest(self) -> str:
        """Il resto, in tono minore: «bilia 7»."""
        return JOIN.join((self.prompt or "").split(JOIN)[1:])


def build_run(run: ShotRun) -> Optional[RunProgress]:
    """Come sta andando la prova aperta, o ``None`` se non ce n'è una."""
    if run.attempt is None:
        return None

    bersaglio = target_from_scene(run.challenge.diagram_scene)
    spec = parse_draw_spec(run.challenge.draw_spec)

    return RunProgress(
        sentence=_sentence(run),
        tendenza=_tendenza(run, bersaglio),
        shots=[
            ShotMark(
                position=s.position,
                made=bool(s.made),
                points=s.points,
                x=s.x,
                y=s.y,
                prompt=s.prompt,
                outcome_label=s.outcome_label,
            )
            for s in run.shots
        ],
        total=run.total,
        shots_count=run.shots_count,
        is_full=run.is_full,
        target=bersaglio,
        prompt=run.attempt.pending_prompt,
        outcomes=spec.outcomes if spec else (),
        variant_id=run.attempt.variant_id,
    )


def _media_per_colpo(run: ShotRun) -> Optional[float]:
    """Quanto vale in media un colpo, nelle prove già **chiuse**.

    Si divide per i colpi dell'esercizio e non per quelli registrati: una prova
    chiusa li ha tutti, ed è l'unico modo perché il confronto regga se domani
    l'autore cambia quel numero.
    """
    chiuse = (
        ChallengeAttempt.query.filter_by(
            user_id=run.attempt.user_id if run.attempt else None,
            challenge_id=run.challenge.id,
            completed=True,
        )
        .filter(ChallengeAttempt.score.isnot(None))
        .all()
    )
    if not chiuse or not run.shots_count:
        return None
    return sum(a.score for a in chiuse) / len(chiuse) / run.shots_count


def _sentence(run: ShotRun) -> str:
    if run.is_full:
        return _("Hai tirato tutti i colpi: chiudi la prova quando vuoi.")
    media = _media_per_colpo(run)
    if media is None:
        return _("È la tua prima prova su questo esercizio.")
    if not run.shots:
        return _(
            "Di solito chiudi a %(solito)s.",
            solito=decimal_label(media * run.shots_count),
        )
    return _(
        "Di solito qui sei a %(solito)s.",
        solito=decimal_label(media * len(run.shots)),
    )


def _tendenza(run: ShotRun, bersaglio: Optional[Target]) -> Optional[str]:
    variante = run.attempt.variant if run.attempt else None
    lettura = read_dispersion(
        run.shots, bersaglio, mirrored=variante is not None and variante.mirrored
    )
    if lettura is None or lettura.count < MIN_PER_LA_TENDENZA:
        return None
    return lettura.headline if lettura.ha_direzione else None


__all__ = ["RunProgress", "ShotMark", "build_run", "MIN_PER_LA_TENDENZA"]
