"""I cataloghi delle traduzioni, compilati dall'app quando parte.

Nel repository ci sono solo i `.po`, che si leggono e si correggono. Il `.mo`,
che è quello che `gettext` apre, si ricava da lì: versionarlo voleva dire un
file binario in conflitto a ogni coppia di PR aperte insieme, da rifare a mano.
Compilarlo all'avvio (due decimi di secondo, e solo se il `.po` è cambiato) fa
sì che nessuno debba ricordarsene: né chi sviluppa, né la CI, né il deploy.
"""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po

logger = logging.getLogger(__name__)


def compila_cataloghi(cartella: Path) -> None:
    """Porta in pari con il suo `.po` ogni `.mo` che manca o è più vecchio.

    Se il disco non si lascia scrivere l'app parte lo stesso: chi legge in
    inglese vede qualche frase in italiano, che è meglio di un sito fermo.
    """
    for po in sorted(cartella.glob("*/LC_MESSAGES/*.po")):
        mo = po.with_suffix(".mo")
        if _in_pari(po, mo):
            continue
        try:
            _compila(po, mo)
        except OSError:
            logger.exception("Catalogo non compilato: %s", po)


def _in_pari(po: Path, mo: Path) -> bool:
    return mo.exists() and mo.stat().st_mtime_ns >= po.stat().st_mtime_ns


def _compila(po: Path, mo: Path) -> None:
    """Scrive accanto e poi scambia: i processi dell'app partono insieme, e
    nessuno deve aprire un file che un altro sta ancora scrivendo."""
    with po.open("rb") as sorgente:
        catalogo = read_po(sorgente, locale=po.parent.parent.name)

    descrittore, provvisorio = tempfile.mkstemp(dir=mo.parent, suffix=".tmp")
    try:
        with os.fdopen(descrittore, "wb") as destinazione:
            write_mo(destinazione, catalogo)
        os.chmod(provvisorio, 0o644)
        os.replace(provvisorio, mo)
    except BaseException:
        os.unlink(provvisorio)
        raise
