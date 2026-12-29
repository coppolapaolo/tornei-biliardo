"""I CSS e i JavaScript del sito, serviti a un indirizzo che cambia col contenuto.

In produzione `/static/` lo serve PythonAnywhere, senza passare dall'app e
senza `Cache-Control`, e non c'è modo di aggiungerlo: dopo qualche ora il
browser torna a chiedere se il foglio di stile è cambiato, e finché non arriva
il «no» — circa 150 ms, misurati il 2026-12-29 — la pagina non si disegna.

Qui l'indirizzo porta l'impronta del contenuto (`/asset/3f9c…/css/x.css`):
quello che c'è a un indirizzo non cambia mai, quindi il browser lo tiene un
anno senza chiedere, e un file modificato ha un indirizzo nuovo.

Li serve un middleware WSGI, davanti a Flask: un foglio di stile non ha bisogno
di sessione, permessi o database. Vedi ADR-124.
"""

from __future__ import annotations

import gzip
import hashlib
import mimetypes
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Iterable

from flask import Flask
from rcssmin import cssmin

PREFISSO = "/asset/"
CARTELLE = ("css", "js")
PER_UN_ANNO = "public, max-age=31536000, immutable"


@dataclass(frozen=True)
class Asset:
    """Un file pronto da spedire."""

    impronta: str
    tipo: str
    contenuto: bytes
    compresso: bytes

    @classmethod
    def da_file(cls, file: Path) -> "Asset":
        contenuto = file.read_bytes()
        if file.suffix == ".css":
            # I commenti sono metà del foglio di stile, e il browser lo aspetta
            # tutto prima di disegnare.
            contenuto = str(cssmin(contenuto.decode("utf-8"))).encode("utf-8")
        return cls(
            impronta=hashlib.sha256(contenuto).hexdigest()[:12],
            tipo=f"{mimetypes.guess_type(file.name)[0]}; charset=utf-8",
            contenuto=contenuto,
            compresso=gzip.compress(contenuto),
        )


@lru_cache(maxsize=256)
def _preparato(file: Path, _modificato: int) -> Asset:
    return Asset.da_file(file)


class Assets:
    """I file di `static/css` e `static/js`, chiamati per nome (`css/x.css`)."""

    def __init__(self, static: Path):
        self._file = {
            file.relative_to(static).as_posix(): file
            for cartella in CARTELLE
            for file in (static / cartella).rglob("*")
            if file.is_file()
        }

    def __getitem__(self, nome: str) -> Asset:
        """`KeyError` se il file non c'era all'avvio: non si esce da `static/`."""
        file = self._file[nome]
        return _preparato(file, file.stat().st_mtime_ns)

    def indirizzo(self, nome: str) -> str:
        return f"{PREFISSO}{self[nome].impronta}/{nome}"


class ServeGliAsset:
    """Risponde a `/asset/…`, e lascia tutto il resto all'app."""

    def __init__(self, app: Callable[..., Iterable[bytes]], assets: Assets):
        self._app = app
        self._assets = assets

    def __call__(
        self, environ: dict[str, Any], start_response: Callable[..., Any]
    ) -> Iterable[bytes]:
        percorso = environ.get("PATH_INFO", "")
        if not percorso.startswith(PREFISSO):
            return self._app(environ, start_response)

        impronta, _, nome = percorso.removeprefix(PREFISSO).partition("/")
        try:
            asset = self._assets[nome]
        except (KeyError, OSError):
            start_response("404 Not Found", [("Content-Length", "0")])
            return []

        intestazioni = [
            ("Content-Type", asset.tipo),
            ("Vary", "Accept-Encoding"),
            ("X-Content-Type-Options", "nosniff"),
            # Una pagina aperta prima di un aggiornamento chiede l'impronta
            # vecchia: riceve il file di adesso, ma non lo tiene sotto quel nome.
            (
                "Cache-Control",
                PER_UN_ANNO if impronta == asset.impronta else "no-store",
            ),
        ]
        corpo = asset.contenuto
        if "gzip" in environ.get("HTTP_ACCEPT_ENCODING", ""):
            corpo = asset.compresso
            intestazioni.append(("Content-Encoding", "gzip"))
        intestazioni.append(("Content-Length", str(len(corpo))))
        start_response("200 OK", intestazioni)
        return [] if environ.get("REQUEST_METHOD") == "HEAD" else [corpo]


def servi_gli_asset(app: Flask) -> None:
    """Dà ai template `asset('css/x.css')` e serve gli indirizzi che produce."""
    assets = Assets(Path(app.static_folder or ""))
    app.jinja_env.globals["asset"] = assets.indirizzo
    app.wsgi_app = ServeGliAsset(app.wsgi_app, assets)  # type: ignore[method-assign]
