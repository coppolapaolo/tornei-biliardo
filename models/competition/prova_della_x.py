"""La prova giocata al posto della X.

Chi riposa può giocare un esercizio invece di prendere la vittoria e basta: il
punteggio diventa la sua differenza triangoli di quel turno (SPECIFICHE.md,
«Strategia di abbinamento»). È una regola della gara, e sta qui: l'esercizio
non sa che cosa vale in classifica (ADR-004, ADR-098).

Il percorso: ``inizia`` apre la prova, ``dichiara`` ne registra il punteggio,
``convalida`` è del direttore e solo da lì il punteggio arriva sulla partita.
"""

from __future__ import annotations

from typing import List, Optional

from flask_babel import gettext as _

from ..base import db
from ..challenge.events import DrillOrigin
from ..challenge.models import Challenge, ChallengeAttempt
from ..challenge.recording import RecordingMode
from ..challenge.services import ChallengeService
from ..classification.classifica_di_turno import aggiorna_classifiche
from ..exceptions import ConflictError, PermissionDeniedError, ValidationError
from ..match.models import Match
from ..transaction.manager import transactional
from .gara_bye_challenge import GaraByeChallenge
from .models import Gara


class ProvaDellaXService:
    """Scegliere, giocare e convalidare la prova al posto della X."""

    @staticmethod
    def esercizi_offribili(
        includi_id: Optional[int] = None,
    ) -> List[Challenge]:
        """Gli esercizi che si possono offrire per la X, in ordine di nome.

        Attivi e **a punteggio**: il punteggio della X e' una differenza
        triangoli, che un esercizio superato/non superato non produce. Il
        criterio sta qui una volta sola perche' e' lo stesso che il motore
        applica leggendo la scelta, e due copie sarebbero due copie destinate a
        divergere — la divergenza si vedrebbe solo il giorno in cui un direttore
        sceglie un esercizio che poi il motore rifiuta.

        `includi_id` aggiunge in coda l'esercizio **gia' scelto** da una gara
        anche se nel frattempo e' stato disattivato. Senza, il modulo di
        modifica non avrebbe piu' la sua opzione: e siccome il campo e'
        obbligatorio, chi aprisse la gara per cambiarne il nome si troverebbe
        costretto a sceglierne un altro. La disattivazione nel catalogo
        cambierebbe cosi' la gara passando per la mano di chi non voleva
        toccarla.
        """
        offribili = (
            db.session.query(Challenge)
            .filter_by(is_active=True, pass_fail_only=False)
            # Con estrazione no: la prova della X fa classifica, e a due
            # giocatori uscirebbero consegne diverse (#452).
            .filter(Challenge.recording_mode != RecordingMode.DRAW.value)
            .order_by(Challenge.title, Challenge.id)
            .all()
        )
        if includi_id and not any(c.id == includi_id for c in offribili):
            gia_scelto = db.session.get(Challenge, includi_id)
            if gia_scelto is not None and not gia_scelto.pass_fail_only:
                offribili.append(gia_scelto)
        return offribili

    @staticmethod
    def esercizio_della_gara(gara_id: int) -> Optional[Challenge]:
        """L'esercizio che si gioca al posto della X in questa gara.

        Lo sceglie **sempre** il direttore, in fase di creazione o modifica
        della gara (issue #267): qui non c'e' nessuna selezione automatica, e
        non e' una semplificazione ma la regola. La versione precedente pescava
        dal catalogo il meno usato, il che rendeva imprevedibile per il
        direttore cosa sarebbe stato chiesto ai suoi giocatori.

        Sta sulla **gara** e non sul turno: a numero dispari riposa una persona
        diversa a ogni turno, e un esercizio che cambia renderebbe le prove di
        due giocatori non confrontabili pur finendo nella stessa classifica.

        Un esercizio **disattivato nel catalogo resta** quello della gara che
        l'aveva scelto: disattivare vuol dire «non proporlo piu' per le scelte
        nuove», non «toglilo da dove e' gia' in uso». Stesso principio di
        `break_player_id` (ADR-056): una decisione gia' presa non si riscrive
        perche' la regola e' cambiata dopo.

        Restituisce ``None`` solo quando non c'e' proprio niente da giocare:
        nessuna scelta (gare create prima di questa regola), esercizio
        cancellato, o diventato a esito booleano — che non e' una questione di
        visibilita' nel catalogo ma di sostanza, perche' un superato/non
        superato non produce la differenza triangoli che serve. **Non** si
        sostituisce mai con un altro: sarebbe di nuovo l'applicazione che
        sceglie al posto del direttore, per giunta in un momento in cui nessuno
        sta guardando.
        """
        gara = db.session.get(Gara, gara_id)
        if gara is None or not gara.x_challenge_id:
            return None

        # `scelto is None` non e' paranoia: su uno schema costruito dal modello
        # la chiave esterna c'e' e un id orfano non si scrive, ma in produzione
        # la colonna nasce da un `ALTER TABLE ADD COLUMN`, che in SQLite non puo'
        # creare vincoli. Le due meta' del mondo hanno schemi diversi.
        scelto = db.session.get(Challenge, gara.x_challenge_id)
        if scelto is None or scelto.pass_fail_only:
            return None
        return scelto

    @staticmethod
    @transactional(domain="competition")
    def inizia(
        user_id: int,
        gara_id: int,
        round_number: int,
        challenge_id: Optional[int] = None,
    ) -> ChallengeAttempt:
        """Apre la prova che il giocatore gioca al posto della X.

        Authz: l'utente deve avere DAVVERO un bye in (gara_id, round_number).
        Il bye è materializzato da round-creation come un Match(is_bye=True,
        player1_id=user_id). Senza questa verifica un qualsiasi utente loggato
        potrebbe fabbricare un bye (e quindi una vittoria in classifica) per
        una gara/turno a cui non ha titolo (IDOR a livello service).
        """
        has_bye = (
            db.session.query(Match.id)
            .filter_by(
                gara_id=gara_id,
                round_number=round_number,
                player1_id=user_id,
                is_bye=True,
            )
            .first()
            is not None
        )
        if not has_bye:
            raise PermissionDeniedError(_("Nessuna X da sostituire in questo turno."))

        final_challenge_id: int
        if challenge_id is None:
            challenge = ProvaDellaXService.esercizio_della_gara(gara_id)
            if not challenge:
                # Non si ripiega su un esercizio qualsiasi: la scelta e' del
                # direttore (issue #267). Qui ci si arriva solo con una gara
                # creata prima di quella regola, o con l'esercizio scelto poi
                # disattivato — in entrambi i casi c'e' una configurazione da
                # sistemare, e il messaggio deve dire quella.
                raise ValidationError(
                    _(
                        "Il direttore non ha ancora scelto l'esercizio da "
                        "giocare al posto della X in questa gara."
                    )
                )
            final_challenge_id = challenge.id
        else:
            final_challenge_id = challenge_id

        attempt = ChallengeService.start_challenge_attempt(
            user_id=user_id,
            challenge_id=final_challenge_id,
        )
        # Deprecati: la gara della prova la dice il ponte qui sotto. Si scrivono
        # ancora perché le statistiche d'uso li leggono.
        attempt.gara_id = gara_id
        attempt.round_number = round_number

        ponte = GaraByeChallenge.create_for_bye(
            gara_id=gara_id, user_id=user_id, round_number=round_number
        )
        ponte.challenge_attempt_id = attempt.id
        db.session.add(ponte)

        return attempt

    @staticmethod
    @transactional(domain="competition")
    def dichiara(
        attempt_id: int, score: int, notes: Optional[str] = None
    ) -> ChallengeAttempt:
        """Il giocatore dichiara il punteggio della prova.

        La transazione è sua: il punteggio dichiarato si salva qui, e non
        perché più sotto l'handler dell'XP salva la sessione per conto proprio.
        """
        attempt = db.session.get(ChallengeAttempt, attempt_id)
        if not attempt:
            raise ValueError(_("Tentativo non trovato"))
        # Il giocatore dichiara il punteggio una volta sola: richiudere
        # ripubblicherebbe l'evento. Chi corregge dopo è il direttore, da
        # `convalida`.
        if attempt.completed:
            raise ConflictError(_("Questa prova è già stata registrata."))

        bye_challenge = GaraByeChallenge.query.filter_by(
            challenge_attempt_id=attempt_id
        ).first()

        # Il punteggio va verificato PRIMA di scriverlo: è il giocatore stesso
        # a dichiararlo, e senza un limite superiore un valore fuori scala
        # finirebbe dritto in classifica (SPECIFICHE.md riga 65).
        limite = ProvaDellaXService._limite_del_punteggio(
            gara_id=(bye_challenge.gara_id if bye_challenge else attempt.gara_id),
            round_number=(
                bye_challenge.round_number if bye_challenge else attempt.round_number
            ),
            user_id=attempt.user_id,
        )
        if limite is not None and not 0 <= score <= limite:
            raise ValidationError(
                _(
                    "Il punteggio della prova deve essere compreso fra 0 e "
                    "%(massimo)s, la differenza più ampia ottenibile in questo "
                    "turno.",
                    massimo=limite,
                )
            )

        attempt.complete_attempt(score=score, passed=None)

        if notes:
            attempt.notes = notes

        if bye_challenge:
            bye_challenge.complete_with_attempt(attempt_id)

        # Il punteggio **non** arriva ancora sul match: lo porta li' la
        # validazione del direttore (`convalida`). A dichiararlo e'
        # il giocatore stesso, e a differenza di una partita non c'e' un
        # avversario che possa smentirlo — la doppia conferma, qui, non esiste
        # per costruzione. Finche' nessuno valida, la prova e' giocata e non
        # conta, che e' uno stato legittimo e non un dato mancante.

        # Il drill giocato al posto di un match resta un drill: vale per
        # l'abitudine settimanale come qualunque altro. Il bye equivalente non
        # pubblica `MatchCompletedEvent` (il Match nasce già completed, senza
        # passare dal servizio), quindi qui non si paga niente due volte.
        ChallengeService.annuncia_prova_conclusa(
            attempt,
            DrillOrigin.GARA,
            gara_id=(bye_challenge.gara_id if bye_challenge else attempt.gara_id),
        )

        return attempt

    @staticmethod
    def _limite_del_punteggio(
        gara_id: Optional[int], round_number: Optional[int], user_id: int
    ) -> Optional[int]:
        """Quanto può valere al massimo la prova giocata al posto della X.

        `SPECIFICHE.md` riga 65: la prova dà «un punteggio da zero alla massima
        differenza rack raggiungibile in quella gara». La differenza più ampia
        è vincere senza concedere nulla, quindi il massimo è la distanza del
        turno.

        ADR-027: la distanza si legge dal match (`effective_distance`), non da
        `gara.distance` — altrimenti gli override per turno si perdono e in un
        turno «al 3» dentro una gara «al 5» si accetterebbero punteggi fino a 5.

        Restituisce `None` quando per quel turno non esiste (ancora) una
        partita con la X: non c'è scala su cui misurare, e un limite inventato
        sarebbe peggio di nessun limite.
        """
        if not gara_id or not round_number:
            return None

        match = (
            db.session.query(Match)
            .filter_by(
                gara_id=gara_id,
                round_number=round_number,
                player1_id=user_id,
                is_bye=True,
            )
            .first()
        )
        return match.effective_distance if match else None

    @staticmethod
    def _ponte(
        gara_id: int, round_number: int, user_id: int
    ) -> Optional[GaraByeChallenge]:
        """Il ponte gara↔esercizio di quel giocatore in quel turno, se c'e'."""
        return GaraByeChallenge.query.filter_by(
            gara_id=gara_id, round_number=round_number, user_id=user_id
        ).first()

    @staticmethod
    @transactional(domain="competition")
    def convalida(
        gara_id: int,
        round_number: int,
        user_id: int,
        actor_id: int,
        score: Optional[int] = None,
    ) -> ChallengeAttempt:
        """Il direttore registra e valida la prova giocata al posto della X.

        Una sola operazione per due gesti che sono lo stesso: **confermare** il
        punteggio che il giocatore ha dichiarato, e **registrarlo** al posto suo
        quando non l'ha fatto — che nella pratica e' il caso frequente, perche'
        molti giocatori non usano l'applicazione ed e' il direttore a inserire
        per loro. Con `score` assente vale quello gia' dichiarato; con `score`
        presente lo corregge.

        Da qui, e solo da qui, il punteggio arriva sul match e quindi in
        classifica. E' il controllo che una partita ha nell'avversario e che una
        prova giocata da soli non puo' avere.
        """
        ponte = ProvaDellaXService._ponte(gara_id, round_number, user_id)
        attempt = (
            db.session.get(ChallengeAttempt, ponte.challenge_attempt_id)
            if ponte is not None and ponte.challenge_attempt_id
            else None
        )

        # Il direttore puo' arrivare qui prima del giocatore: se non c'e' nessun
        # tentativo lo apre lui. `inizia` verifica anche
        # che quel giocatore abbia davvero la X in quel turno, quindi la
        # protezione contro un id sbagliato vale anche per questa strada.
        if attempt is None:
            attempt = ProvaDellaXService.inizia(
                user_id=user_id, gara_id=gara_id, round_number=round_number
            )
            ponte = ProvaDellaXService._ponte(gara_id, round_number, user_id)

        punteggio = score if score is not None else attempt.score
        if punteggio is None:
            raise ValidationError(
                _("Serve un punteggio: la prova non ne ha ancora uno registrato.")
            )

        limite = ProvaDellaXService._limite_del_punteggio(
            gara_id=gara_id, round_number=round_number, user_id=user_id
        )
        if limite is not None and not 0 <= punteggio <= limite:
            raise ValidationError(
                _(
                    "Il punteggio della prova deve essere compreso fra 0 e "
                    "%(massimo)s, la differenza più ampia ottenibile in questo "
                    "turno.",
                    massimo=limite,
                )
            )

        if attempt.score != punteggio or not attempt.completed:
            attempt.complete_attempt(score=punteggio, passed=None)

        if ponte is None:
            ponte = GaraByeChallenge.create_for_bye(
                gara_id=gara_id, user_id=user_id, round_number=round_number
            )
            db.session.add(ponte)
        ponte.complete_with_attempt(attempt.id)
        ponte.validate(actor_id)

        ProvaDellaXService._scrivi_sul_match(attempt)
        return attempt

    @staticmethod
    @transactional(domain="competition")
    def azzera(gara_id: int, round_number: int, user_id: int) -> None:
        """Azzera la prova: il match torna a zero e l'esercizio torna da giocare.

        Il gemello di «annulla il risultato» sui match. Non cancella il
        tentativo — resta nello storico personale del giocatore, che quella
        prova l'ha giocata davvero — ma toglie la validazione e riporta il match
        al valore con cui era nato: zero, che e' quanto vale una X non
        sostituita (SPECIFICHE.md riga 64).
        """
        ponte = ProvaDellaXService._ponte(gara_id, round_number, user_id)
        if ponte is not None:
            ponte.clear_validation()

        match = (
            db.session.query(Match)
            .filter_by(
                gara_id=gara_id,
                round_number=round_number,
                player1_id=user_id,
                is_bye=True,
            )
            .first()
        )
        if match is not None:
            match.player1_score = 0
            match.player2_score = 0
            aggiorna_classifiche(gara_id, round_number)

    @staticmethod
    @transactional(domain="competition")
    def _scrivi_sul_match(attempt: ChallengeAttempt) -> None:
        """Porta il punteggio della prova sulla partita con la X di quel turno.

        La gara la dice il ponte; le prove nate prima del ponte la portano
        ancora addosso.
        """
        bye_challenge = GaraByeChallenge.query.filter_by(
            challenge_attempt_id=attempt.id
        ).first()

        if bye_challenge:
            gara_id = bye_challenge.gara_id
            round_number = bye_challenge.round_number
        else:
            gara_id = attempt.gara_id
            round_number = attempt.round_number

        if not gara_id or not round_number:
            return

        match = (
            db.session.query(Match)
            .filter_by(
                gara_id=gara_id,
                round_number=round_number,
                player1_id=attempt.user_id,
                is_bye=True,
            )
            .first()
        )

        if not match:
            match = Match(
                gara_id=gara_id,
                round_number=round_number,
                player1_id=attempt.user_id,
                player2_id=None,
                is_bye=True,
                status="completed",
                winner_id=attempt.user_id,
            )
            db.session.add(match)
            db.session.flush()  # rende match.gara accessibile (effective_distance)

        # `SPECIFICHE.md` riga 65: chi gioca la prova al posto della X ottiene
        # «il match vinto e una differenza rack **pari al punteggio nella
        # challenge**». Il punteggio ci arriva già dentro la scala del turno —
        # `dichiara` rifiuta tutto ciò che esce da
        # [0, effective_distance] — quindi qui si usa così com'è.
        #
        # Fino al 2026-08-23 questa riga assegnava `effective_distance`,
        # scartando il punteggio: una difesa contro la scala arbitraria della
        # prova (es. 0-15 su una gara «al 5»), messa però nel posto sbagliato.
        # Difendersi qui significava appiattire ogni prova sullo stesso valore,
        # e quindi rendere la variante con challenge indistinguibile dalla X
        # secca — che è esattamente ciò che la riga 65 vuole evitare. Il
        # controllo sta ora dove il dato entra.
        match.player1_score = attempt.score or 0
        match.player2_score = 0  # X gets 0
        # La prova può arrivare a turno già chiuso, e il suo punteggio è la
        # differenza di quel turno.
        aggiorna_classifiche(gara_id, round_number)
