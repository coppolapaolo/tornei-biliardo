"""Eliminare l'account di una persona: l'anonimizzazione GDPR.

Sta qui e non in `models/user` perché con l'account se ne vanno anche le gare
di prova del direttore: un solo gesto, una sola transazione, su più domini
(ADR-098).
"""

from __future__ import annotations

from typing import Optional

from models.base import db
from models.location.gestione import libera_le_sale_di
from models.prova.service import ProvaService
from models.transaction.manager import transactional
from models.user.models import User


class EliminazioneService:
    """Toglie una persona dall'app lasciando in piedi i dati di gara."""

    @staticmethod
    @transactional(domain="user")
    def anonimizza(user_id: int, performed_by_id: Optional[int] = None) -> None:
        """Cancella i dati personali dell'account e lo segna eliminato.

        Args:
            user_id: l'account da anonimizzare
            performed_by_id: l'amministratore che lo chiede, che non può
                eliminare sé stesso

        Raises:
            ValueError: account inesistente, dell'amministratore, di un
                giocatore fittizio, o di chi lo chiede
        """
        user = db.session.get(User, user_id)
        if not user:
            raise ValueError("Utente non trovato")
        if user.is_admin:
            raise ValueError("Impossibile eliminare un utente amministratore")
        if performed_by_id is not None and performed_by_id == user_id:
            raise ValueError("Non puoi eliminare il tuo stesso account")
        if user.is_fittizio:
            # Non è una persona: se ne va con la sua prova, fisicamente.
            raise ValueError(
                "Un giocatore fittizio non si anonimizza: elimina la sua prova"
            )

        # Le prove di un direttore se ne vanno con lui (ADR-058), prima che
        # l'account perda il ruolo: dopo nessuno potrebbe più eliminarle.
        ProvaService.elimina_prove_del_direttore(user_id)

        libera_le_sale_di(user_id)
        user.anonymize()
