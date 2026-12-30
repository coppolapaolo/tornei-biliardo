"""La pagina «Funzioni»: che cosa si usa, e chi torna a usarlo (ADR-125)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Mapping, Optional

from models.grafici.corolla import Corolla, corolla
from models.kpi.attivita import Attivita, Funzione, leggi_fatti, persone_vere
from models.kpi.calendario import giorno_locale
from models.kpi.calendario import oggi as oggi_in_italia
from models.kpi.chi import RigaPersona, chi_c_e_dietro
from models.kpi.misure import UsoFunzione, uso_delle_funzioni
from models.kpi.periodo import Periodo


@dataclass(frozen=True)
class PaginaFunzioni:
    #: Dalla più provata.
    usi: List[UsoFunzione]
    #: Quanti l'avevano provata nel periodo precedente, se si può dire.
    prima: Optional[Mapping[Funzione, int]]
    fiore: Corolla
    scelta: UsoFunzione
    persone: List[RigaPersona]
    #: Gli account che contano, anche chi non ha usato niente.
    iscritti: int


def pagina_funzioni(
    periodo: Periodo,
    funzione: Optional[Funzione] = None,
    oggi: Optional[date] = None,
) -> PaginaFunzioni:
    """Senza ``funzione`` si apre la più usata."""
    oggi = oggi or oggi_in_italia()
    primo = periodo.primo_giorno(oggi)
    fatti = [(f, giorno_locale(f.quando)) for f in leggi_fatti(periodo.inizio(oggi))]
    adesso = [(f, giorno) for f, giorno in fatti if primo <= giorno <= oggi]
    usi = uso_delle_funzioni(Attivita(f.user_id, f.funzione, g) for f, g in adesso)
    di_prima = uso_delle_funzioni(
        Attivita(f.user_id, f.funzione, g) for f, g in fatti if g < primo
    )
    scelta = next((uso for uso in usi if uso.funzione is funzione), usi[0])
    persone = persone_vere()
    return PaginaFunzioni(
        usi=usi,
        prima=(
            {uso.funzione: uso.provata for uso in di_prima}
            if periodo.confrontabile(oggi, persone)
            else None
        ),
        fiore=corolla([(uso.provata, uso.riusata) for uso in usi]),
        scelta=scelta,
        persone=chi_c_e_dietro(
            (f.user_id, f.quando, g) for f, g in adesso if f.funzione is scelta.funzione
        ),
        iscritti=len(persone),
    )
