"""Una sezione della pagina: i suoi campi sono i nomi che i template leggono."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict


@dataclass(frozen=True)
class Sezione:
    """Un pezzo di pagina, che può contenere altre sezioni.

    Una pagina è a sua volta una sezione: `contesto` apre quelle che contiene
    e ne mette i campi sullo stesso piano, perché i template non sanno come la
    pagina è composta.
    """

    def contesto(self) -> Dict[str, Any]:
        """I campi per nome. Lo stesso nome in due sezioni è un errore."""
        nomi: Dict[str, Any] = {}
        for campo in fields(self):
            valore = getattr(self, campo.name)
            nuovi = (
                valore.contesto()
                if isinstance(valore, Sezione)
                else {campo.name: valore}
            )
            doppi = nomi.keys() & nuovi.keys()
            if doppi:
                raise ValueError(
                    f"{type(self).__name__}: nomi in due sezioni: {sorted(doppi)}"
                )
            nomi.update(nuovi)
        return nomi
