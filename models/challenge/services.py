"""
Module: models/challenge/services.py
Purpose: Challenge domain services for business logic
Requirements: SPECIFICHE.md - Challenge management and statistics
"""

from __future__ import annotations

import logging
from typing import List, Optional, Dict, Any
from flask_babel import gettext as _
from sqlalchemy import desc

from ..base import db
from ..exceptions import ConflictError, NotFoundError, ValidationError
from ..transaction.manager import transactional
from .events import DrillOrigin
from .models import Challenge, ChallengeAttempt, ChallengeFavorite
from .recording import RecordingMode
from .usi import e_usato, prove_vincolate, ritira

logger = logging.getLogger(__name__)


class ChallengeService:
    """Service per la gestione delle sfide (challenges) e business logic.

    Gestisce il sistema di sfide individuali per l'allenamento e valutazione
    delle competenze dei giocatori, incluso:
    - CRUD operations per sfide
    - Sistema dei preferiti per i giocatori
    - Integrazione X-replacement per sostituzioni in campionato
    - Statistiche e cronologia tentativi
    """

    @staticmethod
    @transactional(domain="challenge")
    def create_challenge(
        description: str,
        image_path: str,
        pass_fail_only: bool = False,
        created_by_id: Optional[int] = None,
        diagram_scene: Optional[str] = None,
        title: Optional[str] = None,
        max_score: Optional[int] = None,
    ) -> Challenge:
        """Crea una nuova sfida nel sistema.

        Args:
            description: Descrizione della sfida e istruzioni per il giocatore
            image_path: Percorso all'immagine che illustra la sfida
            pass_fail_only: True se pass/fail, False se punteggio numerico
            created_by_id: ID del direttore/admin che ha creato la sfida (opzionale)
            diagram_scene: la scena del builder in JSON, se il drill e' stato
                disegnato invece che fotografato. ``None`` per le foto, ed e'
                cio' che dice se il disegno si potra' riaprire
            title: nome del drill. Facoltativo: senza, il drill si chiama col
                suo progressivo (``Drill 12``). La stringa vuota vale None —
                un titolo di soli spazi non e' un titolo
            max_score: punteggio massimo ottenibile. Facoltativo, e vietato
                sugli esercizi superato/non superato

        Returns:
            Challenge: L'oggetto sfida creato e persistito nel database

        Raises:
            ValidationError: max_score incoerente col tipo di esercizio
        """
        max_score = ChallengeService._validate_max_score(max_score, pass_fail_only)

        challenge = Challenge(
            title=(title or "").strip() or None,
            description=description,
            pass_fail_only=pass_fail_only,
            image_path=image_path,
            created_by_id=created_by_id,
            diagram_scene=diagram_scene,
            max_score=max_score,
        )

        db.session.add(challenge)
        return challenge

    @staticmethod
    @transactional(domain="challenge")
    def update_challenge(
        challenge_id: int,
        description: Optional[str] = None,
        image_path: Optional[str] = None,
        pass_fail_only: Optional[bool] = None,
        is_active: Optional[bool] = None,
        diagram_scene: Optional[str] = None,
        title: Optional[str] = None,
        max_score: Optional[int] = None,
        clear_max_score: bool = False,
    ) -> Challenge:
        """Aggiorna una sfida esistente con validazione.

        Args:
            challenge_id: ID della sfida da modificare
            description: Nuova descrizione (mantiene esistente se None)
            image_path: Nuovo percorso immagine (mantiene esistente se None)
            pass_fail_only: Nuovo tipo di scoring (mantiene esistente se None)
            is_active: Nuovo stato attivo/inattivo (mantiene esistente se None)
            diagram_scene: Nuova scena del builder (mantiene esistente se None)
            title: nuovo titolo. ``None`` non tocca niente — il campo non e'
                stato inviato; la **stringa vuota** invece toglie il titolo, ed
                e' quello che arriva da chi svuota la casella nel modulo. Senza
                questa distinzione un titolo, una volta messo, non si potrebbe
                piu' togliere

        Returns:
            Challenge: L'oggetto sfida aggiornato

        Raises:
            404: Se la sfida non esiste
        """
        challenge = db.session.get(Challenge, challenge_id)
        if not challenge:
            raise ValueError("Challenge non trovata")

        # Aggiorna solo i campi specificati (pattern partial update)
        if title is not None:
            challenge.title = title.strip() or None
        if description is not None:
            challenge.description = description
        if image_path is not None:
            challenge.image_path = image_path
        if diagram_scene is not None:
            challenge.diagram_scene = diagram_scene
        if pass_fail_only is not None:
            challenge.pass_fail_only = pass_fail_only
        # Il passaggio attivo→disattivato si legge prima di scriverlo: dopo,
        # `is_active` vale False sia per chi lo era gia' sia per chi lo diventa
        # ora, e la copia scatterebbe a ogni salvataggio.
        disattivato_ora = (
            is_active is not None and not is_active and bool(challenge.is_active)
        )
        if is_active is not None:
            challenge.is_active = is_active

        # Il tetto si toglie **solo** su richiesta esplicita: `None` qui vuol
        # dire «campo non inviato», non «azzera». Senza `clear_max_score` una
        # qualsiasi modifica parziale — cambiare il titolo dal builder —
        # cancellerebbe in silenzio il massimo gia' impostato.
        if clear_max_score:
            challenge.max_score = None
        elif max_score is not None:
            challenge.max_score = ChallengeService._validate_max_score(
                max_score, challenge.pass_fail_only
            )

        # Un esercizio che diventa superato/non superato non puo' tenersi un
        # tetto di punteggio: resterebbe scritto da qualche parte senza piu'
        # nessuno che lo legge, pronto a ricomparire se un domani torna a
        # punteggio con un valore che nessuno ha piu' scelto.
        if challenge.pass_fail_only:
            challenge.max_score = None

        if disattivato_ora:
            ritira(challenge)

        return challenge

    @staticmethod
    def _validate_score_against_max(challenge: Challenge, score: int) -> None:
        """Un punteggio non puo' superare il tetto dichiarato dall'esercizio.

        Rifiutare qui e non a schermo: la schermata di allenamento limita gia'
        il tastierino, ma la POST la puo' fare chiunque, e un 40 su una prova
        che arriva a 15 falserebbe per sempre il record personale e la
        classifica dell'esercizio, senza che niente segnali l'anomalia.

        Un esercizio **senza** tetto (``max_score`` a NULL) non ha nulla da
        verificare: e' il caso normale, ed e' una scelta, non un dato mancante.
        """
        if score is None or challenge.max_score is None:
            return
        if score > challenge.max_score:
            raise ValidationError(
                f"Il punteggio massimo di questo esercizio è " f"{challenge.max_score}"
            )
        if score < 0:
            raise ValidationError("Il punteggio non può essere negativo")

    @staticmethod
    def _validate_max_score(
        max_score: Optional[int], pass_fail_only: bool
    ) -> Optional[int]:
        """Il tetto di punteggio e' facoltativo, ma non arbitrario.

        ``None`` resta ``None``: dice «questo esercizio non ha un tetto», ed e'
        una risposta legittima — ci sono prove che si ripetono finche' non si
        sbaglia. Quello che non e' legittimo e' un tetto su un esercizio
        superato/non superato (li' il punteggio e' la rappresentazione 1/0
        dell'esito, non una misura) o un tetto a zero, che renderebbe l'unico
        punteggio ammesso lo zero.
        """
        if max_score is None:
            return None
        if pass_fail_only:
            raise ValidationError(
                "Un esercizio superato/non superato non ha un punteggio massimo"
            )
        try:
            valore = int(max_score)
        except (TypeError, ValueError):
            raise ValidationError("Il punteggio massimo deve essere un numero")
        if valore <= 0:
            raise ValidationError("Il punteggio massimo deve essere maggiore di zero")
        return valore

    @staticmethod
    def get_all_challenges() -> List[Challenge]:
        """Recupera tutte le sfide (incluse quelle inattive) - solo per admin."""
        return db.session.query(Challenge).all()

    @staticmethod
    def get_active_challenges() -> List[Challenge]:
        """Recupera solo le sfide attive visibili ai giocatori."""
        return db.session.query(Challenge).filter_by(is_active=True).all()

    @staticmethod
    def get_user_challenges(user_id: int) -> Dict[str, List[Challenge]]:
        """Organizza sfide attive per relazione con l'utente specificato.

        Args:
            user_id: ID del giocatore per cui organizzare le sfide

        Returns:
            Dict con chiavi:
            - 'favorites': Sfide contrassegnate come preferite dall'utente
            - 'attempted': Sfide già tentate dall'utente (con cronologia)
            - 'general': Sfide mai tentate dall'utente (catalogo generale)
        """
        # Recupera solo sfide attive per evitare confusione
        all_challenges = ChallengeService.get_active_challenges()

        # Identifica preferiti dell'utente tramite relazione ChallengeFavorite
        favorite_ids = {
            fav.challenge_id
            for fav in db.session.query(ChallengeFavorite)
            .filter_by(user_id=user_id)
            .all()
        }
        favorites = [c for c in all_challenges if c.id in favorite_ids]

        # Identifica sfide già tentate dall'utente (cronologia)
        attempted_ids = {
            att.challenge_id
            for att in db.session.query(ChallengeAttempt)
            .filter_by(user_id=user_id)
            .all()
        }
        attempted = [c for c in all_challenges if c.id in attempted_ids]

        # Catalogo generale: sfide non ancora tentate dall'utente
        general = [c for c in all_challenges if c.id not in attempted_ids]

        return {"favorites": favorites, "attempted": attempted, "general": general}

    @staticmethod
    def get_catalog_data(user_id: Optional[int] = None) -> Dict[str, Any]:
        """Get complete data structure for challenge catalog (active only)."""
        # Everyone sees only active challenges
        all_challenges = ChallengeService.get_active_challenges()

        result = {
            "all_challenges": all_challenges,
            "my_challenges": [],
            "favorite_challenges": [],
            "user_favorites": set(),
        }

        if user_id:
            # Get user's created active challenges
            my_challenges = (
                db.session.query(Challenge)
                .filter_by(created_by_id=user_id, is_active=True)
                .all()
            )
            result["my_challenges"] = my_challenges

            # Get user's favorites (only from active challenges)
            favorite_ids = {
                fav.challenge_id
                for fav in db.session.query(ChallengeFavorite)
                .filter_by(user_id=user_id)
                .all()
            }
            result["user_favorites"] = favorite_ids
            result["favorite_challenges"] = [
                c for c in all_challenges if c.id in favorite_ids
            ]

        return result

    @staticmethod
    @transactional(domain="challenge")
    def start_challenge_attempt(
        user_id: int,
        challenge_id: int,
        variant_id: Optional[int] = None,
    ) -> ChallengeAttempt:
        """Apre una prova, da chiudere poi col suo risultato."""
        attempt = ChallengeAttempt(
            user_id=user_id,
            challenge_id=challenge_id,
            variant_id=variant_id,
        )
        db.session.add(attempt)
        db.session.flush()  # chi la apre ne usa subito l'id
        return attempt

    @staticmethod
    @transactional(domain="challenge")
    def complete_challenge_attempt(
        attempt_id: int,
        score: Optional[int] = None,
        passed: Optional[bool] = None,
        notes: Optional[str] = None,
    ) -> ChallengeAttempt:
        """Chiude una prova aperta col suo risultato.

        Una prova si chiude **una volta sola**: richiuderla ne riscriverebbe il
        punteggio e ripubblicherebbe l'evento, cioè XP e serie pagati di nuovo
        per la stessa prova. Chi deve correggere una prova sbagliata la toglie
        (`delete_attempt`) e la rifà.

        Il massimo dell'esercizio vale anche qui, e non solo in
        `record_attempt`: questa è la porta da cui passa ogni chiusura. Sugli
        esercizi a sequenza il punteggio discende dai colpi già registrati
        (ADR-066) e non c'è un numero digitato da verificare.

        Raises:
            ConflictError: la prova è già stata chiusa
            ValidationError: il punteggio supera il massimo dell'esercizio
        """
        attempt = db.session.get(ChallengeAttempt, attempt_id)
        if not attempt:
            raise ValueError("Tentativo challenge non trovato")
        if attempt.completed:
            raise ConflictError(_("Questa prova è già stata registrata."))

        challenge = attempt.challenge
        if (
            not challenge.pass_fail_only
            and score is not None
            and not RecordingMode.parse(challenge.recording_mode).is_sequence
        ):
            ChallengeService._validate_score_against_max(challenge, score)

        attempt.complete_attempt(score=score, passed=passed)
        if notes:
            attempt.notes = notes

        # Gamification: completare un drill può sbloccare achievement
        # (challenge_master, drill_addict, perfectionist). Cross-dominio con
        # errori isolati — un fallimento gamification non blocca il drill.
        try:
            from models.gamification.achievement_service import AchievementService

            AchievementService.reconcile_achievements(attempt.user_id)
        except Exception:
            logger.exception(
                "Achievement non riconciliati dopo la prova %s dell'utente %s",
                attempt.id,
                attempt.user_id,
            )

        # Una prova nata in una scheda lo dice (ADR-072): le serie la contano,
        # l'XP no — lo paga la seduta.
        ChallengeService.annuncia_prova_conclusa(
            attempt,
            DrillOrigin.SHEET if attempt.training_entry_id else DrillOrigin.CATALOG,
        )

        return attempt

    @staticmethod
    def is_gara_attempt(attempt: ChallengeAttempt) -> bool:
        """La prova appartiene a una gara: è quella giocata al posto della X."""
        return attempt.id in prove_vincolate(attempt.user_id)

    @staticmethod
    def catalog_attempts_query(user_id: int, challenge_id: int):
        """Le prove concluse fatte **dal catalogo**, e solo quelle.

        Fuori restano le prove nate in una scheda e quella giocata al posto
        della X: sono le sole che «Annulla l'ultima» può togliere, quindi è da
        qui che la schermata di allenamento sceglie quale.
        """
        return ChallengeAttempt.query.filter(
            ChallengeAttempt.user_id == user_id,
            ChallengeAttempt.challenge_id == challenge_id,
            ChallengeAttempt.completed.is_(True),
            ChallengeAttempt.training_entry_id.is_(None),
            ChallengeAttempt.id.notin_(prove_vincolate(user_id)),
        )

    @staticmethod
    def refuse_unless_catalog_total(attempt: ChallengeAttempt) -> None:
        """La chiusura col totale digitato vale solo per le prove del catalogo.

        Le altre hanno ciascuna la sua porta, con i suoi controlli, e questa
        non deve diventarne una seconda: la prova della X si chiude col limite
        del turno, dalla gara, quella nata in una scheda
        la scrive la seduta (ADR-072), e in una prova a sequenza il punteggio
        discende dai colpi (ADR-066).

        Raises:
            ConflictError: prova di gara o di scheda
            ValidationError: esercizio che si registra colpo per colpo
        """
        if attempt.training_entry_id is not None:
            raise ConflictError(
                _("Questa prova appartiene a una scheda: si segna dalla seduta.")
            )
        if ChallengeService.is_gara_attempt(attempt):
            raise ConflictError(
                _("Questa prova appartiene a una gara: si registra da lì.")
            )
        if RecordingMode.parse(attempt.challenge.recording_mode).is_sequence:
            raise ValidationError(
                _("Questo esercizio si registra colpo per colpo, non col totale.")
            )

    @staticmethod
    @transactional(domain="challenge")
    def set_attempt_notes(
        attempt_id: int, user_id: int, notes: str
    ) -> ChallengeAttempt:
        """Le note di una prova, scritte da chi l'ha giocata.

        Il testo vuoto **toglie** la nota: è quello che deve succedere a chi
        svuota la casella e risalva.
        """
        from ..exceptions import PermissionDeniedError

        attempt = db.session.get(ChallengeAttempt, attempt_id)
        if attempt is None:
            raise NotFoundError(_("Prova non trovata"))
        if attempt.user_id != user_id:
            raise PermissionDeniedError(_("Questa prova non è tua"))
        attempt.notes = (notes or "").strip() or None
        return attempt

    @staticmethod
    @transactional(domain="challenge")
    def delete_attempt(
        attempt_id: int, actor_id: int, actor_is_admin: bool = False
    ) -> int:
        """Cancella una prova sbagliata, e disfa quello che aveva prodotto.

        **Perche' si puo' cancellare.** Una prova si registra in un gesto solo,
        col telefono in mano, mentre si gioca: il tasto sbagliato si preme, e
        senza una via d'uscita l'unico rimedio sarebbe falsare il resto per
        compensare. Vale sia per l'«annulla» della schermata di allenamento sia
        per lo storico del profilo, che sono lo stesso bisogno a due distanze.

        **Perche' l'XP torna indietro.** Il completamento aveva pagato XP
        (``handle_challenge_attempt_completed_for_xp``). Cancellare la riga
        senza restituirlo lascerebbe un modo banale di guadagnare livelli:
        registra, annulla, ripeti. La restituzione e' una **transazione
        compensativa** — un movimento negativo, non la cancellazione del
        movimento originale — cosi' il registro racconta quello che e'
        successo davvero invece di far finta che non sia successo niente.

        Due conseguenze restano volutamente in piedi:

        - la **serie settimanale**: dice «questa settimana ti sei allenato», e
          una prova annullata per un tasto sbagliato non cambia il fatto che
          quella sera eri al tavolo;
        - i **traguardi gia' sbloccati**: si riconciliano da soli al prossimo
          giro, e togliere un traguardo a chi l'ha visto comparire e' una
          punizione sproporzionata per un errore di battitura.

        Returns:
            L'id dell'esercizio a cui la prova apparteneva.

        Raises:
            NotFoundError: la prova non esiste
            PermissionDeniedError: non e' la prova di chi la sta cancellando
            ConflictError: la prova e' nata in una scheda o appartiene a una gara
        """
        from ..exceptions import PermissionDeniedError

        attempt = db.session.get(ChallengeAttempt, attempt_id)
        if attempt is None:
            raise NotFoundError("Prova non trovata")
        if attempt.user_id != actor_id and not actor_is_admin:
            raise PermissionDeniedError("Questa prova non è tua")
        # Di qui si tolgono solo le prove del catalogo. Quella nata in una
        # scheda sta sotto una casella che la rilegge (ADR-072): toglierla da
        # fuori lascerebbe «4 su 5» con quattro prove dietro, e si corregge
        # dalla seduta. Quella giocata al posto della X vale per la classifica
        # di una gara, e la tocca chi dirige.
        if attempt.training_entry_id is not None:
            raise ConflictError(
                _("Questa prova appartiene a una scheda: si corregge dalla seduta.")
            )
        if ChallengeService.is_gara_attempt(attempt):
            raise ConflictError(
                _("Questa prova appartiene a una gara: non si cancella da qui.")
            )

        challenge_id = attempt.challenge_id
        user_id = attempt.user_id
        # Il giorno della prova serve al ricalcolo: se quella settimana resta
        # viva per altra attività, la serie non si tocca.
        tolta_il = attempt.attempted_at.date() if attempt.attempted_at else None
        ChallengeService._refund_xp_for_attempt(attempt)
        db.session.delete(attempt)
        db.session.flush()  # la riga deve essere sparita PRIMA del ricalcolo
        ChallengeService._recompute_after_removal(user_id, tolta_il)
        return challenge_id

    @staticmethod
    def _recompute_after_removal(user_id: int, removed_on=None) -> None:
        """Rimette in riga serie settimanali e traguardi dopo la prova tolta.

        **Ricalcola, non sottrae**: se altri esercizi reggono comunque la serie
        o il traguardo, non cambia niente. Chi si allena tutti i giorni non deve
        perdere la serie per un tocco sbagliato.

        Best-effort come il resto del ponte con la gamification, e per la stessa
        ragione: il dato sbagliato tolto vale piu' di un contatore perfetto. Se
        qui esplode qualcosa, la prova resta cancellata e l'errore resta nel log.
        """
        try:
            from models.gamification.recalc_service import GamificationRecalcService

            GamificationRecalcService.recompute_after_drill_removed(
                user_id, removed_on=removed_on
            )
        except Exception:
            logger.warning(
                "Ricalcolo di serie e traguardi non riuscito per l'utente %s",
                user_id,
                exc_info=True,
            )

    @staticmethod
    def _refund_xp_for_attempt(attempt: ChallengeAttempt) -> None:
        """Restituisce l'XP pagato per questa prova, se era stato pagato.

        Best-effort come il resto del ponte con la gamification: se la
        restituzione fallisce, la cancellazione va avanti lo stesso — il dato
        sbagliato tolto vale piu' di un saldo XP perfetto, e resta nel log.

        Non tutte le prove hanno pagato: in gara pagano solo le prime del
        turno (i tentativi successivi sono lo stesso drill, riprovato). Per
        questo si cerca il movimento invece di dedurne l'importo: se non c'e',
        non c'e' niente da rendere.
        """
        try:
            import json

            from models.gamification.level_service import LevelService
            from models.gamification.models import XPTransaction, XPTransactionType

            movimenti = (
                XPTransaction.query.filter(
                    XPTransaction.user_id == attempt.user_id,
                    XPTransaction.transaction_type
                    == XPTransactionType.CHALLENGE_COMPLETION,
                    XPTransaction.related_entities.isnot(None),
                )
                .order_by(XPTransaction.id.desc())
                .limit(200)
                .all()
            )
            for movimento in movimenti:
                try:
                    legami = json.loads(movimento.related_entities or "{}")
                except ValueError:
                    continue
                if legami.get("challenge_attempt_id") != attempt.id:
                    continue
                # Gli id dei tentativi di gara si sovrappongono a questi: un
                # movimento di un esercizio fra i turni — o la sua
                # restituzione — non e' di questa prova. Fino al 2026-09-13 lo
                # si prendeva, e una restituzione di gara faceva credere «gia'
                # restituito» anche all'allenamento. I movimenti scritti prima
                # della provenienza esplicita si distinguono dall'esercizio.
                if "gara_challenge_id" in legami:
                    continue
                if legami.get("challenge_id") not in (None, attempt.challenge_id):
                    continue
                if movimento.xp_amount <= 0:
                    return  # gia' restituito: non si rende due volte
                LevelService.award_xp(
                    user_id=attempt.user_id,
                    xp_amount=-movimento.xp_amount,
                    transaction_type=XPTransactionType.CHALLENGE_COMPLETION,
                    reason="Prova annullata",
                    related_entities={
                        "challenge_id": attempt.challenge_id,
                        "challenge_attempt_id": attempt.id,
                        "refund_of": movimento.id,
                    },
                )
                return
        except Exception:
            logger.warning(
                "Restituzione XP non riuscita per la prova %s",
                attempt.id,
                exc_info=True,
            )

    @staticmethod
    def annuncia_prova_conclusa(
        attempt: ChallengeAttempt,
        origin: "DrillOrigin",
        attempt_number: int = 1,
        gara_id: Optional[int] = None,
    ) -> None:
        """Annuncia che un drill è stato completato (XP, streak).

        Best-effort come le notifiche: un ascoltatore che esplode non deve far
        perdere il punteggio appena registrato, che è il dato importante.
        """
        from models.events.base import EventBus

        from .events import ChallengeAttemptCompletedEvent

        try:
            challenge = attempt.challenge or db.session.get(
                Challenge, attempt.challenge_id
            )
            EventBus.publish(
                ChallengeAttemptCompletedEvent(
                    attempt_id=attempt.id,
                    challenge_id=attempt.challenge_id,
                    challenge_name=(challenge.get_display_name() if challenge else ""),
                    user_id=attempt.user_id,
                    origin=origin.value,
                    score=attempt.score,
                    passed=attempt.passed,
                    gara_id=gara_id,
                    attempt_number=attempt_number,
                )
            )
        except Exception:  # pragma: no cover - la gamification non blocca mai
            logger.warning("Evento di drill completato non pubblicato", exc_info=True)

    @staticmethod
    @transactional(domain="challenge")
    def toggle_favorite(user_id: int, challenge_id: int) -> bool:
        """Toggle challenge as favorite. Returns True if added, False if removed."""
        favorite = (
            db.session.query(ChallengeFavorite)
            .filter_by(user_id=user_id, challenge_id=challenge_id)
            .first()
        )

        if favorite:
            db.session.delete(favorite)
            return False
        else:
            favorite = ChallengeFavorite(user_id=user_id, challenge_id=challenge_id)
            db.session.add(favorite)
            return True

    @staticmethod
    def get_admin_statistics() -> List[Dict[str, Any]]:
        """Get statistics for all challenges (admin view)."""
        challenges = Challenge.query.all()
        return [
            {"challenge": challenge, "stats": challenge.get_statistics()}
            for challenge in challenges
        ]

    @staticmethod
    def get_user_challenge_history(user_id: int) -> List[ChallengeAttempt]:
        """Get user's complete challenge attempt history."""
        return (
            ChallengeAttempt.query.filter_by(user_id=user_id, completed=True)
            .order_by(desc("attempted_at"))
            .all()
        )

    @staticmethod
    @transactional(domain="challenge")
    def delete_challenge(challenge_id: int) -> None:
        """Elimina una sfida con logica intelligente per preservare integrità dati.

        Strategia di eliminazione:
        - Hard delete: se mai utilizzata (nessuna prova, gara, esame, scheda...)
        - Soft delete: se utilizzata, marca is_active=False per nascondere

        Args:
            challenge_id: ID della sfida da eliminare

        Raises:
            404: Se la sfida non esiste

        Note:
            La soft delete preserva l'integrità referenziale per cronologie
            e statistiche esistenti, mentre nasconde la sfida dai cataloghi.
        """
        challenge = db.session.get(Challenge, challenge_id)
        if not challenge:
            raise ValueError("Challenge non trovata")

        if not e_usato(challenge_id):
            # Hard delete: rimozione completa dal database (mai utilizzata)
            db.session.delete(challenge)
        else:
            # Soft delete: marca inattiva ma preserva per dati storici
            challenge.is_active = False
            # Cancellare si comporta come disattivare: le gare non concluse
            # passano a una copia attiva della stessa prova, così chi riposa
            # trova comunque qualcosa da giocare. Senza, la gara resterebbe su
            # un esercizio che il catalogo non mostra più a nessuno.
            ritira(challenge)

    @staticmethod
    def record_attempt(
        user_id: int,
        challenge_id: int,
        score: Optional[int] = None,
        passed: Optional[bool] = None,
        notes: Optional[str] = None,
        variant_id: Optional[int] = None,
    ) -> ChallengeAttempt:
        """Registra una prova già conclusa: aprire e chiudere sono un gesto solo.

        Chi si allena non «apre un tentativo»: gioca, e dice com'è andata. La
        schermata di allenamento del catalogo passa di qui, così una prova
        costa **una** richiesta invece delle quattro del flusso a due pagine.

        La validazione sta **prima** della creazione, e non è pignoleria:
        ``start_challenge_attempt`` e ``complete_challenge_attempt`` sono due
        transazioni distinte, quindi un esito mancante scoperto solo dalla
        seconda lascerebbe a DB una riga ``completed=False`` che nessuno chiude
        più. Righe così non danno errore da nessuna parte: falsano in silenzio
        il conteggio dei drill completati, che è quello che apre i gate di
        gamification.

        Args:
            user_id: chi ha giocato
            challenge_id: il drill provato
            score: punteggio ottenuto — richiesto sui drill numerici
            passed: esito — richiesto sui drill riuscita-o-no
            notes: appunto facoltativo sulla prova
            variant_id: con quale variante dell'esercizio (dx/sx, A/B) è stata
                fatta la prova. Facoltativa anche quando le varianti ci sono:
                chi non lo dice registra una prova generica, e non gli si
                inventa un lato

        Returns:
            ChallengeAttempt: la prova completata e persistita

        Raises:
            NotFoundError: il drill non esiste
            ValidationError: manca il dato che quel tipo di drill richiede, o
                la variante è di un altro esercizio
        """
        challenge = db.session.get(Challenge, challenge_id)
        if challenge is None:
            raise NotFoundError("Drill non trovato")

        # Colpo per colpo il punteggio **discende** dai colpi (ADR-066): un
        # totale scritto a mano accanto sarebbe un secondo segnapunti, e i due
        # si contraddirebbero al primo tocco.
        if RecordingMode.parse(challenge.recording_mode).is_sequence:
            raise ValidationError(
                _("Questo esercizio si registra colpo per colpo, non col totale.")
            )

        if challenge.pass_fail_only:
            if passed is None:
                raise ValidationError("Serve dire se la prova è stata superata o no")
        elif score is None:
            raise ValidationError("Serve il punteggio ottenuto")
        else:
            ChallengeService._validate_score_against_max(challenge, score)

        # Stessa regola della validazione qui sopra: prima di creare. Una
        # variante di un altro esercizio non darebbe errore da nessuna parte —
        # la chiave esterna è soddisfatta — e la prova finirebbe nel conto del
        # lato sbagliato di un esercizio che non c'entra.
        if variant_id is not None and variant_id not in {
            v.id for v in challenge.variants
        }:
            raise ValidationError(_("Questa variante non è di questo esercizio"))

        attempt = ChallengeService.start_challenge_attempt(
            user_id=user_id,
            challenge_id=challenge_id,
            variant_id=variant_id,
        )

        return ChallengeService.complete_challenge_attempt(
            attempt_id=attempt.id,
            score=score,
            passed=passed,
            notes=notes,
        )
