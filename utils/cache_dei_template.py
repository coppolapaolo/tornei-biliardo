"""I template compilati, tenuti su disco fra un riavvio e l'altro.

Jinja traduce ogni template in Python la prima volta che serve. In memoria
restano finché vive il processo, quindi dopo ogni riavvio i primi a entrare
aspettavano la traduzione: mezzo secondo sulla dashboard, in ognuno dei tre
processi. Così la fa uno solo, una volta sola.
"""

from __future__ import annotations

import hashlib
import logging
import subprocess
from pathlib import Path

from flask import Flask
from jinja2.bccache import Bucket, FileSystemBytecodeCache

logger = logging.getLogger(__name__)


class CacheDeiTemplate(FileSystemBytecodeCache):
    """La cache su disco di Jinja, che riparte da capo a ogni versione del codice.

    Jinja guarda solo il testo del template. Ma i filtri applicati a una
    costante li calcola traducendo, e il risultato finisce nel codice: se cambia
    il filtro e non il template, senza la versione resterebbe quello vecchio.
    """

    def __init__(self, cartella: Path, versione: str) -> None:
        super().__init__(str(cartella))
        self._versione = versione

    def get_source_checksum(self, source: str) -> str:
        return hashlib.sha256(f"{self._versione}\n{source}".encode()).hexdigest()

    def dump_bytecode(self, bucket: Bucket) -> None:
        """Se il disco non si scrive la pagina esce lo stesso: è solo una cache."""
        try:
            super().dump_bytecode(bucket)
        except OSError:
            logger.warning("Template non messo in cache", exc_info=True)


def tieni_i_template_compilati(app: Flask) -> None:
    """Solo in produzione, dove il codice cambia con un commit: in sviluppo un
    filtro si corregge senza farne uno, e la pagina mostrerebbe quello di prima.
    """
    versione = _commit(Path(app.root_path))
    if versione is None:
        logger.warning("Cache dei template spenta: commit del codice ignoto")
        return
    cartella = Path(app.instance_path) / "template_compilati"
    try:
        cartella.mkdir(parents=True, exist_ok=True)
    except OSError:
        logger.warning("Cache dei template spenta", exc_info=True)
        return
    app.jinja_env.bytecode_cache = CacheDeiTemplate(cartella, versione)


def _commit(radice: Path) -> str | None:
    try:
        esito = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=radice,
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return esito.stdout.strip()
