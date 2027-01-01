"""Il «Regolamento di gara»: cosa vale adesso, turno per turno, e la storia.

La pagina pubblica dell'ADR-075, visibile a tutti, per eventuali
contestazioni:

1. **In vigore**: ogni impostazione, e se è stata cambiata, quando e da quale
   turno vale;
2. **Per turno**, solo se i turni non hanno tutti le stesse regole: «Turni
   1–3: al 5 · dal turno 4: al 7 (cambiato il 29/09 alle 21:40)»;
3. la **storia delle modifiche**, dalla più recente;
4. in fondo, se c'è, **«Regolamento completo»**: il documento del
   regolamento, che segue il campionato in diretta come la locandina.

I turni già nati leggono le regole fissate sulle loro partite; quelli ancora
da giocare le regole di adesso, con i cambi per turno.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from flask_babel import gettext as _

from models.match.distance import Distance

from .models import SettingsChange
from .service import StoriaModificheService, serializza

#: Le impostazioni che la pagina mostra, nell'ordine in cui si leggono.
CAMPI_IN_VIGORE: Tuple[str, ...] = (
    "date",
    "time",
    "location",
    "entry_fee",
    "discipline",
    "distance",
    "is_race_to",
    "start_rule",
    "break_rule",
    "has_handicap",
    "time_limit_minutes",
    "matchmaking_strategy",
    "max_groups",
    "double_ko_rounds",
    "third_place_match",
    "rounds_count",
    "first_round_policy",
    "separate_teammates",
    "classification_system",
    "odd_number_policy",
    "x_challenge_id",
    "anti_rematch_enabled",
    "withdraw_policy",
    "min_participants",
    "max_participants",
    "catena_turno",
    "catena_gara",
)

#: Le impostazioni che si leggono dentro la frase di un'altra: un loro cambio
#: si vede accanto a quella riga.
SI_LEGGONO_CON: Dict[str, Tuple[str, ...]] = {
    "location": ("billiard_hall_id",),
    # «Al 3 set, ogni set al 5 triangoli» (`Distance.to_display_string`).
    "distance": ("is_multi_set", "match_distance", "is_race_to_sets"),
    # «Sì: chi è di categoria inferiore parte in vantaggio…» (ADR-095).
    "has_handicap": ("handicap_type", "handicap_points_per_level"),
    # La formula a gironi e la fase finale (`GironiService.frase`).
    "max_groups": (
        "group_seeding",
        "separate_teammates",
        "final_phase_mode",
        "qualifiers_per_group",
        "third_place_match",
        "final_phase_time_limit_minutes",
        "final_phase_distance",
        "final_time_limit_minutes",
        "final_distance",
    ),
    # «3 punti la vittoria…», la riga sotto il sistema di classifica.
    "punti_in_classifica": ("points_win", "points_draw", "points_loss"),
}

#: Le impostazioni che la pagina non dice, ciascuna col perché. Chi ne aggiunge
#: una al registro sceglie: una riga, dentro un'altra frase, o qui.
FUORI_DAL_REGOLAMENTO: Dict[str, str] = {
    "name": "è il titolo della pagina",
    "description": "sta nella pagina della gara, non è una regola",
    "available_tables": "è l'organizzazione della sala, non una regola",
    "weight": "quanto conta la gara lo dice il Regolamento del campionato",
    "seeding_rating": "ha un valore solo, l'ELO, e non si sceglie",
}


@dataclass
class Impostazione:
    campo: str
    valore: str
    #: L'ultima voce della storia che l'ha cambiata, se c'è.
    cambiata: Optional[SettingsChange] = None
    #: Al posto del valore, una frase intera: le catene degli spareggi si
    #: leggono «A pari vittorie conta …» (ADR-078).
    frase: Optional[str] = None


#: Le catene degli spareggi, campo → livello (ADR-078).
_CATENE = {
    "catena_turno": "turno",
    "catena_gara": "gara",
    "default_catena_turno": "turno",
    "default_catena_gara": "gara",
    "catena_generale": "campionato",
}


def frase_della_fase_finale(gara: Any, catena: Any, sistema: Any) -> Optional[str]:
    """La frase dei pari merito della classifica finale con una fase finale.

    Dopo i gironi lo spareggio SSR non si gioca (`tiebreakers_apply_to`):
    il podio lo dà il tabellone, ogni posto lo dà una finale per piazzamento
    (ADR-081). Col tabellone la catena ordina chi non ci arriva, senza la
    voce dello spareggio (`prima_dello_ssr`, come `ordine_dei_gironi`); con
    le finali non resta niente da ordinare. None senza fase finale, o se la
    gara è partita con un girone solo: allora vale la catena intera.
    """
    from ..classification.ordinamento import descrivi_catena, prima_dello_ssr
    from ..competition.fase_finale_service import fase_finale_della_gara
    from ..matchmaking.fase_finale import FaseFinale

    fase = fase_finale_della_gara(gara)
    if fase is FaseFinale.PIAZZAMENTO:
        return _(
            "Ogni posto lo assegna una finale per piazzamento: niente spareggio SSR."
        )
    if fase is FaseFinale.TABELLONE:
        resto = descrivi_catena(prima_dello_ssr(catena), sistema)
        return _(
            "Il podio lo decide il tabellone, senza spareggio SSR. Fra chi non "
            "ci arriva: %(catena)s",
            catena=resto[:1].lower() + resto[1:],
        )
    return None


def frase_della_catena(oggetto: Any, campo: str) -> Optional[str]:
    """La frase del regolamento per una catena di gara o di campionato.

    La catena è quella che vale davvero (gara → campionato → default), con il
    sistema di chi la legge. None per le catene di gara nel sistema POSITION,
    che non ne ha; la classifica generale a piazzamenti invece sì.
    """
    from ..classification import catene
    from ..classification.ordinamento import Livello, descrivi_catena
    from ..status_enum import ClassificationSystem

    livello = Livello(_CATENE[campo])
    if campo in ("catena_turno", "catena_gara"):
        sistema = catene.sistema_dichiarato(oggetto)
        if not catene.ordina_con_la_catena(sistema):
            return None
        catena = (
            catene.catena_di_turno(oggetto)
            if livello is Livello.TURNO
            else catene.catena_di_gara(oggetto)
        )
        if livello is Livello.GARA:
            fase = frase_della_fase_finale(oggetto, catena, sistema)
            if fase is not None:
                return fase
    elif livello is Livello.CAMPIONATO:
        # Anche a piazzamenti, tabelloni compresi: a pari punti decide la
        # catena (ADR-080, emendamento del 2026-10-11).
        from ..campionato.piazzamenti import e_a_piazzamenti

        sistema = (
            ClassificationSystem.POSITION
            if e_a_piazzamenti(oggetto)
            else ClassificationSystem.resolve(
                getattr(oggetto, "default_classification_system", None)
            )
        )
        catena = catene.catena_generale(oggetto, sistema)
    else:
        # Le catene proposte alle gare si leggono nel sistema delle gare: in
        # un campionato a piazzamenti quello delle serate (ADR-080).
        # Un campionato a piazzamenti che propone il tabellone non ha catene
        # da proporre (ADR-040), come prima.
        from ..campionato.piazzamenti import TIPI_A_TABELLONE, sistema_delle_gare

        if (
            getattr(oggetto, "campionato_type", None) in TIPI_A_TABELLONE
            and ClassificationSystem.resolve(
                getattr(oggetto, "default_classification_system", None)
            )
            == ClassificationSystem.POSITION
        ):
            return None
        sistema = ClassificationSystem.resolve(sistema_delle_gare(oggetto))
        catena = catene.catena_proposta(oggetto, livello)
    return descrivi_catena(catena, sistema, livello)


@dataclass
class GruppoDiTurni:
    dal: int
    al: int
    regole: Tuple[str, ...]
    cambiata: Optional[SettingsChange] = None


@dataclass
class Regolamento:
    gara: Any
    in_vigore: List[Impostazione] = field(default_factory=list)
    per_turno: List[GruppoDiTurni] = field(default_factory=list)
    storia: List[SettingsChange] = field(default_factory=list)
    link_regolamento: Optional[str] = None


def _ultima_modifica(storia: List[SettingsChange]) -> Dict[str, SettingsChange]:
    ultima: Dict[str, SettingsChange] = {}
    for voce in storia:  # dalla più recente
        for riga in voce.fields:
            ultima.setdefault(riga.field, voce)
    return ultima


def _ultima_fra(
    ultima: Dict[str, SettingsChange], campi: Iterable[str]
) -> Optional[SettingsChange]:
    """La più recente fra le modifiche di campi che si leggono insieme."""
    voci = [ultima[campo] for campo in campi if campo in ultima]
    return max(voci, key=lambda v: (v.created_at, v.id)) if voci else None


#: Le impostazioni che parlano solo con una frase: senza, la riga non c'è, e
#: chi non usa l'opzione vede la pagina di sempre.
_SOLO_IN_FRASE = frozenset({"max_groups", "double_ko_rounds", "separate_teammates"})

#: Il formato scritto sulla gara: tace quando nessun turno lo gioca.
_FORMATO_DELLA_GARA = ("discipline", "distance", "is_race_to")


def _ultima_della_riga(
    ultima: Dict[str, SettingsChange], campo: str
) -> Optional[SettingsChange]:
    """L'ultima modifica della riga, comprese le impostazioni che racconta."""
    return _ultima_fra(ultima, (campo, *SI_LEGGONO_CON.get(campo, ())))


def _ha_la_sua_riga(gara: Any, campo: str) -> bool:
    """Se per il formato di questa gara la riga dice qualcosa."""
    from ..matchmaking.configuration import (
        OddNumberPolicy,
        finalina_si_sceglie,
        primo_turno_si_sceglie,
    )

    if campo == "is_race_to":
        # A set lo dice già la frase della distanza.
        return not gara.is_multi_set
    if campo == "third_place_match":
        # Dopo i gironi la dice la frase della fase finale.
        return finalina_si_sceglie(gara.matchmaking_strategy, gara.double_ko_rounds)
    if campo == "first_round_policy":
        return primo_turno_si_sceglie(gara.matchmaking_strategy)
    if campo == "x_challenge_id":
        return gara.odd_number_policy == OddNumberPolicy.BYE_WITH_CHALLENGE.value
    if campo == "time_limit_minutes":
        # Senza limite di tempo la riga non c'è: chi non usa l'opzione vede la
        # pagina di sempre (ADR-077). Se un limite c'era, lo dice la storia.
        return gara.effective_time_limit_minutes is not None
    return True


def _frase_dei_gironi_a_doppio_ko(gara: Any) -> Optional[str]:
    """La fase a gironi del doppio KO (formula FISBB), o None senza gironi."""
    from ..matchmaking.bracket import group_size_for
    from ..matchmaking.configuration import MatchmakingStrategy

    if (
        gara.matchmaking_strategy != MatchmakingStrategy.DOUBLE_KNOCKOUT.value
        or not gara.double_ko_rounds
    ):
        return None
    return _(
        "Gironi a doppio KO fino a %(n)s giocatori: due imbattuti e due "
        "ripescati di ogni girone vanno a un tabellone a eliminazione diretta.",
        n=group_size_for(gara.double_ko_rounds),
    )


def _frase_dei_compagni(gara: Any) -> Optional[str]:
    """La separazione dei compagni nel sorteggio di un tabellone, o None.

    Nel girone all'italiana la dice la frase dei gironi, se sono più di uno.
    """
    from ..matchmaking.configuration import BRACKET_STRATEGIES

    if (
        not gara.separate_teammates
        or gara.matchmaking_strategy not in BRACKET_STRATEGIES
    ):
        return None
    return _(
        "Il sorteggio li allontana il più possibile; con squadre numerose un "
        "incontro può capitare lo stesso."
    )


def _frase_della_riga(gara: Any, campo: str) -> Optional[str]:
    """La frase intera con cui si legge un'impostazione, se ne ha una."""
    from ..competition.gironi_service import GironiService

    if campo == "max_groups":
        return GironiService.frase(gara)
    if campo == "double_ko_rounds":
        return _frase_dei_gironi_a_doppio_ko(gara)
    if campo == "separate_teammates":
        return _frase_dei_compagni(gara)
    if campo == "has_handicap" and gara.handicap_da_elo:
        return _(
            "sì, in triangoli: il vantaggio di partenza è quello che porta la "
            "partita più vicino al 50%%, secondo la forza dei due giocatori. La "
            "forza si calcola dalle partite già giocate, come l'Elo, ma ognuno "
            "parte dalla sua categoria: ogni livello vale %(punti)s punti. Il "
            "vantaggio conta nella differenza triangoli",
            punti=gara.effective_handicap_points_per_level,
        )
    if campo == "has_handicap" and gara.handicap_in_triangoli:
        return _(
            "sì, in triangoli: chi è di categoria inferiore parte in vantaggio di "
            "un triangolo per ogni livello di differenza, e il vantaggio conta "
            "nella differenza triangoli"
        )
    return None


def _in_vigore(
    gara: Any, storia: List[SettingsChange], *, senza_formato: bool = False
) -> List[Impostazione]:
    from ..competition.services import GaraService

    valori = GaraService._valori_per_la_storia(gara, list(CAMPI_IN_VIGORE))
    ultima = _ultima_modifica(storia)
    risultato = []
    for campo in CAMPI_IN_VIGORE:
        if senza_formato and campo in _FORMATO_DELLA_GARA:
            continue
        if not _ha_la_sua_riga(gara, campo):
            continue
        valore = serializza(valori.get(campo))
        if valore == "" and campo not in _CATENE:
            continue
        if campo in _CATENE:
            # La catena che vale, anche se la gara non ne ha una sua.
            frase = frase_della_catena(gara, campo)
            if frase is not None:
                risultato.append(
                    Impostazione(campo, valore, ultima.get(campo), frase=frase)
                )
            continue
        if gara.is_multi_set and campo == "distance":
            risultato.append(
                Impostazione(
                    campo,
                    valore,
                    _ultima_fra(ultima, ("is_race_to", campo, *SI_LEGGONO_CON[campo])),
                    frase=gara.distance_config.to_display_string(),
                )
            )
            continue
        frase = _frase_della_riga(gara, campo)
        if frase is None and campo in _SOLO_IN_FRASE:
            continue
        risultato.append(
            Impostazione(campo, valore, _ultima_della_riga(ultima, campo), frase=frase)
        )
        if campo == "classification_system":
            risultato.extend(_punti_in_vigore(gara, ultima))
    return risultato


def _punti_in_vigore(
    gara: Any, ultima: Dict[str, SettingsChange]
) -> List[Impostazione]:
    """La riga dei punti, solo nella classifica a punti (ADR-078).

    Una frase sola per i tre numeri, «3 punti la vittoria, 1 il pareggio, 0
    la sconfitta»; accanto, l'ultima modifica di uno dei tre.
    """
    from ..classification.punti import (
        descrivi_punti,
        punti_della_gara,
    )
    from ..status_enum import ClassificationSystem

    if (
        ClassificationSystem.resolve(getattr(gara, "classification_system", None))
        is not ClassificationSystem.POINTS
    ):
        return []
    punti = punti_della_gara(gara)
    return [
        Impostazione(
            "punti_in_classifica",
            serializza(list(punti.come_tupla())),
            _ultima_della_riga(ultima, "punti_in_classifica"),
            frase=descrivi_punti(punti),
        )
    ]


def _regole_del_turno(gara: Any, numero: int) -> Tuple[str, ...]:
    """Disciplina, triangoli, «al N», chi apre, chi spacca, minuti, pari
    merito, set.

    I minuti sono "0" senza limite di tempo (ADR-077); i pari merito sono la
    catena di turno in vigore a quel turno (ADR-078). I set sono la frase
    intera della distanza, vuota se il turno si gioca a set unico.
    """
    from ..competition.round_creation import resolve_round_overrides
    from ..match.models import Match
    from ..match.tempo import limite_del_turno

    partita = (
        Match.query.filter_by(gara_id=gara.id, round_number=numero, is_bye=False)
        .order_by(Match.id)
        .first()
    )
    if partita is not None:
        distanza = partita.distance_config
        return (
            serializza(partita.get_effective_discipline()),
            serializza(distanza.racks),
            serializza(distanza.is_race_to_racks),
            serializza(partita.effective_start_rule),
            serializza(partita.effective_break_rule),
            serializza(partita.time_limit_minutes or 0),
            _catena_del_turno(gara, numero),
            _frase_dei_set(distanza),
        )
    turno = resolve_round_overrides(gara, numero)
    a_set = bool(turno["round_is_multi_set"])
    distanza = Distance(
        racks=turno["round_distance"],
        is_race_to_racks=turno["round_is_race_to"],
        is_multi_set=a_set,
        sets=(turno["round_match_distance"] or 1) if a_set else 1,
        is_race_to_sets=turno["round_is_race_to_sets"],
    )
    return (
        serializza(turno["round_discipline"] or gara.discipline),
        serializza(distanza.racks),
        serializza(distanza.is_race_to_racks),
        serializza(gara.effective_start_rule),
        serializza(gara.effective_break_rule),
        serializza(limite_del_turno(gara, numero) or 0),
        _catena_del_turno(gara, numero),
        _frase_dei_set(distanza),
    )


def _frase_dei_set(distanza: Distance) -> str:
    return distanza.to_display_string() if distanza.is_multi_set else ""


def _catena_del_turno(gara: Any, numero: int) -> str:
    """Le voci della catena di turno in vigore a quel turno (ADR-078).

    Vuoto nel sistema POSITION, che non ha catena.
    """
    from ..classification import catene
    from ..classification.ordinamento import testo_della_catena

    if not catene.ordina_con_la_catena(catene.sistema_dichiarato(gara)):
        return ""
    return testo_della_catena(catene.catena_di_turno(gara, numero))


def _per_turno(gara: Any, storia: List[SettingsChange]) -> List[GruppoDiTurni]:
    turni = gara.rounds_count or 0
    if turni < 2:
        return []
    gruppi: List[GruppoDiTurni] = []
    for numero in range(1, turni + 1):
        regole = _regole_del_turno(gara, numero)
        if gruppi and gruppi[-1].regole == regole:
            gruppi[-1].al = numero
        else:
            gruppi.append(GruppoDiTurni(dal=numero, al=numero, regole=regole))
    if len(gruppi) < 2:
        return []
    # Il cambio che ha fatto partire un gruppo: una voce «dal turno N», o un
    # cambio sulle regole di quel turno.
    for gruppo in gruppi[1:]:
        for voce in storia:
            dal_turno = voce.from_round == gruppo.dal
            del_turno = any(
                r.field.startswith(f"turno_{gruppo.dal}.") for r in voce.fields
            )
            if dal_turno or del_turno:
                gruppo.cambiata = voce
                break
    return gruppi


def regolamento(gara: Any) -> Regolamento:
    storia = StoriaModificheService.voci_della_gara(gara.id)
    per_turno = _per_turno(gara, storia)
    # Con le regole turno per turno in pagina, il formato della gara che
    # nessun turno gioca confonderebbe e basta (gara 50, 08/10/2026).
    senza_formato = bool(per_turno) and not gara.formato_della_gara_in_uso
    return Regolamento(
        gara=gara,
        in_vigore=_in_vigore(gara, storia, senza_formato=senza_formato),
        per_turno=per_turno,
        storia=storia,
        link_regolamento=gara.effective_rules_url,
    )


#: I valori del campionato: quelli che propone alle sue gare (ADR-075).
CAMPI_DEL_CAMPIONATO: Tuple[str, ...] = (
    "campionato_type",
    "default_classification_system",
    "default_gara_classification_system",
    "planned_gare_count",
    "default_venue_id",
    "default_entry_fee",
    "default_rounds_count",
    "default_odd_policy",
    "default_first_round_policy",
    "default_anti_rematch",
    "default_start_rule",
    "default_break_rule",
    "has_handicap",
    "default_time_limit_minutes",
    "default_max_groups",
    "default_group_seeding",
    "default_final_phase_mode",
    "default_qualifiers_per_group",
    "default_third_place_match",
    "default_final_phase_time_limit_minutes",
    "default_final_phase_distance",
    "default_final_time_limit_minutes",
    "default_final_distance",
    "default_catena_turno",
    "default_catena_gara",
    "catena_generale",
    "position_points",
)

#: Chi si qualifica ai playoff e come si gioca la finale.
CAMPI_DEI_PLAYOFF: Tuple[str, ...] = (
    "positions_from",
    "positions_to",
    "max_participants",
    "min_garas_played",
    "scheduled_date",
    "location",
    "discipline",
    "distance",
    "rounds_count",
    "strategy_type",
    "odd_number_policy",
    "final_ranking_mode",
    "playoff_weight",
)


@dataclass
class PlayoffDelRegolamento:
    config: Any
    impostazioni: List[Impostazione] = field(default_factory=list)


@dataclass
class RegolamentoCampionato:
    campionato: Any
    in_vigore: List[Impostazione] = field(default_factory=list)
    gare: List[Any] = field(default_factory=list)
    playoff: List[PlayoffDelRegolamento] = field(default_factory=list)
    storia: List[SettingsChange] = field(default_factory=list)
    link_regolamento: Optional[str] = None


#: La fase finale proposta dal campionato, dal modo agli altri tre.
_FASE_FINALE_PROPOSTA: Tuple[str, ...] = (
    "default_final_phase_mode",
    "default_qualifiers_per_group",
    "default_third_place_match",
    "default_final_phase_time_limit_minutes",
    "default_final_phase_distance",
    "default_final_time_limit_minutes",
    "default_final_distance",
)

#: I campi della fase finale proposta in cui vuoto vuol dire «come prima» (i
#: gironi, o la fase finale): si dicono anche vuoti.
_VUOTO_SI_DICE = frozenset(_FASE_FINALE_PROPOSTA[3:])


def _impostazioni(
    oggetto: Any, campi: Tuple[str, ...], storia: List[SettingsChange]
) -> List[Impostazione]:
    ultima = _ultima_modifica(storia)
    risultato = []
    for campo in campi:
        valore = serializza(getattr(oggetto, campo, None))
        if campo in _CATENE and hasattr(oggetto, "default_classification_system"):
            frase = frase_della_catena(oggetto, campo)
            if frase is not None:
                risultato.append(
                    Impostazione(campo, valore, ultima.get(campo), frase=frase)
                )
            continue
        # Il sistema delle serate vale solo a piazzamenti (ADR-080).
        if campo == "default_gara_classification_system":
            from ..campionato.piazzamenti import e_a_piazzamenti

            if not e_a_piazzamenti(oggetto):
                continue
        # I gironi proposti (ADR-076): tacciono col girone unico, come il
        # limite di tempo senza limite. Chi non usa l'opzione non la vede.
        if (
            campo in ("default_max_groups", "default_group_seeding")
            or campo in _FASE_FINALE_PROPOSTA
        ) and (getattr(oggetto, "default_max_groups", 1) or 1) <= 1:
            continue
        # La fase finale proposta (ADR-081): senza tabellone tacciono anche
        # qualificati, finalina e limite.
        # Con le finali per piazzamento ci giocano tutti e ogni posto ha la
        # sua finale: tacciono qualificati e finalina, le regole si dicono.
        if campo in _FASE_FINALE_PROPOSTA[1:]:
            from ..matchmaking.fase_finale import FaseFinale

            fase = FaseFinale.resolve(
                getattr(oggetto, "default_final_phase_mode", None)
            )
            if fase is FaseFinale.NESSUNA or (
                fase is FaseFinale.PIAZZAMENTO and campo in _FASE_FINALE_PROPOSTA[1:3]
            ):
                continue
        if campo in _VUOTO_SI_DICE and valore == "":
            # «Come i gironi» si dice: vuoto non è un valore mancante.
            risultato.append(Impostazione(campo, valore, ultima.get(campo)))
            continue
        if valore != "":
            risultato.append(Impostazione(campo, valore, ultima.get(campo)))
    return risultato


def regolamento_campionato(campionato: Any) -> RegolamentoCampionato:
    """Il regolamento di un campionato: i valori che propone, le gare, i playoff.

    Le regole di ogni gara stanno nella sua pagina: qui ci sono i valori
    proposti dal campionato, il peso di ogni gara, i criteri dei playoff e la
    storia del campionato e dei playoff insieme.
    """
    from ..playoff.models import PlayoffConfiguration

    storia_campionato = StoriaModificheService.voci_del_campionato(campionato.id)
    configurazioni = (
        PlayoffConfiguration.query.filter_by(
            campionato_id=campionato.id, is_active=True
        )
        .order_by(PlayoffConfiguration.positions_from, PlayoffConfiguration.id)
        .all()
    )
    tutte = PlayoffConfiguration.query.filter_by(campionato_id=campionato.id).all()
    storia_playoff = StoriaModificheService.voci_dei_playoff([c.id for c in tutte])
    playoff = []
    for config in configurazioni:
        sue = [v for v in storia_playoff if v.playoff_config_id == config.id]
        playoff.append(
            PlayoffDelRegolamento(
                config=config,
                impostazioni=_impostazioni(config, CAMPI_DEI_PLAYOFF, sue),
            )
        )
    storia = sorted(
        storia_campionato + storia_playoff,
        key=lambda v: (v.created_at, v.id),
        reverse=True,
    )
    return RegolamentoCampionato(
        campionato=campionato,
        in_vigore=_impostazioni(campionato, CAMPI_DEL_CAMPIONATO, storia_campionato),
        gare=sorted(
            (g for g in campionato.gare if not g.is_deleted),
            key=lambda g: g.number or 0,
        ),
        playoff=playoff,
        storia=storia,
        link_regolamento=campionato.rules_url or None,
    )


__all__ = [
    "Regolamento",
    "RegolamentoCampionato",
    "regolamento",
    "regolamento_campionato",
    "frase_della_catena",
    "CAMPI_IN_VIGORE",
    "CAMPI_DEL_CAMPIONATO",
    "CAMPI_DEI_PLAYOFF",
]
