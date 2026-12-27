"""Il nome nascosto si riscrive nell'account (ADR-109).

Così ogni pagina è corretta senza toccarle una per una. Quello vero resta in
``User.nome_nascosto``: serve a rimetterlo, se era un dispetto, e a far entrare
la persona, che lo scrive ancora al login.
"""

from __future__ import annotations

from models.user.models import User
from models.user.username_libero import username_libero


def nascondi_nome(persona: User) -> None:
    if persona.nome_nascosto is None:
        persona.nome_nascosto = persona.username
        persona.username = username_libero(f"Giocatore {persona.id}")


def rimetti_nome(persona: User) -> None:
    if persona.nome_nascosto is not None:
        nome, persona.nome_nascosto = persona.nome_nascosto, None
        persona.username = username_libero(nome)
