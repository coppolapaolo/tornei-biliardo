"""Che pagina dell'app è un indirizzo del registro.

Si tiene il nome dell'endpoint, non l'indirizzo: dentro un indirizzo possono
esserci codici segreti, come quello per cambiare la password.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from typing import Any, Dict, Optional, Protocol
from urllib.parse import urlsplit

from flask import Flask, current_app
from flask_babel import lazy_gettext as _l
from werkzeug.exceptions import HTTPException
from werkzeug.routing import RequestRedirect

from models.competition.showcase_service import (
    resolve_public_identifier,
    resolve_public_identifier_campionato,
)
from utils.feature_flags import ENDPOINT_ROLES, INFRASTRUCTURE_ALLOWLIST


class Gruppo(Enum):
    HOME = "home"
    GARE = "gare"
    ALTRO = "altro"

    @property
    def nome(self) -> str:
        return str(_GRUPPI[self])


_GRUPPI: Dict[Gruppo, Any] = {
    Gruppo.HOME: _l("Home della zona"),
    Gruppo.GARE: _l("Gare e campionati"),
    Gruppo.ALTRO: _l("Altre pagine"),
}

#: Le pagine da cui si può entrare senza un account, col nome mostrato.
_PAGINE: Dict[str, Any] = {
    "main.index": _l("Home della zona"),
    "main.gara_invite": _l("Pagina di una gara"),
    "main.gara_detail_public": _l("Pagina di una gara"),
    "admin.competition.gara_detail": _l("Pagina di una gara"),
    "admin.competition.gara_bracket": _l("Tabellone di una gara"),
    "main.regolamento_gara": _l("Regolamento di una gara"),
    "main.registro_gara": _l("Registro di una gara"),
    "main.schermo_sala": _l("Schermo in sala"),
    "main.campionato_invite": _l("Pagina di un campionato"),
    "main.campionato_detail_public": _l("Pagina di un campionato"),
    "main.regolamento_campionato": _l("Regolamento di un campionato"),
    "main.public_garas_list": _l("Elenco delle gare"),
    "main.public_campionatos_list": _l("Elenco dei campionati"),
    "main.storico_gare": _l("Gare concluse"),
    "player.view_profile": _l("Profilo di un giocatore"),
    "main.riscatta_giocatore": _l("Riscatto di un giocatore"),
    "main.privacy_policy": _l("Privacy"),
    "auth.login": _l("Accesso"),
    "auth.register": _l("Registrazione"),
    "auth.forgot_password": _l("Password dimenticata"),
    "auth.reset_password": _l("Password dimenticata"),
    "auth.verify_email": _l("Conferma dell'email"),
    "auth.activate_account": _l("Attivazione dell'account"),
    "help.index": _l("Guida"),
    "help.section": _l("Guida"),
    "help.page": _l("Guida"),
    "help.search": _l("Guida"),
}

_DELLE_GARE = {
    "main.gara_invite",
    "main.gara_detail_public",
    "admin.competition.gara_detail",
    "admin.competition.gara_bracket",
    "main.regolamento_gara",
    "main.registro_gara",
    "main.schermo_sala",
    "main.campionato_invite",
    "main.campionato_detail_public",
    "main.regolamento_campionato",
    "main.public_garas_list",
    "main.public_campionatos_list",
    "main.storico_gare",
}


@dataclass(frozen=True)
class Pagina:
    endpoint: str
    #: La gara o il campionato di cui parla; 0 se di nessuno.
    oggetto_id: int = 0

    @property
    def e_d_ingresso(self) -> bool:
        return self.endpoint in _PAGINE

    @property
    def solo_per_chi_e_entrato(self) -> bool:
        # Le notifiche le chiede ogni pagina di chi è entrato, anche quelle
        # pubbliche: è il segno più sicuro.
        return self.endpoint == "sse.poll_user" or (
            "anonimo" not in ENDPOINT_ROLES.get(self.endpoint, ())
            and self.endpoint not in INFRASTRUCTURE_ALLOWLIST
        )

    @property
    def gruppo(self) -> Gruppo:
        if self.endpoint == "main.index":
            return Gruppo.HOME
        return Gruppo.GARE if self.endpoint in _DELLE_GARE else Gruppo.ALTRO

    @property
    def nome(self) -> str:
        return str(_PAGINE.get(self.endpoint, self.endpoint))


class LettoreDiPagine(Protocol):
    def __call__(self, percorso: str, metodo: str = "GET") -> Optional[Pagina]: ...


def app_vera() -> Flask:
    return current_app._get_current_object()  # type: ignore[attr-defined]


def nostro_host() -> str:
    """Il nome del sito, per riconoscere chi arriva da una nostra pagina."""
    return urlsplit(current_app.config.get("PUBLIC_BASE_URL") or "").hostname or ""


def lettore_di_pagine(app: Flask) -> LettoreDiPagine:
    """La funzione che da un percorso dà la pagina, o ``None`` se non esiste."""
    mappa = app.url_map.bind("")

    @lru_cache(maxsize=4096)
    def pagina(percorso: str, metodo: str = "GET") -> Optional[Pagina]:
        try:
            endpoint, argomenti = mappa.match(percorso, method=metodo)
        except (HTTPException, RequestRedirect):
            return None
        return Pagina(endpoint, _oggetto(endpoint, argomenti))

    return pagina


def _oggetto(endpoint: str, argomenti: Any) -> int:
    trovato = None
    if endpoint in ("main.gara_invite", "main.schermo_sala"):
        trovato = resolve_public_identifier(argomenti["token"])
    elif endpoint == "main.campionato_invite":
        trovato = resolve_public_identifier_campionato(argomenti["identificatore"])
    if trovato is not None:
        return trovato.id
    return argomenti.get("gara_id") or argomenti.get("campionato_id") or 0
