"""Come la storia si legge: nomi dei campi e valori, nella lingua di chi legge.

La storia salva valori grezzi (`lag`, `true`, `2026-10-10`); qui si
trasformano in parole. Tutto passa da `lazy_gettext`/`gettext` al momento della
lettura (ADR-062): chi legge in inglese vede l'inglese, anche se il direttore
che ha modificato parlava italiano.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Dict

from flask_babel import gettext as _
from flask_babel import lazy_gettext as _l

#: Il nome di ogni campo come lo vede chi legge. Un campo senza etichetta si
#: mostra col suo nome tecnico: meglio un nome brutto che una riga sparita.
ETICHETTE: Dict[str, object] = {
    "name": _l("Nome"),
    "location": _l("Sala"),
    "billiard_hall_id": _l("Sala"),
    "date": _l("Data"),
    "time": _l("Ora"),
    "available_tables": _l("Tavoli"),
    "description": _l("Descrizione"),
    # La scheda di una sala (ADR-102).
    "address": _l("Indirizzo"),
    "city": _l("Città"),
    "postal_code": _l("CAP"),
    "country": _l("Paese"),
    "phone": _l("Telefono"),
    "email": _l("Email"),
    "website": _l("Sito Web"),
    "number_of_tables": _l("Numero Tavoli"),
    "hourly_rate": _l("Tariffa Oraria"),
    "latitude": _l("Latitudine"),
    "longitude": _l("Longitudine"),
    "verified": _l("Verificata"),
    "table_types": _l("Tipi di Tavoli"),
    "servizi": _l("Servizi"),
    "numeri_tavoli": _l("Numerazione dei tavoli"),
    "orari": _l("Orari"),
    "gestore": _l("Gestore"),
    "sala_unita": _l("Il doppione si chiamava"),
    "rounds_count": _l("Numero di turni"),
    "min_participants": _l("Minimo iscritti"),
    "max_participants": _l("Capienza"),
    "entry_fee": _l("Quota d'iscrizione"),
    "listino": _l("Listino quote"),
    "discipline": _l("Disciplina"),
    "distance": _l("Distanza"),
    "is_race_to": _l("Si vince al numero di triangoli"),
    "withdraw_policy": _l("Chi si ritira"),
    "is_multi_set": _l("Partita a set"),
    "match_distance": _l("Set per vincere"),
    "is_race_to_sets": _l("Si vince al numero di set"),
    "has_handicap": _l("Handicap"),
    "handicap_type": _l("Tipo di handicap"),
    "handicap_points_per_level": _l("Punti di Elo per livello di categoria"),
    # Il vantaggio di una partita, corretto da chi dirige (ADR-131).
    "vantaggio": _l("Vantaggio di partenza"),
    "time_limit_minutes": _l("Limite di tempo per partita"),
    "start_rule": _l("Chi apre"),
    "break_rule": _l("Chi spacca"),
    "matchmaking_strategy": _l("Strategia di abbinamento"),
    "anti_rematch_enabled": _l("Anti-reincontro"),
    "odd_number_policy": _l("Numero dispari di giocatori"),
    "first_round_policy": _l("Primo turno"),
    "classification_system": _l("Sistema di classifica"),
    # La classifica a punti (ADR-078, emendamento).
    "punti_in_classifica": _l("Punti in classifica"),
    "points_win": _l("Punti per la vittoria"),
    "points_draw": _l("Punti per il pareggio"),
    "points_loss": _l("Punti per la sconfitta"),
    "default_points_win": _l("Punti per la vittoria, proposti"),
    "default_points_draw": _l("Punti per il pareggio, proposti"),
    "default_points_loss": _l("Punti per la sconfitta, proposti"),
    "separate_teammates": _l("Separare i compagni di squadra"),
    "third_place_match": _l("Finalina"),
    "seeding_rating": _l("Criterio del sorteggio"),
    "double_ko_rounds": _l("Fase a gironi"),
    # Il girone all'italiana a più gironi (ADR-076).
    "max_groups": _l("Gironi"),
    "group_seeding": _l("Composizione dei gironi"),
    "default_max_groups": _l("Gironi proposti"),
    "default_group_seeding": _l("Composizione dei gironi proposta"),
    # La fase finale dopo i gironi (ADR-081).
    "final_phase_mode": _l("Fase finale"),
    "qualifiers_per_group": _l("Qualificati per girone"),
    "final_phase_time_limit_minutes": _l("Limite di tempo della fase finale"),
    "final_phase_distance": _l("Distanza della fase finale"),
    "final_time_limit_minutes": _l("Limite di tempo della finale"),
    "final_distance": _l("Distanza della finale"),
    "default_final_phase_mode": _l("Fase finale proposta"),
    "default_qualifiers_per_group": _l("Qualificati per girone, proposti"),
    "default_third_place_match": _l("Finalina proposta"),
    "default_final_phase_time_limit_minutes": _l(
        "Limite di tempo della fase finale, proposto"
    ),
    "default_final_phase_distance": _l("Distanza della fase finale, proposta"),
    "default_final_time_limit_minutes": _l("Limite di tempo della finale, proposto"),
    "default_final_distance": _l("Distanza della finale, proposta"),
    "weight": _l("Peso nel campionato"),
    "x_challenge_id": _l("Esercizio al posto della X"),
    # Le catene degli spareggi (ADR-078).
    "catena_turno": _l("Pari merito nella classifica di turno"),
    "catena_gara": _l("Pari merito nella classifica di gara"),
    "default_catena_turno": _l("Pari merito di turno, proposti"),
    "default_catena_gara": _l("Pari merito di gara, proposti"),
    "catena_generale": _l("Pari merito nella classifica generale"),
    # Le colonne dello spareggio di prima: restano nelle voci già scritte.
    "tiebreaker_enabled": _l("Spareggio"),
    "tiebreaker_until_position": _l("Spareggio fino al posto"),
    # I valori del campionato (quelli proposti alle gare).
    "campionato_type": _l("Tipo di campionato"),
    "planned_gare_count": _l("Gare previste"),
    "challenge_mode": _l("Modalità esercizi"),
    "default_classification_system": _l("Sistema di classifica"),
    "default_gara_classification_system": _l("Classifica di ogni gara, proposta"),
    "default_venue_id": _l("Sala proposta"),
    "default_entry_fee": _l("Quota proposta"),
    "default_rounds_count": _l("Turni proposti"),
    "default_odd_policy": _l("Dispari proposti"),
    "default_first_round_policy": _l("Primo abbinamento proposto"),
    "default_anti_rematch": _l("Anti-reincontro proposto"),
    "default_start_rule": _l("Chi apre, proposto"),
    "default_break_rule": _l("Chi spacca, proposto"),
    "default_time_limit_minutes": _l("Limite di tempo proposto"),
    "position_points": _l("Punti per posizione"),
    # La configurazione dei playoff.
    "positions_from": _l("Dalla posizione"),
    "positions_to": _l("Alla posizione"),
    "min_garas_played": _l("Gare giocate, almeno"),
    "strategy_type": _l("Strategia di abbinamento"),
    "scheduled_date": _l("Data dei playoff"),
    "response_deadline": _l("Scadenza degli inviti"),
    "final_ranking_mode": _l("Classifica finale"),
    "playoff_weight": _l("Peso della finale"),
    "is_active": _l("Attiva"),
    # Gli strumenti a mano dei playoff.
    "giocatore": _l("Giocatore"),
    "risposta": _l("Risposta"),
    # La proposta di inviti dopo una correzione della classifica.
    "inviti_ritirati": _l("Inviti ritirati"),
    "inviti_nuovi": _l("Inviti nuovi"),
    # Gli atti che portano via dei risultati (ADR-103).
    "turno_annullato": _l("Turno"),
    "spareggio": _l("Punteggi dello spareggio"),
}

#: I valori del campionato si leggono come il campo della gara che propongono.
_COME_CAMPO_DELLA_GARA = {
    "default_classification_system": "classification_system",
    "default_gara_classification_system": "classification_system",
    "default_entry_fee": "entry_fee",
    "default_odd_policy": "odd_number_policy",
    "default_first_round_policy": "first_round_policy",
    "default_anti_rematch": "anti_rematch_enabled",
    "default_start_rule": "start_rule",
    "default_break_rule": "break_rule",
    "default_time_limit_minutes": "time_limit_minutes",
    "default_catena_turno": "catena_turno",
    "default_catena_gara": "catena_gara",
    "default_points_win": "points_win",
    "default_points_draw": "points_draw",
    "default_points_loss": "points_loss",
    "default_max_groups": "max_groups",
    "default_group_seeding": "group_seeding",
    "default_final_phase_mode": "final_phase_mode",
    "default_qualifiers_per_group": "qualifiers_per_group",
    "default_third_place_match": "third_place_match",
    "default_final_phase_time_limit_minutes": "final_phase_time_limit_minutes",
    "default_final_phase_distance": "final_phase_distance",
    "default_final_time_limit_minutes": "final_time_limit_minutes",
    "default_final_distance": "final_distance",
    "campionato_type": "matchmaking_strategy",
    "strategy_type": "matchmaking_strategy",
}


def etichetta(campo: str) -> str:
    # Le regole di un singolo turno arrivano come `turno_3.distance`.
    if campo.startswith("turno_") and "." in campo:
        turno, interno = campo.split(".", 1)
        numero = turno.split("_", 1)[1]
        return _("Turno %(n)s", n=numero) + " · " + etichetta(interno)
    return str(ETICHETTE.get(campo, campo))


def _valori_noti() -> Dict[str, Dict[str, object]]:
    return {
        "matchmaking_strategy": {
            "amalfi": _l("Amalfi"),
            "random": _l("Casuale"),
            "round_robin": _l("Girone all'italiana"),
            "direct_elimination": _l("Eliminazione diretta"),
            "double_knockout": _l("Doppio KO"),
        },
        "odd_number_policy": {
            "no": _l("Lista d'attesa"),
            "bye": _l("X"),
            "bye_with_challenge": _l("X con esercizio"),
            "trio": _l("Trio"),
        },
        "first_round_policy": {
            "random": _l("Casuale"),
            "rating": _l("Basato su rating"),
            "classification": _l("Basato sulla classifica del campionato"),
        },
        "classification_system": {
            "WINS": _l("Vittorie"),
            "RACK": _l("Triangoli"),
            "RACKS": _l("Triangoli"),
            "POSITION": _l("Punti per posizione"),
            "POINTS": _l("Punti"),
        },
        "final_ranking_mode": {
            "campionato_plus_playoff": _l("Campionato + gara di playoff"),
            "playoff_only": _l("Solo i playoff"),
        },
        "risposta": {
            "accettato": _l("ha accettato"),
            "rifiutato": _l("ha rifiutato"),
        },
        "handicap_type": {
            "al_tavolo": _l("concordato al tavolo"),
            "triangoli": _l("in triangoli, per categoria"),
            "triangoli_elo": _l("in triangoli, per Elo"),
        },
        "group_seeding": {
            "sorteggio": _l("a sorteggio"),
            "elo": _l("per ELO"),
            "categoria": _l("per categoria"),
        },
        "final_phase_mode": {
            "nessuna": _l("nessuna"),
            "tabellone": _l("tabellone fra i primi di ogni girone"),
            "piazzamento": _l("finali per piazzamento"),
        },
        "withdraw_policy": {
            "Forfeit": _l("Perde a tavolino le partite restanti"),
            "Exclude": _l("Esce dalla gara"),
        },
    }


def valore(campo: str, grezzo: str | None) -> str:
    """Il valore salvato, in parole."""
    if campo.startswith("turno_") and "." in campo:
        interno = campo.split(".", 1)[1]
        if grezzo is None or grezzo == "":
            return _("come la gara")
        return valore(interno, grezzo)
    if campo in ("default_catena_turno", "default_catena_gara") and not grezzo:
        # Il campionato non eredita da nessuno: senza catena vale quella
        # dell'app.
        return _("come l'app")
    campo = _COME_CAMPO_DELLA_GARA.get(campo, campo)
    if campo in ("default_venue_id", "billiard_hall_id") and grezzo:
        from models.base import db
        from models.location.models import BilliardHall

        sala = db.session.get(BilliardHall, int(grezzo))
        return sala.name if sala else grezzo
    if campo == "x_challenge_id" and grezzo:
        from models.base import db
        from models.challenge.models import Challenge

        esercizio = db.session.get(Challenge, int(grezzo))
        return esercizio.get_display_name() if esercizio else grezzo
    if campo == "gestore" and not grezzo:
        return _("nessuno")
    if campo == "handicap_points_per_level" and not grezzo:
        from models.rating.forza import PUNTI_PER_LIVELLO

        grezzo = str(PUNTI_PER_LIVELLO)
    if campo in ("spareggio", "vantaggio") and grezzo:
        punteggi = (voce.split(":") for voce in grezzo.split(","))
        return " · ".join(f"{valore('giocatore', chi)} {p}" for chi, p in punteggi)
    if campo in ("giocatore", "gestore") and grezzo:
        from models.base import db
        from models.user.models import User

        utente = db.session.get(User, int(grezzo))
        return utente.username if utente else grezzo
    if campo == "final_phase_time_limit_minutes":
        # Tre stati (ADR-081): vuoto vuol dire «come i gironi».
        if grezzo is None or grezzo == "":
            return _("come i gironi")
        campo = "time_limit_minutes"
    if campo == "final_time_limit_minutes":
        # Tre stati: vuoto vuol dire «come la fase finale».
        if grezzo is None or grezzo == "":
            return _("come la fase finale")
        campo = "time_limit_minutes"
    if campo in ("final_phase_distance", "final_distance"):
        # Vuoto: come i gironi, o come la fase finale.
        if grezzo is None or grezzo == "":
            return (
                _("come i gironi")
                if campo == "final_phase_distance"
                else _("come la fase finale")
            )
        return _("al %(n)s", n=grezzo)
    if campo == "double_ko_rounds":
        # Il direttore sceglie la taglia del girone, non i turni.
        if not grezzo:
            return _("Nessuna — un tabellone solo")
        from models.matchmaking.bracket import group_size_for

        return _("gironi da %(n)s", n=group_size_for(int(grezzo)))
    if grezzo is None or grezzo == "":
        if campo in (
            "start_rule",
            "break_rule",
            "has_handicap",
            "time_limit_minutes",
            "catena_turno",
            "catena_gara",
            "points_win",
            "points_draw",
            "points_loss",
        ):
            return _("come il campionato")
        if campo in ("catena_generale", "position_points"):
            return _("come l'app")
        return "—"
    if campo in ("catena_turno", "catena_gara", "catena_generale"):
        from models.classification.ordinamento import catena_dal_testo, elenca_catena

        catena = catena_dal_testo(grezzo)
        return elenca_catena(catena) if catena is not None else grezzo
    if campo == "position_points":
        from models.classification.position_points import (
            describe_table,
            parse_points_table,
        )

        tabella = parse_points_table(grezzo)
        return describe_table(tabella) if tabella else grezzo
    if campo == "listino":
        from models.categoria.listino import in_parole

        return in_parole(grezzo)
    if campo == "max_groups":
        try:
            tetto = int(grezzo)
        except ValueError:
            return grezzo
        if tetto <= 1:
            return _("girone unico")
        return _("fino a %(n)s", n=tetto)
    if campo == "time_limit_minutes":
        try:
            minuti = int(grezzo)
        except ValueError:
            return grezzo
        if minuti <= 0:
            return _("senza limite")
        return _("%(n)s minuti", n=minuti)
    if grezzo in ("true", "false"):
        return _("sì") if grezzo == "true" else _("no")
    if campo == "discipline":
        from models.status_enum import Discipline

        membro = Discipline.normalize(grezzo)
        return membro.display_name if membro else grezzo
    if campo in ("start_rule", "break_rule"):
        from models.match.break_rules import BreakRule, StartRule

        enum_cls = StartRule if campo == "start_rule" else BreakRule
        membro = enum_cls.normalize(grezzo)
        return membro.display_name if membro else grezzo
    if campo in ("scheduled_date", "response_deadline"):
        from utils.local_time import resolve_timezone, to_local_naive

        try:
            momento = datetime.fromisoformat(grezzo)
        except ValueError:
            return grezzo
        # Salvato in UTC come ogni orario: si legge nel fuso di chi legge.
        return to_local_naive(momento, resolve_timezone()).strftime("%d/%m/%Y %H:%M")
    if campo == "date":
        try:
            giorno = date.fromisoformat(grezzo)
        except ValueError:
            return grezzo
        return giorno.strftime("%d/%m/%Y")
    noti = _valori_noti().get(campo, {})
    if grezzo in noti:
        return str(noti[grezzo])
    if campo == "entry_fee":
        from models.categoria.listino import importo_quota

        try:
            return importo_quota(float(grezzo))
        except ValueError:
            return f"{grezzo} €"
    if campo in ("weight", "playoff_weight"):
        return f"×{grezzo}"
    return grezzo
