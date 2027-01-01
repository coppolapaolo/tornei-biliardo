"""Le impostazioni di una gara, descritte una volta (ADR-094).

Di ogni impostazione il registro dice in quale campo della gara sta e in che
fascia (`Fascia`), cioè fino a quando si può cambiare. Di quelle che il
campionato propone (ADR-075) dice anche da quale colonna del campionato
vengono, se la gara le riceve quando nasce, come si rileggono dalla storia,
che cosa vuol dire lasciarle vuote e a quali gare ha senso proporle. Chi ne ha
bisogno le ricava da qui invece di tenerne un elenco suo.

Dentro la descrizione sta ciò che riguarda **una** impostazione. I controlli
che ne legano più d'una (la finale che pretende i gironi, i punti in ordine) e
le frasi che le combinano restano nei servizi: qui il registro si limita a
descrivere, non decide. Le parole con cui si mostrano stanno in
`models/storia` (etichette e Regolamento).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, FrozenSet, Mapping, Optional, Tuple

from models.match.break_rules import (
    DEFAULT_BREAK_RULE,
    LEGACY_START_RULE,
    BreakRule,
    StartRule,
)
from models.matchmaking.configuration import (
    BRACKET_STRATEGIES,
    MatchmakingStrategy,
    anti_rematch_for_strategy,
    first_round_policy_for_strategy,
    odd_policy_for_strategy,
)


class Fascia(Enum):
    """Fino a quando un'impostazione si può cambiare (`campi_modificabili`)."""

    LOGISTICA = "logistica"
    REGOLE = "regole"
    SPAREGGIO = "spareggio"
    STRUTTURA = "struttura"
    PESO = "peso"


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


#: I vuoti che la gara risolve da sé, senza il campionato: sceglierli è una
#: scelta come un'altra, e il valore del campionato non la sostituisce.
VUOTI_DELLA_GARA = frozenset({Vuoto.COME_I_GIRONI, Vuoto.COME_LA_FASE_FINALE})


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


# ── Dal campionato alla gara che nasce ──────────────────────────────────────
# Solo dove non basta copiare la colonna.


def regola_di_inizio(campionato: Any) -> str:
    regola = StartRule.normalize(campionato.default_start_rule)
    return (regola or LEGACY_START_RULE).value


def regola_di_apertura(campionato: Any) -> str:
    regola = BreakRule.normalize(campionato.default_break_rule)
    return (regola or DEFAULT_BREAK_RULE).value


def catena_di_turno(campionato: Any) -> str:
    from models.classification.ordinamento import Livello

    return _catena(campionato, Livello.TURNO)


def catena_di_gara(campionato: Any) -> str:
    from models.classification.ordinamento import Livello

    return _catena(campionato, Livello.GARA)


def _catena(campionato: Any, livello: Any) -> str:
    """La catena proposta (ADR-078), già ammessa al livello."""
    from models.classification.catene import catena_proposta
    from models.classification.ordinamento import testo_della_catena

    return testo_della_catena(catena_proposta(campionato, livello))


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
    """Un'impostazione della gara."""

    campo: str
    fascia: Fascia


@dataclass(frozen=True)
class ImpostazioneProposta(Impostazione):
    """Un'impostazione che il campionato propone alle sue gare."""

    dal_campionato: str
    dal_testo: Callable[[Any], Any]
    vuoto: Vuoto = Vuoto.NON_PREVISTO
    #: Se il servizio la scrive sulla gara che nasce. Le altre le propone il
    #: modulo di creazione, e chi crea la gara senza modulo le dice da sé.
    alla_nascita: bool = True
    #: `campionato` → valore per la gara che nasce, dove non basta copiare la
    #: colonna.
    letto_con: Optional[Callable[[Any], Any]] = None
    #: A quali gare ha senso proporre il valore del campionato.
    vale_se: Callable[[Any], bool] = ogni_gara
    #: `(strategia, valore)` → la forma del valore che la strategia ammette.
    #: None se ogni strategia lo tiene com'è.
    per_strategia: Optional[Callable[[Any, Any], Any]] = None

    def decisa_in(self, scelte: Mapping[str, Any]) -> bool:
        """Se chi crea la gara ha già scelto, e il campionato non propone."""
        if self.campo not in scelte:
            return False
        return scelte[self.campo] is not None or self.vuoto in VUOTI_DELLA_GARA

    def valore_alla_nascita(self, campionato: Any, strategia: Any) -> Any:
        """Il valore che una gara con questa strategia riceve nascendo."""
        if self.letto_con is not None:
            valore = self.letto_con(campionato)
        else:
            valore = getattr(campionato, self.dal_campionato)
        if self.per_strategia is None:
            return valore
        return self.per_strategia(strategia, valore)

    def per_la_gara(self, gara: Any, valore: Any) -> Any:
        """Il valore proposto, nella forma che questa gara terrebbe.

        `valore` è come lo dà la storia, cioè testo: una regola che ragiona su
        un sì o no leggerebbe «false» come vero.
        """
        if self.per_strategia is None:
            return valore
        return self.per_strategia(gara.matchmaking_strategy, self.dal_testo(valore))


PROPOSTE_DAL_CAMPIONATO: Tuple[ImpostazioneProposta, ...] = (
    ImpostazioneProposta(
        campo="billiard_hall_id",
        fascia=Fascia.LOGISTICA,
        dal_campionato="default_venue_id",
        dal_testo=intero_facoltativo,
        alla_nascita=False,
        vuoto=Vuoto.ASSENTE,
    ),
    ImpostazioneProposta(
        campo="entry_fee",
        fascia=Fascia.LOGISTICA,
        dal_campionato="default_entry_fee",
        dal_testo=importo_facoltativo,
        alla_nascita=False,
        vuoto=Vuoto.ASSENTE,
    ),
    ImpostazioneProposta(
        campo="rounds_count",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_rounds_count",
        dal_testo=intero,
        alla_nascita=False,
        vale_se=non_e_a_tabellone,
    ),
    ImpostazioneProposta(
        campo="odd_number_policy",
        fascia=Fascia.REGOLE,
        dal_campionato="default_odd_policy",
        dal_testo=testo_facoltativo,
        alla_nascita=False,
        vale_se=non_e_a_tabellone,
        per_strategia=odd_policy_for_strategy,
    ),
    ImpostazioneProposta(
        campo="first_round_policy",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_first_round_policy",
        dal_testo=testo_facoltativo,
        per_strategia=first_round_policy_for_strategy,
    ),
    ImpostazioneProposta(
        campo="anti_rematch_enabled",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_anti_rematch",
        dal_testo=si_o_no,
        alla_nascita=False,
        vale_se=non_e_a_tabellone,
        per_strategia=anti_rematch_for_strategy,
    ),
    ImpostazioneProposta(
        campo="start_rule",
        fascia=Fascia.REGOLE,
        dal_campionato="default_start_rule",
        dal_testo=testo_facoltativo,
        letto_con=regola_di_inizio,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    ImpostazioneProposta(
        campo="break_rule",
        fascia=Fascia.REGOLE,
        dal_campionato="default_break_rule",
        dal_testo=testo_facoltativo,
        letto_con=regola_di_apertura,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    ImpostazioneProposta(
        campo="has_handicap",
        fascia=Fascia.REGOLE,
        dal_campionato="has_handicap",
        dal_testo=si_o_no,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    ImpostazioneProposta(
        campo="time_limit_minutes",
        fascia=Fascia.REGOLE,
        dal_campionato="default_time_limit_minutes",
        dal_testo=minuti,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
    ),
    ImpostazioneProposta(
        campo="catena_turno",
        fascia=Fascia.REGOLE,
        dal_campionato="default_catena_turno",
        dal_testo=testo_facoltativo,
        letto_con=catena_di_turno,
    ),
    ImpostazioneProposta(
        campo="catena_gara",
        fascia=Fascia.SPAREGGIO,
        dal_campionato="default_catena_gara",
        dal_testo=testo_facoltativo,
        letto_con=catena_di_gara,
    ),
    ImpostazioneProposta(
        campo="points_win",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_points_win",
        dal_testo=intero,
    ),
    ImpostazioneProposta(
        campo="points_draw",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_points_draw",
        dal_testo=intero,
    ),
    ImpostazioneProposta(
        campo="points_loss",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_points_loss",
        dal_testo=intero,
    ),
    # I gironi del girone all'italiana (ADR-076).
    ImpostazioneProposta(
        campo="max_groups",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_max_groups",
        dal_testo=intero,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=e_a_girone,
    ),
    ImpostazioneProposta(
        campo="group_seeding",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_group_seeding",
        dal_testo=testo_facoltativo,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=e_a_girone,
    ),
    # La fase finale dopo i gironi (ADR-081). La finalina proposta è la sua:
    # una gara a eliminazione diretta decide la propria.
    ImpostazioneProposta(
        campo="final_phase_mode",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_final_phase_mode",
        dal_testo=testo_facoltativo,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=ha_piu_gironi,
    ),
    ImpostazioneProposta(
        campo="qualifiers_per_group",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_qualifiers_per_group",
        dal_testo=intero,
        vuoto=Vuoto.COME_IL_CAMPIONATO,
        vale_se=ha_piu_gironi,
    ),
    ImpostazioneProposta(
        campo="third_place_match",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_third_place_match",
        dal_testo=si_o_no,
        vale_se=ha_piu_gironi,
    ),
    ImpostazioneProposta(
        campo="final_phase_time_limit_minutes",
        fascia=Fascia.REGOLE,
        dal_campionato="default_final_phase_time_limit_minutes",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_I_GIRONI,
        vale_se=ha_piu_gironi,
    ),
    ImpostazioneProposta(
        campo="final_phase_distance",
        fascia=Fascia.REGOLE,
        dal_campionato="default_final_phase_distance",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_I_GIRONI,
        vale_se=ha_piu_gironi,
    ),
    ImpostazioneProposta(
        campo="final_time_limit_minutes",
        fascia=Fascia.REGOLE,
        dal_campionato="default_final_time_limit_minutes",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_LA_FASE_FINALE,
        vale_se=ha_piu_gironi,
    ),
    ImpostazioneProposta(
        campo="final_distance",
        fascia=Fascia.REGOLE,
        dal_campionato="default_final_distance",
        dal_testo=intero_facoltativo,
        vuoto=Vuoto.COME_LA_FASE_FINALE,
        vale_se=ha_piu_gironi,
    ),
    # Il sistema delle serate di un campionato a piazzamenti (ADR-080).
    ImpostazioneProposta(
        campo="classification_system",
        fascia=Fascia.STRUTTURA,
        dal_campionato="default_gara_classification_system",
        dal_testo=testo_facoltativo,
        alla_nascita=False,
        vale_se=non_e_a_tabellone,
    ),
)

#: Le impostazioni che ogni gara decide da sé.
SOLO_DELLA_GARA: Tuple[Impostazione, ...] = (
    Impostazione("name", Fascia.LOGISTICA),
    Impostazione("location", Fascia.LOGISTICA),
    Impostazione("date", Fascia.LOGISTICA),
    Impostazione("time", Fascia.LOGISTICA),
    Impostazione("available_tables", Fascia.LOGISTICA),
    Impostazione("description", Fascia.LOGISTICA),
    Impostazione("discipline", Fascia.REGOLE),
    Impostazione("distance", Fascia.REGOLE),
    Impostazione("is_race_to", Fascia.REGOLE),
    Impostazione("handicap_type", Fascia.REGOLE),
    Impostazione("handicap_points_per_level", Fascia.REGOLE),
    Impostazione("x_challenge_id", Fascia.REGOLE),
    Impostazione("withdraw_policy", Fascia.REGOLE),
    Impostazione("matchmaking_strategy", Fascia.STRUTTURA),
    Impostazione("is_multi_set", Fascia.STRUTTURA),
    Impostazione("match_distance", Fascia.STRUTTURA),
    Impostazione("is_race_to_sets", Fascia.STRUTTURA),
    Impostazione("separate_teammates", Fascia.STRUTTURA),
    Impostazione("seeding_rating", Fascia.STRUTTURA),
    Impostazione("double_ko_rounds", Fascia.STRUTTURA),
    Impostazione("min_participants", Fascia.STRUTTURA),
    Impostazione("max_participants", Fascia.STRUTTURA),
    Impostazione("weight", Fascia.PESO),
)

IMPOSTAZIONI: Tuple[Impostazione, ...] = PROPOSTE_DAL_CAMPIONATO + SOLO_DELLA_GARA

#: Le proposte, per campo della gara e per colonna del campionato.
PROPOSTE_PER_CAMPO: Dict[str, ImpostazioneProposta] = {
    i.campo: i for i in PROPOSTE_DAL_CAMPIONATO
}
PROPOSTE_PER_COLONNA: Dict[str, ImpostazioneProposta] = {
    i.dal_campionato: i for i in PROPOSTE_DAL_CAMPIONATO
}


def campi_della_fascia(fascia: Fascia) -> FrozenSet[str]:
    return frozenset(i.campo for i in IMPOSTAZIONI if i.fascia is fascia)
