"""Le regole di «Segnala» (ADR-109; SPECIFICHE.md, «Segnalare un contenuto»)."""

from __future__ import annotations

from typing import Dict, Tuple

from models.segnalazione.models import Motivo, TipoContenuto

#: Quante persone diverse nascondono un contenuto.
PERSONE_PER_NASCONDERE = 3

#: Un dato sbagliato si corregge, non si nasconde: avvisa soltanto.
MOTIVI_CHE_NASCONDONO: Tuple[Motivo, ...] = tuple(
    m for m in Motivo if m is not Motivo.DATI_SBAGLIATI
)

MOTIVI: Dict[TipoContenuto, Tuple[Motivo, ...]] = {
    TipoContenuto.SALA: (
        Motivo.DATI_SBAGLIATI,
        Motivo.NON_ESISTE,
        Motivo.OFFENSIVO,
        Motivo.ILLEGALE,
    ),
    TipoContenuto.GARA: (Motivo.NON_ESISTE, Motivo.OFFENSIVO, Motivo.ILLEGALE),
    TipoContenuto.ESERCIZIO: (
        Motivo.NON_BILIARDO,
        Motivo.OFFENSIVO,
        Motivo.ILLEGALE,
    ),
    TipoContenuto.NOME: (Motivo.OFFENSIVO, Motivo.ALTRA_PERSONA, Motivo.ILLEGALE),
}
