"""Da dove arriva una visita: lo dice il link, o il sito da cui si parte."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from flask_babel import lazy_gettext as _l


class Provenienza(Enum):
    DIRETTA = "diretta"
    MOTORE = "motore"
    SOCIAL = "social"
    CONDIVISO = "condiviso"
    QR = "qr"
    ALTRO_SITO = "altro_sito"

    @property
    def nome(self) -> str:
        return str(_NOMI[self])


_NOMI: Dict[Provenienza, Any] = {
    # WhatsApp di solito non dice da dove si viene: sta con chi scrive l'indirizzo.
    Provenienza.DIRETTA: _l("WhatsApp e diretti"),
    Provenienza.MOTORE: _l("Google e motori"),
    Provenienza.SOCIAL: _l("Facebook e social"),
    Provenienza.CONDIVISO: _l("Condivisi dal sito"),
    Provenienza.QR: _l("QR code"),
    Provenienza.ALTRO_SITO: _l("Altri siti"),
}

#: Il valore di `?da=` sui link che si vogliono riconoscere.
_SEGNI = {p.value: p for p in (Provenienza.CONDIVISO, Provenienza.QR)}

_MOTORI = {"google", "bing", "duckduckgo", "yahoo", "ecosia", "qwant", "startpage"}
_SOCIAL = {"facebook", "instagram", "threads", "tiktok", "youtube", "twitter", "reddit"}
_SOCIAL_CORTI = {"t.co", "x.com", "t.me", "fb.me"}


def provenienza_di(da: Optional[str], referer: str, nostro: str) -> Provenienza:
    """``nostro`` è il nome del sito: chi arriva da sé stesso non viene da fuori."""
    if da in _SEGNI:
        return _SEGNI[da]
    try:
        host = (urlsplit(referer).hostname or "").removeprefix("www.")
    except ValueError:
        host = ""
    if not host or host == nostro.removeprefix("www.") or "whatsapp" in host:
        return Provenienza.DIRETTA
    parti = set(host.split("."))
    if parti & _MOTORI:
        return Provenienza.MOTORE
    if parti & _SOCIAL or host in _SOCIAL_CORTI:
        return Provenienza.SOCIAL
    return Provenienza.ALTRO_SITO
