"""Il registro della gara: ogni risultato cambiato, in un posto solo (ADR-103).

Due fonti, lette insieme e mai copiate:

* `MatchCorrection`, i risultati corretti e le partite azzerate;
* `SettingsChange`, gli atti sulla gara intera: l'avvio di un turno o lo
  spareggio annullati, lo spareggio registrato a gara conclusa (ADR-104).

Qui si legge soltanto. Chi scrive è chi fa l'azione, nella sua transazione.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, List, Optional

from ..match.models import MatchCorrection
from .models import SettingsChange, SettingsChangeAction

#: Gli atti sulla gara che il registro racconta accanto alle partite.
AZIONI_DEL_REGISTRO = (
    SettingsChangeAction.ANNULLA_AVVIO,
    SettingsChangeAction.ANNULLA_SPAREGGIO,
    SettingsChangeAction.SPAREGGIO_DOPO,
)


@dataclass(frozen=True)
class VoceDelRegistro:
    """Una riga: o una partita cambiata, o un atto sulla gara intera."""

    quando: datetime
    autore: Optional[Any]
    partita: Optional[MatchCorrection] = None
    atto: Optional[SettingsChange] = None


def registro_della_gara(gara_id: int) -> List[VoceDelRegistro]:
    """Le voci della gara, dalla più recente."""
    partite = MatchCorrection.query.filter_by(gara_id=gara_id).all()
    atti = SettingsChange.query.filter(
        SettingsChange.gara_id == gara_id,
        SettingsChange.action.in_(AZIONI_DEL_REGISTRO),
    ).all()
    voci = [VoceDelRegistro(p.created_at, p.corrected_by, partita=p) for p in partite]
    voci += [VoceDelRegistro(a.created_at, a.author, atto=a) for a in atti]
    return sorted(voci, key=lambda voce: voce.quando, reverse=True)


__all__ = ["VoceDelRegistro", "registro_della_gara"]
