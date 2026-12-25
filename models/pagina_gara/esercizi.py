"""Gli esercizi fra i turni: da registrare, in classifica, i propri."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from models.challenge.models import Challenge
from models.competition.direttore_view import (
    EsercizioFraITurni,
    esercizi_fra_i_turni,
)
from models.competition.gara_challenge import (
    GaraChallenge,
    GaraChallengeAttempt,
    GaraChallengeClassification,
)
from models.competition.gara_challenge_service import GaraChallengeService
from models.competition.models import Gara, Inscription
from models.match.models import Match
from models.match.turni import turni_chiusi
from models.status_enum import GaraStatus

from .lettore import Lettore


def esercizi_della_gara(gara: Gara) -> List[GaraChallenge]:
    """Gli esercizi attivi, nell'ordine dei turni; nessuno se non li ammette."""
    if not gara.ammette_esercizi_fra_i_turni:
        return []
    return GaraChallengeService.get_gara_challenges(gara.id)


def classifica_degli_esercizi(
    gara: Gara, esercizi: Sequence[GaraChallenge]
) -> List[GaraChallengeClassification]:
    """La classifica degli esercizi, rifatta sui tentativi di adesso.

    Si ricalcola perché le righe salvate non seguono ancora un ritiro né un
    esercizio tolto. La pagina non la salva (ADR-099, «Limiti»).
    """
    return GaraChallengeService.update_gara_classification(gara.id) if esercizi else []


def esercizi_da_registrare(
    gara: Gara, esercizi: Sequence[GaraChallenge], partite: Sequence[Match]
) -> List[EsercizioFraITurni]:
    """Gli esercizi che il direttore registra dalla pagina, a gara in corso.

    Quelli il cui turno è concluso portano una riga per giocatore con i
    tentativi e il migliore (`direttore_view.esercizi_fra_i_turni`).
    """
    if gara.status != GaraStatus.PLAYING.value or not esercizi:
        return []
    return esercizi_fra_i_turni(
        esercizi,
        turni_chiusi=turni_chiusi(partite),
        giocatori=_chi_e_al_tavolo(gara),
        tentativi=_tentativi(esercizi),
        turno_avviato=max((m.round_number for m in partite), default=0),
        casuale=gara.creates_all_rounds_at_startup(),
    )


def _chi_e_al_tavolo(gara: Gara) -> List[Tuple[int, str]]:
    """Chi ha esercizi da fare: non chi ha dato forfait, che non trattiene il
    turno dopo (`pendenze_turno`)."""
    iscrizioni = (
        Inscription.query.filter_by(gara_id=gara.id, is_withdrawn=False)
        .filter(Inscription.is_waitlist.is_(False))
        .filter(Inscription.is_forfeit.isnot(True))
        .all()
    )
    return sorted(
        ((i.user_id, i.user.username) for i in iscrizioni if i.user),
        key=lambda giocatore: giocatore[1].lower(),
    )


def _tentativi(
    esercizi: Sequence[GaraChallenge],
) -> Dict[Tuple[int, int], List[Tuple]]:
    """I tentativi completati per esercizio e giocatore, nell'ordine fatto."""
    per_giocatore: Dict[Tuple[int, int], List[Tuple]] = defaultdict(list)
    for t in GaraChallengeAttempt.query.filter(
        GaraChallengeAttempt.gara_challenge_id.in_([e.id for e in esercizi]),
        GaraChallengeAttempt.completed.is_(True),
    ).order_by(GaraChallengeAttempt.attempt_number):
        per_giocatore[t.gara_challenge_id, t.user_id].append((t.score, t.passed, t.id))
    return per_giocatore


@dataclass(frozen=True)
class EsercizioPersonale:
    """Un esercizio della gara e i tentativi di chi legge."""

    gara_challenge: GaraChallenge
    challenge: Challenge
    user_attempts: List[GaraChallengeAttempt]
    best_attempt: Optional[GaraChallengeAttempt]
    can_attempt: bool
    attempts_count: int
    max_attempts: int


def esercizi_personali(
    esercizi: Sequence[GaraChallenge], lettore: Lettore
) -> List[EsercizioPersonale]:
    """I tentativi di chi è iscritto; niente per chi guarda soltanto."""
    if lettore.iscrizione is None:
        return []
    personali = []
    for esercizio in esercizi:
        tentativi = esercizio.get_user_attempts(lettore.id)
        personali.append(
            EsercizioPersonale(
                gara_challenge=esercizio,
                challenge=esercizio.challenge,
                user_attempts=tentativi,
                best_attempt=esercizio.get_user_best_attempt(lettore.id),
                can_attempt=esercizio.can_user_attempt(lettore.id),
                attempts_count=len(tentativi),
                max_attempts=esercizio.max_attempts,
            )
        )
    return personali
