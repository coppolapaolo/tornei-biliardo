"""
Module: models/player/history_service.py
Purpose: Service for querying player match/gara/campionato history with filters
"""

from dataclasses import dataclass
from typing import Optional, List, Tuple, Any, Dict

from flask_sqlalchemy.pagination import Pagination
from sqlalchemy import or_, func, select
from sqlalchemy.orm import joinedload

from models.base import db
from models.certificazione import VISTA_PREDEFINITA, Vista
from models.match.models import Match
from models.competition.models import Gara, Inscription
from models.campionato.models import Campionato
from models.partite.conteggio import MatchStats, statistiche
from models.partite.filtri import HistoryFilters
from models.partite.lettura import avversari_di, partite_di, sale_delle_sfide_di
from models.partite.voce import MatchEntry
from models.user.models import User
from models.status_enum import GaraStatus, Discipline


class ListPagination:
    """La paginazione di una lista già in memoria.

    Espone gli stessi attributi della ``Pagination`` di Flask-SQLAlchemy —
    ``items``, ``page``, ``pages``, ``total``, ``has_prev``/``has_next``,
    ``prev_num``/``next_num``, ``iter_pages()`` — così il componente di
    paginazione dello storico funziona senza sapere che sotto non c'è una
    query. Reimplementarne uno apposta avrebbe voluto dire due paginazioni da
    tenere allineate.
    """

    def __init__(self, items: List[Any], page: int = 1, per_page: int = 20):
        self.total = len(items)
        self.per_page = max(1, per_page)
        self.pages = max(1, (self.total + self.per_page - 1) // self.per_page)
        self.page = min(max(1, page), self.pages)
        inizio = (self.page - 1) * self.per_page
        self.items = items[inizio : inizio + self.per_page]

    @property
    def has_prev(self) -> bool:
        return self.page > 1

    @property
    def has_next(self) -> bool:
        return self.page < self.pages

    @property
    def prev_num(self) -> int:
        return self.page - 1

    @property
    def next_num(self) -> int:
        return self.page + 1

    def iter_pages(
        self,
        left_edge: int = 1,
        left_current: int = 2,
        right_current: int = 2,
        right_edge: int = 1,
    ):
        """Stessa semantica di Flask-SQLAlchemy: ``None`` dove va il «…»."""
        ultimo = 0
        for numero in range(1, self.pages + 1):
            vicino = (
                numero <= left_edge
                or (
                    numero > self.page - left_current - 1
                    and numero < self.page + right_current
                )
                or numero > self.pages - right_edge
            )
            if not vicino:
                continue
            if ultimo + 1 != numero:
                yield None
            yield numero
            ultimo = numero


@dataclass
class GaraStats:
    """Aggregated statistics for filtered gara history."""

    total_gare: int
    first_places: int  # Times finished 1st
    podiums: int  # Times finished 1st, 2nd, or 3rd
    total_matches_played: int


class PlayerHistoryService:
    """Service for querying player match/gara/campionato history with filters."""

    # =========================================================================
    # PARTITE (torneo + sfide individuali)
    # =========================================================================

    @staticmethod
    def get_unified_match_history(
        user_id: int,
        filters: HistoryFilters,
        page: int = 1,
        per_page: int = 20,
        vista: Vista = VISTA_PREDEFINITA,
    ) -> Tuple["ListPagination", MatchStats]:
        """Lo storico delle partite, da qualunque parte siano nate.

        ``vista`` dice quanto certificate devono essere (ADR-083): *Tornei*,
        *Confermate* — tornei e sfide chiuse, ed è quella predefinita — o
        *Tutte*, che aggiunge le sfide firmate da uno solo.

        Quali partite, e in che forma, lo decide `partite_di`; qui si
        contano e si dividono in pagine.
        """
        voci = partite_di(user_id, filters, vista)
        return ListPagination(voci, page=page, per_page=per_page), statistiche(voci)

    @staticmethod
    def filter_visible_entries(
        user_id: int,
        viewer_id: Optional[int],
        entries: List["MatchEntry"],
        is_admin: bool = False,
    ) -> List["MatchEntry"]:
        """Le voci che il visitatore può vedere sul profilo di qualcun altro.

        Calco di ``PlayerVisibilityService.filter_visible_inscriptions``, ma sulle voci
        unificate. **Gli id nascosti riguardano le partite di gara**: una sfida
        individuale non si può ancora nascondere, e gli id delle due tabelle si
        sovrappongono — filtrare senza guardare la provenienza nasconderebbe una
        sfida a caso, quella con lo stesso numero di una partita nascosta.
        """
        if is_admin or (viewer_id is not None and viewer_id == user_id):
            return list(entries)

        from models.player.visibility_service import PlayerVisibilityService

        nascosti = PlayerVisibilityService.get_hidden_ids(user_id)
        partite_nascoste = nascosti["matches"]
        campionati_nascosti = nascosti["campionati"]

        visibili: List[MatchEntry] = []
        for voce in entries:
            if voce.source == "tournament":
                if voce.match_id in partite_nascoste:
                    continue
                if (
                    voce.campionato_id is not None
                    and voce.campionato_id in campionati_nascosti
                ):
                    continue
            visibili.append(voce)
        return visibili

    # =========================================================================
    # DISEGNI (torta e andamento)
    # =========================================================================

    #: Colore e nome di ogni provenienza. Uno solo: se la legenda e la
    #: pastiglia si scrivessero in due posti, divergerebbero al primo ritocco.
    CONTEXT_STYLE = {
        "campionato": ("accent", "Campionato"),
        "gara": ("ok", "Gara"),
        "individuale": ("muted", "Individuali"),
    }

    @staticmethod
    def context_donut(stats: MatchStats) -> Optional[Dict[str, Any]]:
        """La torta delle partite filtrate, per provenienza.

        ``None`` quando non c'è niente da disegnare: una torta vuota è un
        cerchio grigio che sembra un errore di caricamento.
        """
        fette = [
            {
                "label": etichetta,
                "count": stats.by_context.get(chiave, 0),
                "color_role": colore,
            }
            for chiave, (colore, etichetta) in (
                PlayerHistoryService.CONTEXT_STYLE.items()
            )
            if stats.by_context.get(chiave, 0) > 0
        ]
        if not fette:
            return None
        return PlayerHistoryService._donut(fette, str(stats.total_matches))

    @staticmethod
    def _donut(slices: List[Dict[str, Any]], center: str) -> Dict[str, Any]:
        """Gli stop cumulati del `conic-gradient`.

        Stessa forma e stessa palette del riquadro di feedback della dashboard
        (``models/dashboard/activity_feedback.py``): due torte nella stessa app
        non devono sembrare di due app diverse.
        """
        totale = sum(s["count"] for s in slices) or 1
        palette = {
            "ok": "var(--c7-ok)",
            "muted": "#C9CFCE",
            "err": "var(--c7-err)",
            "accent": "var(--c7-accent)",
        }
        stop = []
        corrente = 0.0
        for fetta in slices:
            inizio = corrente
            corrente += fetta["count"] / totale * 100
            stop.append(f"{palette[fetta['color_role']]} {inizio:.4g}% {corrente:.4g}%")
        return {
            "slices": slices,
            "center": center,
            "gradient": "conic-gradient(" + ", ".join(stop) + ")",
        }

    @staticmethod
    def trend_chart(punti: List[Dict[str, Any]], max_score: Optional[int] = None):
        """L'andamento come spezzata, in coordinate già pronte per l'SVG.

        Il viewBox è 0..100 in larghezza e 0..40 in altezza, e la Y è
        rovesciata perché nell'SVG cresce verso il basso: un punteggio alto
        deve stare in alto.

        Il fondoscala è il massimo dell'esercizio quando c'è, altrimenti il
        miglior punteggio del periodo. Non è un dettaglio: senza tetto
        dichiarato, una serie 3-4-5 e una 30-40-50 disegnerebbero la stessa
        identica linea, e il grafico direbbe che sono andate uguale.

        ``None`` sotto i due punti: una spezzata di un punto solo non è un
        andamento, è un punto.
        """
        if len(punti) < 2:
            return None

        valori = [p["score"] for p in punti]
        fondo = max_score or max(valori) or 1
        passo = 100 / (len(valori) - 1)

        def _y(valore: int) -> float:
            quota = min(max(valore / fondo, 0), 1)
            return round(40 - quota * 36 - 2, 2)

        coordinate = [
            (round(indice * passo, 2), _y(valore))
            for indice, valore in enumerate(valori)
        ]
        # I punti si disegnano in **HTML**, non nell'SVG: il viewBox è stirato
        # (`preserveAspectRatio="none"`) perché la spezzata deve riempire la
        # larghezza, e lo stiramento deforma anche la geometria — un
        # `<circle>` diventa un'ellisse schiacciata. `vector-effect` salva lo
        # spessore del tratto, non la forma. Le percentuali qui sotto servono a
        # posizionarli sopra il disegno, dove restano tondi.
        return {
            "polyline": " ".join(f"{x},{y}" for x, y in coordinate),
            "points": [
                {
                    "x": x,
                    "y": y,
                    "x_pct": x,
                    "y_pct": round(y / 40 * 100, 2),
                    "score": valore,
                }
                for (x, y), valore in zip(coordinate, valori)
            ],
            "max": fondo,
            "best": max(valori),
            "first": valori[0],
            "last": valori[-1],
            "delta": valori[-1] - valori[0],
        }

    # =========================================================================
    # ESERCIZI
    # =========================================================================

    @staticmethod
    def get_drill_history(
        user_id: int,
        filters: HistoryFilters,
        page: int = 1,
        per_page: int = 20,
    ) -> Tuple["ListPagination", Dict[str, Any]]:
        """Le prove di esercizio, dal catalogo e dalle gare.

        La fonte è ``TrainingHistoryService``, che già unisce le due tabelle
        nella stessa forma: qui si aggiungono solo il filtro per data e gli
        aggregati. Duplicare la lettura avrebbe rimesso in piedi la divergenza
        che quel servizio esiste per impedire.
        """
        from models.challenge.training_service import TrainingHistoryService

        voci = TrainingHistoryService.get_drill_attempts(user_id)

        if filters.date_from or filters.date_to:
            filtrate = []
            for voce in voci:
                quando = voce.get("attempted_at")
                giorno = quando.date() if quando else None
                if filters.date_from and (giorno is None or giorno < filters.date_from):
                    continue
                if filters.date_to and (giorno is None or giorno > filters.date_to):
                    continue
                filtrate.append(voce)
            voci = filtrate

        totali = len(voci)
        a_punteggio = [v for v in voci if not v["is_pass_fail"]]
        riuscita_o_no = [v for v in voci if v["is_pass_fail"]]
        superate = sum(1 for v in riuscita_o_no if v["passed"])

        stats = {
            "total": totali,
            "scored": len(a_punteggio),
            "pass_fail": len(riuscita_o_no),
            "passed": superate,
            "failed": len(riuscita_o_no) - superate,
            "distinct": len({v["challenge_id"] for v in voci}),
            "best_score": (
                max((v["score"] or 0) for v in a_punteggio) if a_punteggio else None
            ),
        }
        return ListPagination(voci, page=page, per_page=per_page), stats

    @staticmethod
    def get_drill_trend(
        user_id: int, challenge_id: int, filters: HistoryFilters
    ) -> List[Dict[str, Any]]:
        """L'andamento su UN esercizio a punteggio, nel periodo filtrato.

        In ordine cronologico — dalla più vecchia alla più recente — perché un
        andamento si legge da sinistra a destra. L'elenco dello storico va nel
        verso opposto, e questa è l'unica ragione per cui i due ordini
        divergono.

        Lista vuota se l'esercizio è superato/non superato: lì non c'è un
        andamento da disegnare, c'è una percentuale — e mostrarla come una
        linea che salta fra 0 e 1 direbbe una cosa che non significa niente.
        """
        from models.challenge.training_service import TrainingHistoryService

        punti = []
        for voce in TrainingHistoryService.get_drill_attempts(user_id):
            if voce["challenge_id"] != challenge_id or voce["is_pass_fail"]:
                continue
            quando = voce.get("attempted_at")
            giorno = quando.date() if quando else None
            if filters.date_from and (giorno is None or giorno < filters.date_from):
                continue
            if filters.date_to and (giorno is None or giorno > filters.date_to):
                continue
            punti.append(
                {
                    "score": voce["score"] or 0,
                    "attempted_at": quando,
                    "day": giorno,
                }
            )
        punti.sort(key=lambda p: (p["attempted_at"] is not None, p["attempted_at"]))
        return punti

    # =========================================================================
    # ESAMI
    # =========================================================================

    @staticmethod
    def get_exam_history(
        user_id: int,
        filters: HistoryFilters,
        page: int = 1,
        per_page: int = 20,
    ) -> Tuple["ListPagination", Dict[str, Any]]:
        """Gli esami sostenuti e conclusi.

        Sola lettura, e non è una dimenticanza: un esame certificato lo chiude
        un esaminatore davanti al candidato (ADR-042). Lasciarlo cancellare a
        chi l'ha sostenuto significherebbe lasciargli cancellare il giudizio di
        un altro.
        """
        from models.exam.models import ExamAttempt
        from models.status_enum import ExamAttemptMode, ExamAttemptStatus

        query = (
            db.session.query(ExamAttempt)
            .options(
                joinedload(ExamAttempt.exam),
                joinedload(ExamAttempt.examiner),
            )
            .filter(
                ExamAttempt.user_id == user_id,
                ExamAttempt.status == ExamAttemptStatus.COMPLETED.value,
            )
        )
        if filters.date_from:
            query = query.filter(
                func.date(ExamAttempt.completed_at) >= filters.date_from
            )
        if filters.date_to:
            query = query.filter(func.date(ExamAttempt.completed_at) <= filters.date_to)

        tentativi = query.order_by(ExamAttempt.completed_at.desc()).all()

        certificati = [
            a for a in tentativi if a.mode == ExamAttemptMode.CERTIFIED.value
        ]
        stats = {
            "total": len(tentativi),
            "certified": len(certificati),
            "passed": sum(1 for a in tentativi if a.passed),
            "certified_passed": sum(1 for a in certificati if a.passed),
        }
        return ListPagination(tentativi, page=page, per_page=per_page), stats

    # =========================================================================
    # GARE (Competitions)
    # =========================================================================

    @staticmethod
    def get_gara_history(
        user_id: int,
        filters: HistoryFilters,
        page: int = 1,
        per_page: int = 20,
    ) -> Tuple[Pagination, GaraStats]:
        """Get paginated gara history with filters.

        Returns gare where user had an inscription (active or completed).
        """

        # Subquery for user's inscriptions
        inscribed_gara_ids = (
            db.session.query(Inscription.gara_id)
            .filter(
                Inscription.user_id == user_id,
                Inscription.is_withdrawn == False,  # noqa: E712
            )
            .scalar_subquery()
        )

        # Base query
        query = (
            db.session.query(Gara)
            .outerjoin(Campionato, Campionato.id == Gara.campionato_id)
            .filter(Gara.id.in_(inscribed_gara_ids))
            .options(
                joinedload(Gara.campionato),
                joinedload(Gara.round_classifications),
            )
        )

        # Filter by status
        if filters.completed_only:
            query = query.filter(Gara.status == GaraStatus.COMPLETED.value)

        # Apply other filters
        query = PlayerHistoryService._apply_gara_filters(query, filters)

        # Order by date descending
        query = query.order_by(Gara.date.desc().nullslast(), Gara.id.desc())

        # Calculate stats
        all_gare = query.all()
        stats = PlayerHistoryService._calculate_gara_stats(all_gare, user_id)

        # Paginate
        pagination = query.paginate(page=page, per_page=per_page, error_out=False)

        return pagination, stats

    @staticmethod
    def _apply_gara_filters(query: Any, filters: HistoryFilters) -> Any:
        """Apply filter conditions to gara query."""

        # Discipline filter
        if filters.discipline:
            query = query.filter(Gara.discipline == filters.discipline)

        # Venue filter
        if filters.venue:
            query = query.filter(Gara.location.ilike(f"%{filters.venue}%"))

        # Date range filter
        if filters.date_from:
            query = query.filter(Gara.date >= filters.date_from)
        if filters.date_to:
            query = query.filter(Gara.date <= filters.date_to)

        # Campionato filter
        if filters.campionato_id:
            query = query.filter(Gara.campionato_id == filters.campionato_id)

        return query

    @staticmethod
    def _calculate_gara_stats(gare: List[Gara], user_id: int) -> GaraStats:
        """Calculate aggregated stats for gare history."""
        total = len(gare)
        first_places = 0
        podiums = 0
        total_matches = 0

        for gara in gare:
            # Usa la relationship gia' eager-loaded in get_gara_history
            # (joinedload(Gara.round_classifications)) invece di una query
            # RoundClassification per gara (N+1): la classifica finale del
            # giocatore e' la sua riga al round corrente.
            final_classification = next(
                (
                    rc
                    for rc in gara.round_classifications
                    if rc.user_id == user_id and rc.round_number == gara.current_round
                ),
                None,
            )

            if final_classification:
                if final_classification.position == 1:
                    first_places += 1
                if final_classification.position <= 3:
                    podiums += 1
                total_matches += final_classification.matches_won

        return GaraStats(
            total_gare=total,
            first_places=first_places,
            podiums=podiums,
            total_matches_played=total_matches,
        )

    # =========================================================================
    # CAMPIONATI
    # =========================================================================

    @staticmethod
    def get_campionato_history(
        user_id: int,
        page: int = 1,
        per_page: int = 20,
        filters: Optional["HistoryFilters"] = None,
    ) -> Pagination:
        """Get paginated campionato history.

        Returns campionati where user participated in at least one gara.
        Supports optional status filter ('active' | 'completed' | None=all).
        """
        # Dentro IN() va un select(), non un .subquery(): SQLAlchemy 2.0
        # convertirebbe da solo, emettendo un SAWarning a ogni chiamata.
        inscribed_gara_ids = select(Inscription.gara_id).where(
            Inscription.user_id == user_id,
            Inscription.is_withdrawn == False,  # noqa: E712
        )

        # Campionati that have gare where user inscribed
        campionato_ids_with_participation = (
            select(Gara.campionato_id)
            .where(
                Gara.id.in_(inscribed_gara_ids),
                Gara.campionato_id.isnot(None),
            )
            .distinct()
        )

        # Query campionati
        query = db.session.query(Campionato).filter(
            Campionato.id.in_(campionato_ids_with_participation),
            Campionato.is_deleted == False,  # noqa: E712
        )

        if filters and filters.campionato_status == "active":
            query = query.filter(Campionato.is_active == True)  # noqa: E712
        elif filters and filters.campionato_status == "completed":
            query = query.filter(Campionato.is_active == False)  # noqa: E712

        query = query.order_by(Campionato.created_at.desc())

        pagination = query.paginate(page=page, per_page=per_page, error_out=False)

        return pagination

    # =========================================================================
    # FILTER OPTIONS (for dropdowns)
    # =========================================================================

    @staticmethod
    def get_filter_options(user_id: int) -> Dict[str, Any]:
        """Get available filter options for UI dropdowns.

        Returns dict with:
        - venues: List of unique venue names
        - opponents: List of User objects
        - campionati: List of Campionato objects
        - disciplines: List of (value, display_name) tuples
        """
        # Le sale delle gare e quelle delle sfide: chi ha giocato solo sfide
        # deve poter filtrare lo stesso.
        venues_query = (
            db.session.query(Gara.location)
            .join(Match, Match.gara_id == Gara.id)
            .filter(
                Gara.location.isnot(None),
                Gara.location != "",
                or_(
                    Match.player1_id == user_id,
                    Match.player2_id == user_id,
                ),
            )
            .distinct()
        )
        venues = sorted({v for (v,) in venues_query} | sale_delle_sfide_di(user_id))

        opponents = (
            db.session.query(User)
            .filter(User.id.in_(avversari_di(user_id)))
            .order_by(User.username)
            .all()
        )

        # Campionati where user participated
        inscribed_gara_ids_subq = (
            db.session.query(Inscription.gara_id)
            .filter(
                Inscription.user_id == user_id,
                Inscription.is_withdrawn == False,  # noqa: E712
            )
            .scalar_subquery()
        )

        campionato_ids_subq = (
            db.session.query(Gara.campionato_id)
            .filter(
                Gara.id.in_(inscribed_gara_ids_subq),
                Gara.campionato_id.isnot(None),
            )
            .distinct()
            .scalar_subquery()
        )

        campionati = (
            db.session.query(Campionato)
            .filter(
                Campionato.id.in_(campionato_ids_subq),
                Campionato.is_deleted == False,  # noqa: E712
            )
            .order_by(Campionato.created_at.desc())
            .all()
        )

        # Disciplines - use enum
        disciplines = [(d.value, d.display_name) for d in Discipline]

        return {
            "venues": venues,
            "opponents": opponents,
            "campionati": campionati,
            "disciplines": disciplines,
        }
