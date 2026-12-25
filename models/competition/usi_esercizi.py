"""Come la gara usa gli esercizi (ADR-098).

In due modi, con regole diverse: gli esercizi fra i turni, che hanno tabelle
proprie, e quello giocato al posto della X, che è una prova del catalogo legata
a un turno da ``GaraByeChallenge``.
"""

from __future__ import annotations

from typing import Any, Collection, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from ..base import db
from ..challenge.models import Challenge, ChallengeAttempt
from ..challenge.profile_service import copy_profile
from ..challenge.training_service import voce_di_storico
from ..challenge.usi import ProveDiGiocatore, UsoDegliEsercizi
from ..status_enum import GaraStatus
from .gara_bye_challenge import GaraByeChallenge
from .gara_challenge import GaraChallenge, GaraChallengeAttempt
from .models import Gara


class EserciziFraITurni(UsoDegliEsercizi):
    """Gli esercizi che si provano fra un turno e l'altro."""

    def prove_concluse(self, challenge_ids: Collection[int]) -> List[ProveDiGiocatore]:
        righe = (
            db.session.query(
                GaraChallenge.challenge_id,
                GaraChallengeAttempt.user_id,
                func.count(GaraChallengeAttempt.id),
            )
            .join(
                GaraChallengeAttempt,
                GaraChallengeAttempt.gara_challenge_id == GaraChallenge.id,
            )
            .filter(
                GaraChallenge.challenge_id.in_(challenge_ids),
                GaraChallengeAttempt.completed.is_(True),
            )
            .group_by(GaraChallenge.challenge_id, GaraChallengeAttempt.user_id)
        )
        return [ProveDiGiocatore(*riga) for riga in righe]

    def voci_di_storico(self, user_id: int) -> List[Dict[str, Any]]:
        prove = (
            GaraChallengeAttempt.query.options(
                joinedload(GaraChallengeAttempt.gara_challenge).joinedload(
                    GaraChallenge.challenge
                ),
                joinedload(GaraChallengeAttempt.gara_challenge).joinedload(
                    GaraChallenge.gara
                ),
            )
            .filter(
                GaraChallengeAttempt.user_id == user_id,
                GaraChallengeAttempt.completed.is_(True),
            )
            .all()
        )
        voci = []
        for prova in prove:
            gara_challenge = prova.gara_challenge
            challenge = getattr(gara_challenge, "challenge", None)
            if challenge is None:
                continue
            voci.append(
                voce_di_storico(
                    challenge=challenge,
                    score=prova.score,
                    passed=prova.passed,
                    attempted_at=prova.attempted_at,
                    source="gara",
                    # Una gara eliminata non si carica: il nome manca.
                    gara_name=getattr(gara_challenge.gara, "name", None),
                )
            )
        return voci


class EsercizioDellaX(UsoDegliEsercizi):
    """L'esercizio che si gioca al posto della X."""

    def prove_vincolate(self, user_id: int) -> Dict[int, Optional[str]]:
        # `gara_id` sulla prova è la colonna di prima del ponte (ADR-004): i
        # dati vecchi la portano ancora.
        senza_ponte = db.session.query(ChallengeAttempt.id).filter(
            ChallengeAttempt.user_id == user_id,
            ChallengeAttempt.gara_id.isnot(None),
        )
        vincolate: Dict[int, Optional[str]] = {riga.id: None for riga in senza_ponte}
        ponti = (
            GaraByeChallenge.query.options(joinedload(GaraByeChallenge.gara))
            .join(GaraByeChallenge.challenge_attempt)
            .filter(ChallengeAttempt.user_id == user_id)
        )
        for ponte in ponti:
            vincolate[ponte.challenge_attempt_id] = getattr(ponte.gara, "name", None)
        return vincolate

    def esercizio_ritirato(self, challenge: Challenge) -> None:
        """Alla disattivazione, le gare non concluse passano a **una** copia attiva.

        Disattivare un esercizio dice «non proponetelo piu'»: e' una decisione
        sul **catalogo**, non sulle gare che l'hanno gia' scelto. Una gara
        ancora da giocare pero' resterebbe con una prova che nessuno mantiene, e
        il direttore non se ne accorgerebbe finche' qualcuno non riposa.

        Una copia sola, condivisa da tutte le gare interessate: e' la stessa
        prova, e moltiplicarla riempirebbe il catalogo di voci identiche e
        indistinguibili. Il creatore e' il direttore della prima gara
        interessata (in ordine di id, cosi' l'esito e' riproducibile): serve un
        proprietario perche' la voce sia manutenibile da qualcuno, e quando le
        gare sono di direttori diversi la scelta e' arbitraria per forza — ma
        dichiarata, e non e' un permesso esclusivo.

        **Solo le gare non concluse**: una gara finita non deve proporre piu'
        niente a nessuno, e ripuntarla altrove riscriverebbe la configurazione
        con cui e' stata giocata, cioe' un pezzo della sua storia.
        """
        da_spostare = (
            db.session.query(Gara)
            .filter(
                Gara.x_challenge_id == challenge.id,
                Gara.status.notin_(
                    [GaraStatus.COMPLETED.value, GaraStatus.CANCELLED.value]
                ),
            )
            .order_by(Gara.id)
            .all()
        )
        if not da_spostare:
            return

        copia = Challenge(
            title=challenge.title,
            description=challenge.description,
            image_path=challenge.image_path,
            pass_fail_only=challenge.pass_fail_only,
            diagram_scene=challenge.diagram_scene,
            max_score=challenge.max_score,
            created_by_id=da_spostare[0].director_id,
            is_active=True,
        )
        copy_profile(challenge, copia)
        db.session.add(copia)
        db.session.flush()

        for gara in da_spostare:
            gara.x_challenge_id = copia.id
