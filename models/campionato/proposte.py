"""Il campionato propone, la gara decide (ADR-075).

I valori del campionato sono i **valori di partenza** delle sue gare: si
copiano sulla gara quando nasce, e da lì la gara ha i suoi. Quando il
direttore cambia un valore del campionato, l'app non lo spinge sulle gare da
sola: propone di applicarlo a quelle già create e **non ancora avviate**, gara
per gara e campo per campo. Sono già spuntate le gare che avevano il valore
vecchio del campionato; quelle con un valore proprio no, perché lì il direttore
aveva già fatto una scelta sua.

Due eccezioni non passano di qui: il sistema di classifica, che vale per tutto
il campionato (`TournamentService._propaga_sistema`), e locandina e link, che
sono presentazione e seguono il campionato in diretta.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional

from models.base import db
from models.competition.impostazioni import (
    PROPOSTE_DAL_CAMPIONATO,
    PROPOSTE_PER_CAMPO,
    PROPOSTE_PER_COLONNA,
    ImpostazioneProposta,
    e_a_girone,
    ha_piu_gironi,
)
from models.storia.service import serializza

#: Il valore del campionato → il campo della gara che lo riceve.
CAMPI_PROPOSTI: Dict[str, str] = {
    i.dal_campionato: i.campo for i in PROPOSTE_DAL_CAMPIONATO
}


@dataclass
class CampoProposto:
    """Un cambio da mostrare, coi valori come li scrive la storia (`serializza`)."""

    campo_gara: str
    attuale: str
    nuovo: str
    spuntato: bool


@dataclass
class GaraProposta:
    gara: Any
    campi: List[CampoProposto] = field(default_factory=list)


def gare_proponibili(campionato: Any) -> List[Any]:
    """Le gare a cui un valore nuovo del campionato si può ancora proporre."""
    from models.competition.campi_modificabili import e_avviata, e_chiusa

    return [
        gara
        for gara in sorted(campionato.gare, key=lambda g: g.number or 0)
        if not gara.is_deleted and not e_avviata(gara) and not e_chiusa(gara)
        # La finale ha i suoi valori, proposti dalla configurazione dei playoff.
        and not gara.is_playoff
    ]


def _si_propone(
    impostazione: ImpostazioneProposta, gara: Any, cambiano_i_gironi: bool
) -> bool:
    """Se il valore del campionato ha senso per questa gara, com'è o come sarebbe.

    A una gara a girone unico la fase finale si propone solo insieme ai
    gironi: accettati quelli, avrebbe più gironi.
    """
    if cambiano_i_gironi and impostazione.vale_se is ha_piu_gironi:
        return e_a_girone(gara)
    return impostazione.vale_se(gara)


def proposta(campionato: Any, cambi: Mapping[str, Iterable[Any]]) -> List[GaraProposta]:
    """Per ogni gara proponibile, i campi cambiati nel campionato.

    `cambi` è `{campo del campionato: (vecchio, nuovo)}`: di solito le righe
    della voce della storia del campionato appena scritta.
    """
    cambiano_i_gironi = "default_max_groups" in cambi
    righe: List[GaraProposta] = []
    for gara in gare_proponibili(campionato):
        voce = GaraProposta(gara=gara)
        for campo_camp, (vecchio, nuovo) in cambi.items():
            impostazione = PROPOSTE_PER_COLONNA.get(campo_camp)
            if impostazione is None or not _si_propone(
                impostazione, gara, cambiano_i_gironi
            ):
                continue
            attuale = serializza(getattr(gara, impostazione.campo))
            nuovo = serializza(impostazione.per_la_gara(gara, nuovo))
            if attuale == nuovo:
                continue  # la gara ha già il valore nuovo
            voce.campi.append(
                CampoProposto(
                    campo_gara=impostazione.campo,
                    attuale=attuale,
                    nuovo=nuovo,
                    spuntato=attuale == serializza(vecchio),
                )
            )
        if voce.campi:
            righe.append(voce)
    return righe


def _valore_da_scrivere(campo_gara: str, grezzo: Any) -> Dict[str, Any]:
    """Il valore salvato nella storia (testo) → i campi della gara da scrivere."""
    valore = PROPOSTE_PER_CAMPO[campo_gara].dal_testo(grezzo)
    if campo_gara != "billiard_hall_id":
        return {campo_gara: valore}

    # La gara tiene anche il nome della sala, che le pagine mostrano da solo.
    from models.location.models import BilliardHall

    sala = db.session.get(BilliardHall, valore) if valore else None
    return {
        "billiard_hall_id": sala.id if sala else None,
        "location": sala.name if sala else None,
    }


def applica(
    campionato: Any,
    scelte: Mapping[int, Iterable[str]],
    nuovi: Mapping[str, Any],
    autore: Any = None,
    motivo: Optional[str] = None,
) -> int:
    """Applica i valori nuovi alle gare scelte. Ogni gara ha la sua voce.

    `scelte` è `{gara_id: [campo della gara, ...]}`, `nuovi` `{campo della
    gara: valore come nella storia}`. Restituisce quante gare ha toccato.
    """
    from models.competition.services import GaraService
    from models.storia.models import SettingsChangeSource

    ammesse = {gara.id: gara for gara in gare_proponibili(campionato)}
    toccate = 0
    for gara_id, campi in scelte.items():
        if gara_id not in ammesse:
            continue
        valori: Dict[str, Any] = {}
        for campo_gara in campi:
            if campo_gara in nuovi:
                nuovo = PROPOSTE_PER_CAMPO[campo_gara].per_la_gara(
                    ammesse[gara_id], nuovi[campo_gara]
                )
                valori.update(_valore_da_scrivere(campo_gara, nuovo))
        if not valori:
            continue
        GaraService.update_gara(
            gara_id,
            autore=autore,
            motivo=motivo,
            provenienza=SettingsChangeSource.CAMPIONATO,
            **valori,
        )
        toccate += 1
    return toccate
