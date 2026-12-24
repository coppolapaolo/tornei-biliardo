"""Le impostazioni che la gara riceve dal campionato, descritte una volta (ADR-094).

Il campionato propone, la gara decide (ADR-075): di ogni impostazione proposta
questo registro dice in quale campo della gara va, da quale colonna del
campionato viene, come si rilegge dalla storia, che cosa vuol dire lasciarla
vuota e a quali gare ha senso proporla. Chi ne ha bisogno la ricava da qui
invece di tenerne un elenco suo.

Dentro la descrizione sta ciò che riguarda **una** impostazione. I controlli
che ne legano più d'una (la finale che pretende i gironi, i punti in ordine) e
le frasi che le combinano restano nei servizi: qui il registro si limita a
descrivere, non decide.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional, Tuple

from models.matchmaking.configuration import (
    BRACKET_STRATEGIES,
    MatchmakingStrategy,
    anti_rematch_for_strategy,
    first_round_policy_for_strategy,
    odd_policy_for_strategy,
)


class Vuoto(Enum):
    """Che cosa vuol dire NULL sul campo della gara."""

    #: Non è una scelta: la gara nasce col valore scritto, e un NULL rimasto
    #: su una gara vecchia lo risolve chi legge il campo.
    NON_PREVISTO = "non_previsto"
    #: Il dato non c'è: nessuna sala, nessuna quota dichiarata.
    ASSENTE = "assente"
    COME_IL_CAMPIONATO = "come_il_campionato"
    COME_I_GIRONI = "come_i_gironi"
    COME_LA_FASE_FINALE = "come_la_fase_finale"


# ── Dal testo della storia al valore ────────────────────────────────────────
# La storia delle modifiche salva ogni valore come testo (`serializza`).


def si_o_no(testo: Any) -> bool:
    return str(testo).lower() in ("true", "1")


def intero(testo: Any) -> int:
    return int(testo)


def intero_facoltativo(testo: Any) -> Optional[int]:
    return None if testo in (None, "") else int(testo)


def minuti(testo: Any) -> int:
    """I minuti di un limite di tempo: vuoto è zero, «senza limite»."""
    return intero_facoltativo(testo) or 0


def importo_facoltativo(testo: Any) -> Optional[float]:
    return None if testo in (None, "") else float(testo)


def testo_facoltativo(testo: Any) -> Any:
    """Il testo com'è. La catena vuota `[]` è un valore, non un «niente»."""
    return None if testo == "" else testo


# ── A quali gare si propone ─────────────────────────────────────────────────


def ogni_gara(gara: Any) -> bool:
    return True


def e_a_girone(gara: Any) -> bool:
    return gara.matchmaking_strategy == MatchmakingStrategy.ROUND_ROBIN.value


def ha_piu_gironi(gara: Any) -> bool:
    """La fase finale è fra i primi di ogni girone: a girone unico non c'è."""
    return e_a_girone(gara) and (gara.max_groups or 1) > 1


def non_e_a_tabellone(gara: Any) -> bool:
    """Sul tabellone turni, dispari e anti-reincontro discendono dal formato
    (`bracket_derived_fields`), e la classifica è il piazzamento (ADR-080)."""
    return gara.matchmaking_strategy not in BRACKET_STRATEGIES


@dataclass(frozen=True)
class Impostazione:
    """Un'impostazione della gara che il campionato propone."""

    campo: str
    dal_campionato: str
    dal_testo: Callable[[Any], Any]
    vuoto: Vuoto = Vuoto.NON_PREVISTO
    #: A quali gare ha senso proporre il valore del campionato.
    vale_se: Callable[[Any], bool] = ogni_gara
    #: `(strategia, valore)` → la forma del valore che la strategia ammette.
    #: None se ogni strategia lo tiene com'è.
    per_strategia: Optional[Callable[[Any, Any], Any]] = None

    def per_la_gara(self, gara: Any, valore: Any) -> Any:
        """Il valore proposto, nella forma che questa gara terrebbe.

        `valore` è come lo dà la storia, cioè testo: una regola che ragiona su
        un sì o no leggerebbe «false» come vero.
        """
        if self.per_strategia is None:
            return valore
        return self.per_strategia(gara.matchmaking_strategy, self.dal_testo(valore))


IMPOSTAZIONI: Tuple[Impostazione, ...] = (
    Impostazione(
        campo="billiard_hall_id",
        dal_campionato="default_venue_id",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.ASSENTE,
    ),
    Impostazione(
        campo="entry_fee",
        dal_campionato="default_entry_fee",
        dal_testo=importo_facoltativo,
        vuoto=Vuoto.ASSENTE,
    ),
    Impostazione(
        campo="rounds_count",
        dal_campionato="default_rounds_count",
        dal_testo=intero,
        vale_se=non_e_a_tabellone,
    ),
    Impostazione(
        campo="odd_number_policy",
        dal_campionato="default_odd_policy",
        dal_testo=testo_facoltativo,
        vale_se=non_e_a_tabellone,
        per_strategia=odd_policy_for_strategy,
    ),
    Impostazione(
        campo="first_round_policy",
        dal_campionato="default_first_round_policy",
        dal_testo=testo_facoltativo,
        per_strategia=first_round_policy_for_strategy,
    ),
    Impostazione(
        campo="anti_rematch_enabled",
        dal_campionato="default_anti_rematch",
        dal_testo=si_o_no,
        vale_se=non_e_a_tabellone,
        per_strategia=anti_rematch_for_strategy,
    ),
    Impostazione(
        campo="start_rule",
        dal_campionato="default_start_rule",
        dal_testo=testo_facoltativo,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    Impostazione(
        campo="break_rule",
        dal_campionato="default_break_rule",
        dal_testo=testo_facoltativo,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    Impostazione(
        campo="has_handicap",
        dal_campionato="has_handicap",
        dal_testo=si_o_no,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    Impostazione(
        campo="time_limit_minutes",
        dal_campionato="default_time_limit_minutes",
        dal_testo=minuti,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    Impostazione(
        campo="catena_turno",
        dal_campionato="default_catena_turno",
        dal_testo=testo_facoltativo,
    ),
    Impostazione(
        campo="catena_gara",
        dal_campionato="default_catena_gara",
        dal_testo=testo_facoltativo,
    ),
    Impostazione(
        campo="points_win",
        dal_campionato="default_points_win",
        dal_testo=intero,
    ),
    Impostazione(
        campo="points_draw",
        dal_campionato="default_points_draw",
        dal_testo=intero,
    ),
    Impostazione(
        campo="points_loss",
        dal_campionato="default_points_loss",
        dal_testo=intero,
    ),
    # I gironi del girone all'italiana (ADR-076).
    Impostazione(
        campo="max_groups",
        dal_campionato="default_max_groups",
        dal_testo=intero,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=e_a_girone,
    ),
    Impostazione(
        campo="group_seeding",
        dal_campionato="default_group_seeding",
        dal_testo=testo_facoltativo,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=e_a_girone,
    ),
    # La fase finale dopo i gironi (ADR-081). La finalina proposta è la sua:
    # una gara a eliminazione diretta decide la propria.
    Impostazione(
        campo="final_phase_mode",
        dal_campionato="default_final_phase_mode",
        dal_testo=testo_facoltativo,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=ha_piu_gironi,
    ),
    Impostazione(
        campo="qualifiers_per_group",
        dal_campionato="default_qualifiers_per_group",
        dal_testo=intero,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=ha_piu_gironi,
    ),
    Impostazione(
        campo="third_place_match",
        dal_campionato="default_third_place_match",
        dal_testo=si_o_no,
        vale_se=ha_piu_gironi,
    ),
    Impostazione(
        campo="final_phase_time_limit_minutes",
        dal_campionato="default_final_phase_time_limit_minutes",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_I_GIRONI,
        vale_se=ha_piu_gironi,
    ),
    Impostazione(
        campo="final_phase_distance",
        dal_campionato="default_final_phase_distance",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_I_GIRONI,
        vale_se=ha_piu_gironi,
    ),
    Impostazione(
        campo="final_time_limit_minutes",
        dal_campionato="default_final_time_limit_minutes",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_LA_FASE_FINALE,
        vale_se=ha_piu_gironi,
    ),
    Impostazione(
        campo="final_distance",
        dal_campionato="default_final_distance",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_LA_FASE_FINALE,
        vale_se=ha_piu_gironi,
    ),
    # Il sistema delle serate di un campionato a piazzamenti (ADR-080).
    Impostazione(
        campo="classification_system",
        dal_campionato="default_gara_classification_system",
        dal_testo=testo_facoltativo,
        vale_se=non_e_a_tabellone,
    ),
)

#: Le stesse, per campo della gara e per colonna del campionato.
PER_CAMPO: Dict[str, Impostazione] = {i.campo: i for i in IMPOSTAZIONI}
PER_COLONNA_DEL_CAMPIONATO: Dict[str, Impostazione] = {
    i.dal_campionato: i for i in IMPOSTAZIONI
}
