"""
Matchmaking Strategy Configuration System

Provides comprehensive configuration management for tournament pairing strategies,
enabling tournament directors to customize algorithm behavior based on tournament
format, player preferences, and organizational requirements.

Features:
- Strategy-specific constraint validation
- Policy compatibility checking
- Configuration serialization for database storage
- Tournament format optimization recommendations

Business Context:
    American Pool tournaments require different approaches based on format:
    - Casual events: Random pairing with anti-rematch
    - Competitive tournaments: Amalfi algorithm with classification
    - League play: Round-robin for complete standings
    - Championships: Elimination brackets for clear winners
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from flask_babel import lazy_gettext as _l


class MatchmakingStrategy(str, Enum):
    AMALFI = "amalfi"
    ROUND_ROBIN = "round_robin"
    DIRECT_ELIMINATION = "direct_elimination"
    DOUBLE_KNOCKOUT = "double_knockout"
    RANDOM = "random"


# Il nome mostrato di ogni formato, e l'ordine in cui i menu li elencano. E'
# l'unica fonte: i menu della gara (`get_available_strategies`), quelli del
# campionato (`CAMPIONATO_TYPES`) e le pagine (filtro `nome_formula`). Fino al
# 2026-10-11 erano tre copie, e il menu della modifica della gara diceva
# «Round Robin» e «Direct Elimination» mentre il modale «Nuova gara» diceva
# «Girone all'italiana» e «Random» dove la guida dice «Casuale».
# `lazy_gettext` perche' `CAMPIONATO_TYPES` si costruisce all'import, fuori da
# una richiesta: il nome si traduce quando si legge.
ETICHETTE_STRATEGIA = {
    MatchmakingStrategy.AMALFI: _l("Amalfi"),
    MatchmakingStrategy.RANDOM: _l("Casuale"),
    MatchmakingStrategy.ROUND_ROBIN: _l("Girone all'italiana"),
    MatchmakingStrategy.DIRECT_ELIMINATION: _l("Eliminazione diretta"),
    MatchmakingStrategy.DOUBLE_KNOCKOUT: _l("Doppio KO"),
}


def etichetta_strategia(strategy: Any) -> str:
    """Il nome, tradotto, di un formato di gara (valore in colonna o enum).

    Un valore fuori vocabolario non sparisce: si mostra ripulito, come
    facevano le pagine prima di avere un nome per ognuno.
    """
    valore = getattr(strategy, "value", strategy)
    if not valore:
        return ""
    try:
        return str(ETICHETTE_STRATEGIA[MatchmakingStrategy(valore)])
    except (ValueError, KeyError):
        return str(valore).replace("_", " ").capitalize()


# Strategie il cui esito è un tabellone: ammettono solo il sistema POSITION,
# portano con sé le opzioni di sorteggio (separazione compagni, finalina,
# formula a gironi) e sono le sole per cui esiste una vista tabellone.
# Vive qui e non fra le route perché la domanda "questa gara ha un tabellone?"
# se la pongono anche i modelli e i template, non solo il parser dei form.
BRACKET_STRATEGIES = frozenset(
    {
        MatchmakingStrategy.DIRECT_ELIMINATION.value,
        MatchmakingStrategy.DOUBLE_KNOCKOUT.value,
    }
)


def resolve_classification_system(strategy: str, requested: str) -> str:
    """Sistema di classifica coerente con la strategia scelta.

    Sul tabellone è POSITION e basta: chiederlo all'utente per poi rifiutare
    ogni altra risposta sarebbe solo un modo di far fallire il salvataggio.
    Fuori dal tabellone POSITION non ha senso, quindi si ricade su WINS.

    Vive nel dominio perché una gara riceve il sistema del campionato da tre
    strade — il form, la gara di playoff e il cambio di sistema sul campionato
    (SPECIFICHE.md riga 289) — e devono decidere tutte e tre allo stesso modo.
    """
    if strategy in BRACKET_STRATEGIES:
        return "POSITION"
    return requested if requested in ("WINS", "RACK", "POINTS") else "WINS"


def minimum_players_for(strategy: str) -> int:
    """Iscritti minimi richiesti dal formato (1 se il formato non li impone).

    È lo stesso pavimento che il sorteggio applica alla dimensione del
    tabellone: sotto 4 l'eliminazione diretta non ha abbastanza turni, sotto 8
    il losers bracket del doppio KO è troppo corto per avere senso. I valori
    stanno in `bracket.py` e si leggono da lì — riscriverli qui vorrebbe dire
    avere due minimi che possono divergere.
    """
    from .bracket import (
        MIN_BRACKET_SIZE_DIRECT_ELIMINATION,
        MIN_BRACKET_SIZE_DOUBLE_KNOCKOUT,
    )

    return {
        MatchmakingStrategy.DIRECT_ELIMINATION.value: (
            MIN_BRACKET_SIZE_DIRECT_ELIMINATION
        ),
        MatchmakingStrategy.DOUBLE_KNOCKOUT.value: MIN_BRACKET_SIZE_DOUBLE_KNOCKOUT,
    }.get(strategy, 1)


class FirstRoundPolicy(str, Enum):
    RANDOM = "random"
    RATING = "rating"
    CLASSIFICATION = "classification"


class OddNumberPolicy(str, Enum):
    NO = "no"  # Parity waitlist - players making odd count go to waiting list
    BYE = "bye"
    BYE_WITH_CHALLENGE = "bye_with_challenge"
    TRIO = "trio"


# =============================================================================
# Strategy Behavior Configuration
# =============================================================================
# These enums and config define behavioral differences between strategies


class ClassificationType(str, Enum):
    """How classification is structured."""

    PER_ROUND = "per_round"  # Separate classification per round (Amalfi)
    OVERALL = "overall"  # Single cumulative classification (Random)


class ClassificationCriteria(str, Enum):
    """What determines ranking in classification."""

    MATCH_WINS = "match_wins"  # Primary: wins, secondary: rack difference (Amalfi)
    RACKS_WON = "racks_won"  # Only total racks won count (Random)


class ClassificationUpdateTiming(str, Enum):
    """When classification is recalculated."""

    ON_ROUND_COMPLETE = "round_complete"  # After all round matches finish (Amalfi)
    ON_MATCH_COMPLETE = "match_complete"  # After each individual match (Random)


@dataclass(frozen=True)
class StrategyBehaviorConfig:
    """Defines behavioral differences between matchmaking strategies.

    This configuration captures how different strategies behave regarding:
    - Round locking (can previous rounds be modified?)
    - Classification (structure, criteria, update timing)
    - Bye/odd number handling defaults
    - Match reset permissions

    Design: Frozen dataclass for immutability. Use STRATEGY_BEHAVIORS registry
    to access configuration for each strategy.
    """

    # Round locking
    supports_round_locking: bool

    # Classification behavior
    classification_type: ClassificationType
    classification_criteria: ClassificationCriteria
    classification_update: ClassificationUpdateTiming

    # Bye/odd number handling - function that takes distance and returns default policy
    default_odd_policy_fn: Callable[[int], OddNumberPolicy]

    # Trio constraints (per ADR-005: trio only valid for distances 2-7)
    trio_min_distance: int = 2
    trio_max_distance: int = 7

    # Round creation behavior
    creates_all_rounds_at_startup: bool = False

    def get_default_odd_policy(self, distance: int) -> OddNumberPolicy:
        """Get the default odd number policy based on distance."""
        return self.default_odd_policy_fn(distance)

    def can_use_trio(self, distance: int) -> bool:
        """Check if trio matches are allowed for this distance.

        Trio is only valid for distances 2-7 (ADR-005).
        - Distance 1: Not enough racks for round-robin format
        - Distance > 7: Too many racks, impractical for trio format
        """
        return self.trio_min_distance <= distance <= self.trio_max_distance


def _amalfi_odd_policy(_distance: int) -> OddNumberPolicy:
    """Amalfi default: always BYE (X) regardless of distance."""
    return OddNumberPolicy.BYE


def _random_odd_policy(distance: int) -> OddNumberPolicy:
    """Random default: TRIO if distance 2-7 (per ADR-005), else BYE_WITH_CHALLENGE."""
    if 2 <= distance <= 7:
        return OddNumberPolicy.TRIO
    return OddNumberPolicy.BYE_WITH_CHALLENGE


STRATEGY_BEHAVIORS: Dict[MatchmakingStrategy, StrategyBehaviorConfig] = {
    MatchmakingStrategy.AMALFI: StrategyBehaviorConfig(
        supports_round_locking=True,
        classification_type=ClassificationType.PER_ROUND,
        classification_criteria=ClassificationCriteria.MATCH_WINS,
        classification_update=ClassificationUpdateTiming.ON_ROUND_COMPLETE,
        default_odd_policy_fn=_amalfi_odd_policy,
    ),
    MatchmakingStrategy.RANDOM: StrategyBehaviorConfig(
        supports_round_locking=False,
        classification_type=ClassificationType.OVERALL,
        classification_criteria=ClassificationCriteria.RACKS_WON,
        classification_update=ClassificationUpdateTiming.ON_MATCH_COMPLETE,
        default_odd_policy_fn=_random_odd_policy,
        creates_all_rounds_at_startup=True,
    ),
    MatchmakingStrategy.ROUND_ROBIN: StrategyBehaviorConfig(
        supports_round_locking=True,
        classification_type=ClassificationType.PER_ROUND,
        classification_criteria=ClassificationCriteria.MATCH_WINS,
        classification_update=ClassificationUpdateTiming.ON_ROUND_COMPLETE,
        default_odd_policy_fn=_amalfi_odd_policy,
    ),
    MatchmakingStrategy.DIRECT_ELIMINATION: StrategyBehaviorConfig(
        supports_round_locking=True,
        classification_type=ClassificationType.PER_ROUND,
        classification_criteria=ClassificationCriteria.MATCH_WINS,
        classification_update=ClassificationUpdateTiming.ON_ROUND_COMPLETE,
        default_odd_policy_fn=_amalfi_odd_policy,
    ),
    MatchmakingStrategy.DOUBLE_KNOCKOUT: StrategyBehaviorConfig(
        supports_round_locking=True,
        classification_type=ClassificationType.PER_ROUND,
        classification_criteria=ClassificationCriteria.MATCH_WINS,
        classification_update=ClassificationUpdateTiming.ON_ROUND_COMPLETE,
        default_odd_policy_fn=_amalfi_odd_policy,
    ),
}


def get_strategy_behavior(strategy: MatchmakingStrategy) -> StrategyBehaviorConfig:
    """Get behavior configuration for a strategy.

    Args:
        strategy: The matchmaking strategy

    Returns:
        StrategyBehaviorConfig for the strategy

    Raises:
        KeyError: If strategy not found in registry
    """
    return STRATEGY_BEHAVIORS[strategy]


@dataclass
class StrategyConfiguration:
    """Comprehensive configuration for tournament matchmaking strategies.

    Encapsulates all settings that control how pairing algorithms behave,
    including first-round seeding, odd-number handling, and anti-rematch policies.
    Provides validation to ensure configuration compatibility with chosen strategy.

    Design Pattern: Value Object with validation capabilities
    """

    strategy: MatchmakingStrategy
    first_round_policy: FirstRoundPolicy
    odd_number_policy: OddNumberPolicy
    anti_rematch_enabled: bool
    rounds_count: Optional[int] = None

    def validate(
        self,
        num_players: Optional[int] = None,
        distance: Optional[int] = None,
        is_race_to: Optional[bool] = None,
    ) -> List[str]:
        """Validate config consistency against strategy constraints.

        Full title: Validate configuration consistency against strategy
        constraints and tournament parameters.

        Comprehensive validation ensuring the configuration will produce successful
        tournament execution without runtime failures or suboptimal player experience.

        Validation Categories:
        1. Strategy-specific policy compatibility
        2. Player count vs. strategy requirements
        3. Trio match feasibility (distance-dependent)
        4. Required vs. optional feature alignment
        5. Round count optimization for fixed-round strategies

        Args:
            num_players: Expected tournament player count for optimization
            distance: Tournament format distance (affects trio match complexity)
            is_race_to: Whether match uses race-to or exact scoring
                (trio requires race-to)

        Returns:
            List of validation error messages (empty if configuration is valid)

        Business Value:
            Prevents tournament setup errors that could disrupt player experience
            and provides clear guidance for configuration improvements.
        """
        errors = []

        # Retrieve strategy-specific requirements and limitations
        constraints = STRATEGY_CONSTRAINTS.get(self.strategy)
        if not constraints:
            errors.append(f"Strategia {self.strategy.value} non supportata")
            return errors

        # Ensure first-round seeding policy is supported by chosen strategy
        if self.first_round_policy.value not in constraints["first_round_policies"]:
            errors.append(
                f"{self.strategy.value} non supporta la policy di "
                f"primo turno {self.first_round_policy.value}"
            )

        # Verify odd-player handling method is compatible with strategy
        if self.odd_number_policy.value not in constraints["odd_policies"]:
            errors.append(
                f"{self.strategy.value} non supporta la policy per "
                f"numero dispari {self.odd_number_policy.value}"
            )

        # Check trio match feasibility against tournament format complexity
        # Per ADR-005: Trio allowed for distances 2-7 only
        # Trio is compatible with BOTH "Race to N" AND "Exactly N" modes
        # (when using rack-based classification, ties are acceptable)
        if self.odd_number_policy == OddNumberPolicy.TRIO:
            if distance and (distance < 2 or distance > 7):
                errors.append("Match a tre supportati solo per distanze da 2 a 7")

        # Ensure anti-rematch requirements are met for strategy integrity
        if not self.anti_rematch_enabled and constraints.get("anti_rematch_required"):
            errors.append(f"{self.strategy.value} richiede anti-rematch abilitato")

        # Verify round count matches strategy requirements for optimal
        # tournament flow
        if constraints["fixed_rounds"] and num_players:
            required_rounds = calculate_rounds_for_strategy(self.strategy, num_players)
            if self.rounds_count and self.rounds_count != required_rounds:
                errors.append(
                    f"{self.strategy.value} con {num_players} giocatori "
                    f"richiede esattamente {required_rounds} turni"
                )

        return errors

    def to_dict(self) -> Dict:
        """Serialize configuration to dictionary format for database persistence.

        Returns:
            Dictionary with all configuration values in database-compatible format
        """
        return {
            "matchmaking_strategy": self.strategy.value,
            "first_round_policy": self.first_round_policy.value,
            "odd_number_policy": self.odd_number_policy.value,
            "anti_rematch_enabled": self.anti_rematch_enabled,
            "rounds_count": self.rounds_count,
        }

    @classmethod
    def from_gara(cls, gara) -> "StrategyConfiguration":
        """Reconstruct configuration from tournament (Gara) database model.

        Factory method for creating configuration objects from persisted tournament
        settings, enabling consistent strategy behavior across tournament sessions.

        Args:
            gara: Tournament model with stored configuration attributes

        Returns:
            StrategyConfiguration object ready for validation and execution
        """
        return cls(
            strategy=MatchmakingStrategy(
                gara.matchmaking_strategy or MatchmakingStrategy.AMALFI.value
            ),
            first_round_policy=FirstRoundPolicy(
                gara.first_round_policy or FirstRoundPolicy.RANDOM.value
            ),
            odd_number_policy=OddNumberPolicy(
                gara.odd_number_policy or OddNumberPolicy.BYE.value
            ),
            anti_rematch_enabled=(
                gara.anti_rematch_enabled
                if gara.anti_rematch_enabled is not None
                else True
            ),
            rounds_count=gara.rounds_count,
        )


# Strategy constraints definition
# compatible_classification_systems: which campionato classification systems work with
# this strategy
#   - WINS: ranking by match wins, then rack difference
#   - RACK: ranking by total racks won
#   - POINTS: ranking by points per result (win/draw/loss), then the chain
#   - POSITION: ranking by bracket position (elimination formats only)
STRATEGY_CONSTRAINTS = {
    MatchmakingStrategy.ROUND_ROBIN: {
        "first_round_policies": ["random"],
        # Nel girone il dispari si gestisce solo col riposo, che non vale
        # niente (SPECIFICHE.md, nota del 2026-10-11): una prova al posto del
        # riposo non avrebbe niente da dare in classifica.
        "odd_policies": ["bye"],
        "fixed_rounds": True,
        "anti_rematch": False,
        "anti_rematch_required": False,
        "description": _l("Girone all'italiana: tutti contro tutti"),
        "compatible_classification_systems": ["WINS", "RACK", "POINTS"],
    },
    MatchmakingStrategy.DIRECT_ELIMINATION: {
        "first_round_policies": ["random", "rating", "classification"],
        "odd_policies": ["bye", "bye_with_challenge"],
        "fixed_rounds": True,
        "anti_rematch": False,
        "anti_rematch_required": False,
        "description": _l("Eliminazione diretta: chi perde è eliminato"),
        "compatible_classification_systems": ["POSITION"],
    },
    MatchmakingStrategy.DOUBLE_KNOCKOUT: {
        "first_round_policies": ["random", "rating", "classification"],
        "odd_policies": ["bye", "bye_with_challenge"],
        "fixed_rounds": True,
        "anti_rematch": False,
        "anti_rematch_required": False,
        "description": _l("Doppia eliminazione: due sconfitte per essere eliminati"),
        "compatible_classification_systems": ["POSITION"],
    },
    MatchmakingStrategy.AMALFI: {
        "first_round_policies": ["random", "rating", "classification"],
        "odd_policies": ["no", "bye", "bye_with_challenge", "trio"],
        "fixed_rounds": False,
        "anti_rematch": True,
        "anti_rematch_required": True,
        "description": _l("Sistema Amalfi: abbinamenti dinamici con anti-reincontro"),
        "compatible_classification_systems": ["WINS", "RACK", "POINTS"],
    },
    MatchmakingStrategy.RANDOM: {
        "first_round_policies": ["random"],
        "odd_policies": ["no", "bye", "bye_with_challenge", "trio"],
        "fixed_rounds": False,
        "anti_rematch": True,
        "anti_rematch_required": False,
        "description": _l("Abbinamenti casuali con anti-reincontro"),
        "compatible_classification_systems": ["WINS", "RACK", "POINTS"],
    },
}


def get_available_strategies() -> Dict[str, Any]:
    """Return available strategies with their configurations for UI display."""
    strategies: Dict[str, Any] = {}
    # Nell'ordine dei menu, coi nomi tradotti (`ETICHETTE_STRATEGIA`).
    for strategy in ETICHETTE_STRATEGIA:
        constraints = STRATEGY_CONSTRAINTS.get(strategy, {})
        strategies[strategy.value] = {
            "name": strategy.value,
            "display_name": etichetta_strategia(strategy),
            # Le descrizioni sono `lazy_gettext`: qui si traducono, perche' il
            # dizionario arriva nel `data-vincoli` attraverso `tojson`.
            "description": str(constraints.get("description", "")),
            "constraints": {
                **constraints,
                "description": str(constraints.get("description", "")),
            },
        }
    return strategies


def get_strategies_for_classification_system(
    classification_system: str,
) -> List[str]:
    """Derive list of compatible matchmaking strategies for a classification system.

    Inverts the STRATEGY_CONSTRAINTS mapping to get strategies by classification.
    This is derived dynamically to maintain single source of truth.

    Args:
        classification_system: One of 'WINS', 'RACK', 'POSITION'

    Returns:
        List of strategy values (e.g., ['amalfi', 'random']) compatible
        with this classification system
    """
    compatible = []
    for strategy, constraints in STRATEGY_CONSTRAINTS.items():
        if classification_system in constraints.get(
            "compatible_classification_systems", []
        ):
            compatible.append(strategy.value)
    return compatible


def get_classification_compatibility_map() -> Dict[str, List[str]]:
    """Build complete mapping of classification systems to compatible strategies.

    Derives the inverse map from STRATEGY_CONSTRAINTS for use in UI components.
    Called once per request, result can be passed to templates.

    Returns:
        Dict mapping classification system names to lists of strategy values.
        Example: {'WINS': ['amalfi', 'random'], 'POSITION': ['direct_elimination']}
    """
    all_systems = set()
    for constraints in STRATEGY_CONSTRAINTS.values():
        all_systems.update(constraints.get("compatible_classification_systems", []))

    return {
        system: get_strategies_for_classification_system(system)
        for system in sorted(all_systems)
    }


def calculate_rounds_for_strategy(
    strategy: MatchmakingStrategy, num_players: int
) -> int:
    """Calculate optimal round count for tournament strategy and player count.

    Different strategies require specific round counts for proper tournament flow:
    - Round-Robin: n-1 rounds with n even, n with n odd (everyone rests once)
    - Direct Elimination: k = log2(S) rounds (binary elimination tree)
    - Double Knockout: 2k rounds (winners, losers, finale; la bella e' a parte)
    - Flexible strategies: Sensible defaults based on tournament size

    Per le due strategie a tabellone il conteggio passa da
    `models.matchmaking.bracket`, che e' la stessa aritmetica usata dal
    sorteggio: `S` include il **pavimento di formato** (4 per l'eliminazione
    diretta, 8 per il doppio KO), altrimenti una gara al minimo di iscritti
    otterrebbe qui un numero di turni diverso da quello che il sorteggio le
    scrivera' poi addosso.

    Il doppio KO conta `2k` turni **programmati**: la bella non e' fra questi,
    perche' si gioca solo se la finale la vince il campione del losers bracket.
    Fino alla issue #239 il conteggio era `2k + 1` e la gara dichiarava un
    turno che meta' delle volte non esiste — l'interfaccia lo apriva senza
    partite e non offriva piu' modo di terminare. La ricorrenza che fissa il
    numero, e il fatto che `2k` e `2k + 1` la soddisfino entrambe (cambia solo
    la base), stanno in `tests/new/unit/test_doppio_ko_conteggio_turni.py`.

    Args:
        strategy: Tournament pairing algorithm
        num_players: Total confirmed player count

    Returns:
        Recommended number of rounds for optimal tournament progression

    Business Logic:
        Proper round calculation ensures tournaments conclude naturally
        with clear winners and appropriate time investment for participants.
    """
    from .bracket import (
        MIN_BRACKET_SIZE_DIRECT_ELIMINATION,
        MIN_BRACKET_SIZE_DOUBLE_KNOCKOUT,
        bracket_size,
        total_rounds,
    )

    if strategy == MatchmakingStrategy.ROUND_ROBIN:
        # Con N dispari ognuno riposa una volta: servono N turni, non N-1
        # (`RoundRobinStrategy.get_total_rounds_needed`, metodo del poligono
        # col giocatore fantasma). Fino al 2026-10-06 qui c'era N-1 anche per
        # i dispari, e la validazione chiedeva un turno in meno del calendario.
        if num_players < 2:
            return 1
        return num_players if num_players % 2 else num_players - 1
    elif strategy == MatchmakingStrategy.DIRECT_ELIMINATION:
        if num_players < 2:
            return 1
        size = max(bracket_size(num_players), MIN_BRACKET_SIZE_DIRECT_ELIMINATION)
        return total_rounds(size)
    elif strategy == MatchmakingStrategy.DOUBLE_KNOCKOUT:
        if num_players < 2:
            return 1
        size = max(bracket_size(num_players), MIN_BRACKET_SIZE_DOUBLE_KNOCKOUT)
        return total_rounds(size, double_elimination=True)
    else:
        # For flexible strategies, return a sensible default
        return min(num_players - 1, 5)


def get_trio_configuration(distance: int) -> Optional[Dict]:
    """Get trio match format configuration based on tournament distance.

    Trio matches (three-player format) are used when odd player counts occur
    in tournaments. The format complexity scales with tournament distance to
    maintain appropriate match duration and competitive balance.

    Configuration Elements:
    - mini_rounds: Number of rotation phases within the trio match
    - racks_per_player: Individual rack allocation for fair competition
    - total_racks: Overall match length
    - scoring: Point calculation method for tournament standings

    Args:
        distance: Tournament format distance (3-7 supported)

    Returns:
        Dict with trio configuration parameters, or None if distance unsupported

    Business Context:
        Pool trio matches require careful balancing of game time, fairness,
        and integration with overall tournament scoring systems.
    """
    trio_configs = {
        3: {
            "mini_rounds": 1,
            "racks_per_player": 2,
            "total_racks": 3,
            "scoring": "1 + racks_won",
        },
        4: {
            "mini_rounds": 2,
            "racks_per_player": 4,
            "total_racks": 6,
            "scoring": "racks_won",
        },
        5: {
            "mini_rounds": 2,
            "racks_per_player": 4,
            "total_racks": 6,
            "scoring": "1 + racks_won",
        },
        6: {
            "mini_rounds": 3,
            "racks_per_player": 6,
            "total_racks": 9,
            "scoring": "racks_won",
        },
        7: {
            "mini_rounds": 3,
            "racks_per_player": 6,
            "total_racks": 9,
            "scoring": "1 + racks_won",
        },
    }
    return trio_configs.get(distance)


def validate_strategy_change(
    old_strategy: MatchmakingStrategy,
    new_strategy: MatchmakingStrategy,
    gara_status: str,
) -> Tuple[bool, Optional[str]]:
    """Validate tournament strategy change based on competition status.

    Full title: Validate tournament strategy change based on current
    competition status and compatibility.

    Strategy changes are restricted to prevent tournament disruption and maintain
    competitive integrity. Only compatible strategies can be swapped, and only
    during appropriate tournament phases.

    Validation Rules:
    1. Strategy changes only allowed during SETUP phase (before player registration)
    2. Format compatibility required (can't mix elimination with round-robin)
    3. Player commitment considerations (elimination vs. guaranteed games)

    Args:
        old_strategy: Current tournament strategy
        new_strategy: Desired new strategy
        gara_status: Current tournament phase status

    Returns:
        Tuple of (change_allowed, reason_if_blocked)

    Business Impact:
        Prevents tournament disruption while allowing reasonable configuration
        adjustments during setup phases.
    """
    from models.status_enum import GaraStatus

    # Strategy changes restricted to setup phase to prevent player disruption
    if gara_status != GaraStatus.SETUP.value:
        return False, "La strategia può essere modificata solo in fase di setup"

    # Ensure new strategy is compatible with tournament format expectations
    if old_strategy in [
        MatchmakingStrategy.DIRECT_ELIMINATION,
        MatchmakingStrategy.DOUBLE_KNOCKOUT,
    ]:
        if new_strategy not in [
            MatchmakingStrategy.DIRECT_ELIMINATION,
            MatchmakingStrategy.DOUBLE_KNOCKOUT,
        ]:
            return False, "Non è possibile passare da eliminazione a girone"

    return True, None


def bracket_derived_fields(data: Dict[str, Any]) -> Dict[str, Any]:
    """Campi che sul tabellone non sono una scelta, ma una conseguenza.

    Sei impostazioni del form non hanno alcun effetto su una gara a
    tabellone, e chiederle significava solo far credere che decidessero
    qualcosa:

    * **gestione forfait** — nessuna delle due strategie legge
      ``withdraw_policy``. Dopo il sorteggio il tabellone non si tocca più:
      chi si ritira lascia avanzare l'avversario a tavolino, e "escludi dal
      turno" lascerebbe un nodo senza giocatori.
    * **giocatori dispari** — nemmeno ``odd_number_policy`` viene letto. I bye
      sono strutturali (``S - n`` buchi ai primi seed), non una politica: un
      trio o una lista d'attesa non hanno un posto nell'albero.
    * **spareggio SSR** — le strategie POSITION dichiarano
      ``requires_tiebreaker=False``, perché i pari merito per banda sono
      l'esito voluto. Il flag acceso non produceva alcuno spareggio.
    * **numero di turni** — lo riscrive il sorteggio sugli iscritti effettivi
      (ADR-038). Qui vale la stima da ``max_participants``, che è anche il
      tetto massimo: il valore digitato dal director veniva buttato comunque.
    * **numero esatto di rack (e di set)** — sul tabellone conta solo chi passa
      il turno. Il vincitore è deciso appena uno arriva a ``(N+1)/2``, e i rack
      dopo quel punto non cambiano né il tabellone né la classifica, che è per
      posizione e non guarda i rack: sono solo partite più lunghe a parità di
      risultato. Con un numero pari è anche peggio, perché la partita può finire
      in parità e il nodo resterebbe senza vincitore.
    * **anti-reincontro** — nemmeno ``anti_rematch_enabled`` viene letto, e non
      avrebbe cosa fare: nel tabellone due giocatori non possono reincontrarsi,
      perché chi perde esce. Nel doppio KO il reincontro fra un ripescato e chi
      lo aveva battuto è previsto dal formato, e l'incrocio del losers bracket
      lo allontana già per costruzione.

    Il minimo iscritti viene alzato al pavimento del formato: il default del
    form è 6, che per il doppio KO (che ne vuole 8) avrebbe dato una gara
    impossibile da avviare.
    """
    from models.status_enum import WithdrawPolicy

    from .bracket import group_format_total_rounds

    strategy = data["matchmaking_strategy"]
    if strategy not in BRACKET_STRATEGIES:
        return {}

    derived: Dict[str, Any] = {
        "withdraw_policy": WithdrawPolicy.FORFEIT.value,
        "odd_number_policy": OddNumberPolicy.BYE.value,
        # Sempre "a chi arriva prima", sui rack e sui set.
        "is_race_to": True,
        "is_race_to_sets": True,
        "anti_rematch_enabled": False,
    }

    floor = minimum_players_for(strategy)
    derived["min_participants"] = max(data.get("min_participants") or floor, floor)

    capienza = data.get("max_participants")
    if capienza:
        # Con una fase a gironi i turni sono `2w - 1` di girone piu' quelli del
        # tabellone finale fra i qualificati: molti meno del doppio KO pieno
        # sulla stessa capienza (6 invece di 8 con 16 iscritti, 8 invece di 12
        # con 48). Il sorteggio lo sa gia' — `DoubleKnockoutStrategy` fissa
        # `rounds_count` sugli iscritti effettivi con la stessa funzione — ma
        # fino a quel momento il direttore leggeva la stima del formato
        # sbagliato, in creazione e sulla pagina della gara.
        gruppi = data.get("double_ko_rounds")
        if gruppi:
            derived["rounds_count"] = group_format_total_rounds(
                int(capienza), int(gruppi)
            )
        else:
            derived["rounds_count"] = calculate_rounds_for_strategy(
                MatchmakingStrategy(strategy), int(capienza)
            )

    return derived


def anti_rematch_for_strategy(strategy: Any, anti_rematch: bool) -> bool:
    """L'anti-reincontro **proposto** a una gara, data la sua strategia.

    Serve quando la gara non lo sceglie e prende la proposta del campionato.
    Amalfi lo impone (`anti_rematch_required`): un campionato girone
    all'italiana non lo propone, perché lì non serve, e la sua serata Amalfi
    veniva rifiutata dalla validazione della strategia. Qui la proposta si
    accende; le altre strategie la tengono com'è.

    Non vale per una scelta esplicita: chi spegne la casella su una gara
    Amalfi riceve il rifiuto con il suo messaggio.
    """
    strategia = getattr(strategy, "value", strategy)
    vincoli = next(
        (v for k, v in STRATEGY_CONSTRAINTS.items() if k.value == strategia), {}
    )
    if vincoli.get("anti_rematch_required"):
        return True
    return bool(anti_rematch)


def odd_policy_for_strategy(strategy: Any, odd_policy: Any) -> Any:
    """La formula dei dispari che la gara tiene davvero, data la strategia.

    Col girone all'italiana il dispari si gestisce solo col riposo semplice
    (SPECIFICHE.md, nota del 2026-10-11): la X con prova non c'è più. Una gara
    girone a cui arriva «X con prova» — proposta dal campionato, da un modulo
    vecchio, da una configurazione di playoff — **ripiega sul riposo** invece
    di essere rifiutata: è la stessa scelta, «chi è di troppo sta fermo», detta
    nell'unica forma che il girone ammette. Ogni altra combinazione torna
    com'è, e la validano i vincoli di sempre.
    """
    strategia = getattr(strategy, "value", strategy)
    formula = getattr(odd_policy, "value", odd_policy)
    if (
        strategia == MatchmakingStrategy.ROUND_ROBIN.value
        and formula == OddNumberPolicy.BYE_WITH_CHALLENGE.value
    ):
        return OddNumberPolicy.BYE.value
    return formula


def primo_turno_si_sceglie(strategy: Any) -> bool:
    """Se la strategia lascia scegliere come si abbina il primo turno.

    Girone all'italiana e Random sorteggiano sempre: lì il criterio non è una
    scelta, e non c'è niente da dire a chi legge il regolamento.
    """
    strategia = getattr(strategy, "value", strategy)
    return any(
        len(vincoli["first_round_policies"]) > 1
        for nome, vincoli in STRATEGY_CONSTRAINTS.items()
        if nome.value == strategia
    )


def finalina_si_sceglie(strategy: Any, double_ko_rounds: Optional[int]) -> bool:
    """La finalina ha senso solo dove il terzo posto è un pari merito.

    A eliminazione diretta i due semifinalisti sconfitti escono allo stesso
    turno e restano terzi a pari merito: è lì che la finalina serve.

    Nel doppio KO **pieno** no: il terzo è chi perde la finale del losers
    bracket, un risultato sul campo e non un'ambiguità: far rigiocare quel
    posto aggiungerebbe un match che il formato non prevede. Ma con la fase a
    gironi (formula FISBB) il tabellone finale è a eliminazione diretta pura,
    quindi il pari merito ricompare e la finalina torna ad avere senso.

    Dopo i gironi all'italiana la finalina fa parte della fase finale
    (ADR-081), che ha regole sue.
    """
    strategia = getattr(strategy, "value", strategy)
    if strategia == MatchmakingStrategy.DIRECT_ELIMINATION.value:
        return True
    if strategia == MatchmakingStrategy.DOUBLE_KNOCKOUT.value:
        return bool(double_ko_rounds)
    return False


def first_round_policy_for_strategy(strategy: Any, policy: Any) -> str:
    """Il primo abbinamento che la gara tiene davvero, data la strategia.

    Il campionato propone un primo abbinamento a tutte le sue gare, ma girone
    all'italiana e Random lo sorteggiano sempre (`STRATEGY_CONSTRAINTS`): la
    proposta «basato su classifica» a una di quelle gare **ripiega sul
    sorteggio** invece di far rifiutare la gara. Un valore sconosciuto vale
    sorteggio, com'è sempre stato per le gare.
    """
    strategia = getattr(strategy, "value", strategy)
    formula = getattr(policy, "value", policy) or FirstRoundPolicy.RANDOM.value
    try:
        vincoli = STRATEGY_CONSTRAINTS[MatchmakingStrategy(strategia)]
    except (KeyError, ValueError):
        return FirstRoundPolicy.RANDOM.value
    if formula not in vincoli["first_round_policies"]:
        return FirstRoundPolicy.RANDOM.value
    return formula
