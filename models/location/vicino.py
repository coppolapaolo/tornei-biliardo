"""Il pool vicino a te: cosa c'è nella zona di chi guarda (ADR-092).

La home pubblica mostra, per una zona (città più raggio, ADR-088), le sale, i
giocatori, le gare in programma e quelle in corso, e da questi dati decide
quale dei quattro casi delle tavole «Home B» disegnare:

1. ``VUOTA`` — nessuna sala, nessun giocatore, nessuna gara: si invita a far
   partire la zona;
2. ``SENZA_GARE`` — sale o giocatori, ma nessuna gara in programma;
3. ``IN_PROGRAMMA`` — almeno una gara in programma nel raggio;
4. ``IN_CORSO`` — una gara si sta giocando adesso nel raggio.

Tutto si calcola con poche query raggruppate, mai una per riga: la
produzione è lenta, e la pagina la apre chiunque. Le sale sono poche (si
leggono tutte), le gare si leggono solo se in programma o in corso.

Privacy (ADR-034, ADR-088): nessuna coordinata di persona entra qui. Le
coordinate sono quelle delle sale o, se mancano, del centro della loro città
dall'elenco `citta`. I conti dei giocatori sotto `MINIMO_GIOCATORI_MOSTRATI`
non si mostrano.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import Dict, Iterable, List, Optional, Tuple

from models.base import db, utc_now
from models.location.zona import MINIMO_GIOCATORI_MOSTRATI, Zona
from utils.geo import bounding_box, haversine_km, normalizza_nome_citta

#: Oltre il raggio, fin dove si cerca «ciò che c'è più lontano». Più in là di
#: così una gara non è più «vicino a te»: meglio non mostrare niente.
DISTANZA_PIU_LONTANO_KM = 200

#: Una gara «in corso» da più giorni di così è un residuo (un direttore che
#: non l'ha chiusa): non la si propone come diretta a chi arriva.
GIORNI_DIRETTA = 1

#: Quante gare in programma si elencano sotto il blocco scuro.
MASSIMO_PROSSIME_GARE = 3

#: Quante gare in corso si elencano dove non c'è ancora una zona.
MASSIMO_IN_CORSO = 3


class CasoZona(str, Enum):
    """I quattro casi delle tavole Home B, decisi dai dati della zona."""

    VUOTA = "vuota"
    SENZA_GARE = "senza_gare"
    IN_PROGRAMMA = "in_programma"
    IN_CORSO = "in_corso"


def _stati_in_programma() -> Tuple[str, ...]:
    from models.status_enum import GaraStatus

    return (GaraStatus.SETUP.value, GaraStatus.INSCRIPTION.value)


def _stati_in_corso() -> Tuple[str, ...]:
    from models.status_enum import GaraStatus

    return (GaraStatus.PLAYING.value, GaraStatus.AWAITING_SSR.value)


def oggi() -> date:
    return utc_now().date()


def giocatori_da_mostrare(numero: int) -> Optional[int]:
    """Il conto dei giocatori, o None sotto `MINIMO_GIOCATORI_MOSTRATI`."""
    return numero if numero >= MINIMO_GIOCATORI_MOSTRATI else None


# ── i luoghi ────────────────────────────────────────────────────────────────


@dataclass
class Luogo:
    """Una sala con le coordinate da usare sulla mappa."""

    id: int
    nome: str
    citta: str
    tavoli: Optional[int]
    latitude: Optional[float]
    longitude: Optional[float]

    @property
    def ha_posizione(self) -> bool:
        return self.latitude is not None and self.longitude is not None


def luoghi_delle_sale(solo_vicine: bool = True) -> Dict[int, Luogo]:
    """Le sale con la loro posizione: quella della sala o il centro della città.

    Due query: le sale, e le città dell'elenco per i nomi delle sale senza
    coordinate (con omonimi vince il comune più popoloso). Con ``solo_vicine``
    solo quelle da mostrare fra le sale vicine (`sale.fra_le_vicine`).
    """
    from models.location.citta import Citta
    from models.location.models import BilliardHall
    from models.location.sale import fra_le_vicine

    q = db.session.query(
        BilliardHall.id,
        BilliardHall.name,
        BilliardHall.city,
        BilliardHall.number_of_tables,
        BilliardHall.latitude,
        BilliardHall.longitude,
    )
    if solo_vicine:
        q = q.filter(fra_le_vicine())
    righe = q.all()

    senza = {
        normalizza_nome_citta(r.city)
        for r in righe
        if (r.latitude is None or r.longitude is None) and r.city
    }
    senza.discard("")
    centri: Dict[str, Tuple[float, float]] = {}
    if senza:
        # Più popolosa per ultima, così vince.
        for chiave, lat, lng in (
            db.session.query(Citta.chiave, Citta.latitude, Citta.longitude)
            .filter(Citta.chiave.in_(senza))
            .order_by(Citta.popolazione.asc())
            .all()
        ):
            centri[chiave] = (lat, lng)

    luoghi: Dict[int, Luogo] = {}
    for r in righe:
        lat, lng = r.latitude, r.longitude
        if lat is None or lng is None:
            centro = centri.get(normalizza_nome_citta(r.city))
            lat, lng = centro if centro else (None, None)
        luoghi[r.id] = Luogo(
            id=r.id,
            nome=r.name,
            citta=(r.city or "").strip(),
            tavoli=r.number_of_tables or None,
            latitude=lat,
            longitude=lng,
        )
    return luoghi


def giocatori_per_sala() -> Dict[int, int]:
    """Per sala, quanti giocatori hanno dichiarato di giocarci (una query).

    «Dichiarato di giocare lì» è la disponibilità per quella sala
    (`UserLocationAvailability`), attiva. I giocatori non ancora registrati
    (ADR-085) non contano: non hanno dichiarato niente.
    """
    from models.location.models import UserLocationAvailability
    from models.user.models import User

    righe = (
        db.session.query(
            UserLocationAvailability.billiard_hall_id,
            db.func.count(db.distinct(UserLocationAvailability.user_id)),
        )
        .join(User, User.id == UserLocationAvailability.user_id)
        .filter(
            UserLocationAvailability.is_available.is_(True),
            User.is_placeholder.is_(False),
            User.deleted_at.is_(None),
        )
        .group_by(UserLocationAvailability.billiard_hall_id)
        .all()
    )
    return {sala_id: quanti for sala_id, quanti in righe}


def _gare_attive(stati: Iterable[str], dal: date):
    """Le gare in quegli stati dalla data `dal`, con la sala di riferimento.

    La sala è quella della gara o, se manca, quella del campionato. Le prove
    (ADR-058) e le gare cancellate restano fuori. Una query.
    """
    from models.campionato.models import Campionato
    from models.competition.in_elenco import gara_in_elenco
    from models.competition.models import Gara

    sala = db.func.coalesce(Gara.billiard_hall_id, Campionato.default_venue_id)
    return (
        db.session.query(Gara, sala.label("sala_id"))
        .outerjoin(Campionato, Campionato.id == Gara.campionato_id)
        .filter(
            Gara.status.in_(list(stati)),
            Gara.date >= dal,
            Gara.is_prova.is_(False),
            Gara.deleted_at.is_(None),
            sala.isnot(None),
            gara_in_elenco(),
        )
        .order_by(Gara.date, Gara.time, Gara.id)
        .all()
    )


def gare_in_programma_per_citta() -> Dict[str, int]:
    """Per chiave di città, quante gare in programma ci sono (due query)."""
    luoghi = luoghi_delle_sale(solo_vicine=False)
    conti: Dict[str, int] = {}
    for _gara, sala_id in _gare_attive(_stati_in_programma(), oggi()):
        luogo = luoghi.get(sala_id)
        chiave = normalizza_nome_citta(luogo.citta) if luogo else ""
        if chiave:
            conti[chiave] = conti.get(chiave, 0) + 1
    return conti


def iscrizioni_aperte_in_zona(zona: Zona) -> bool:
    """Se in zona c'è una gara a cui ci si può iscrivere adesso."""
    centro = zona.centro
    if centro is None:
        return False
    luoghi = luoghi_delle_sale(solo_vicine=False)
    for gara, sala_id in _gare_attive(_stati_in_programma(), oggi()):
        if sala_id not in luoghi or not _iscrizioni_aperte(gara):
            continue
        distanza = _distanza(centro, luoghi[sala_id])
        if distanza is not None and distanza <= zona.raggio_km:
            return True
    return False


def _iscrizioni_aperte(gara) -> bool:
    from models.status_enum import GaraStatus

    return gara.get_real_status() == GaraStatus.INSCRIPTION.value


# ── la vista ────────────────────────────────────────────────────────────────


def testo_km(distanza: float) -> str:
    """«2,4 km» sotto i 10 km, «41 km» sopra: i decimali servono da vicino.

    Il numero segue la lingua di chi legge (virgola in italiano).
    """
    from flask_babel import format_decimal, gettext

    if distanza < 10:
        numero = format_decimal(round(distanza, 1), format="0.0")
    else:
        numero = format_decimal(int(round(distanza)), format="0")
    return gettext("%(km)s km", km=numero)


def _testo_data(giorno: date, modello: str) -> str:
    from flask_babel import format_date

    return format_date(giorno, modello).replace(".", "")


@dataclass
class SalaVicina:
    luogo: Luogo
    distanza_km: float
    giocatori: int = 0

    @property
    def giocatori_mostrati(self) -> Optional[int]:
        return giocatori_da_mostrare(self.giocatori)

    @property
    def si_gioca(self) -> bool:
        return self.giocatori > 0

    @property
    def km(self) -> str:
        return testo_km(self.distanza_km)


@dataclass
class GaraVicina:
    gara: object
    luogo: Luogo
    distanza_km: float
    iscritti: int = 0

    @property
    def posti(self) -> Optional[int]:
        return getattr(self.gara, "max_participants", None) or None

    @property
    def posti_liberi(self) -> Optional[int]:
        if not self.posti:
            return None
        return max(self.posti - self.iscritti, 0)

    @property
    def km(self) -> str:
        return testo_km(self.distanza_km)

    # Data e ora sono già l'ora locale dell'evento (`Gara.date`/`Gara.time`,
    # vedi `showcase_view._quando_si_gioca`): non si convertono nel fuso di
    # chi legge.
    @property
    def giorno(self) -> str:
        return str(self.gara.date.day)

    @property
    def mese(self) -> str:
        return _testo_data(self.gara.date, "MMM").upper()

    @property
    def data_lunga(self) -> str:
        return _testo_data(self.gara.date, "EEEE d MMMM")

    @property
    def ora(self) -> Optional[str]:
        t = getattr(self.gara, "time", None)
        return t.strftime("%H:%M") if t is not None else None


@dataclass
class PartitaInVetrina:
    """La partita che il blocco della diretta mette in grande."""

    nome1: str
    nome2: str
    punti1: int
    punti2: int


@dataclass
class Diretta:
    """La gara in corso nel raggio, col turno e una partita da mostrare."""

    vicina: GaraVicina
    turno: int
    turni: Optional[int]
    partita: Optional[PartitaInVetrina] = None


@dataclass
class VistaZona:
    """Tutto ciò che la home disegna per una zona."""

    zona: Zona
    sale: List[SalaVicina] = field(default_factory=list)
    giocatori: int = 0
    in_programma: List[GaraVicina] = field(default_factory=list)
    in_corso: List[GaraVicina] = field(default_factory=list)
    diretta: Optional[Diretta] = None
    richieste: int = 0
    sala_lontana: Optional[SalaVicina] = None
    gara_lontana: Optional[GaraVicina] = None

    @property
    def caso(self) -> CasoZona:
        if self.in_corso:
            return CasoZona.IN_CORSO
        if self.in_programma:
            return CasoZona.IN_PROGRAMMA
        if self.sale or self.giocatori:
            return CasoZona.SENZA_GARE
        return CasoZona.VUOTA

    # Le quattro domande che il template fa, senza confrontare letterali.
    @property
    def vuota(self) -> bool:
        return self.caso is CasoZona.VUOTA

    @property
    def senza_gare(self) -> bool:
        return self.caso is CasoZona.SENZA_GARE

    @property
    def con_gara_in_programma(self) -> bool:
        return self.caso is CasoZona.IN_PROGRAMMA

    @property
    def con_gara_in_corso(self) -> bool:
        return self.caso is CasoZona.IN_CORSO

    @property
    def giocatori_mostrati(self) -> Optional[int]:
        return giocatori_da_mostrare(self.giocatori)

    @property
    def gare(self) -> int:
        return len(self.in_programma) + len(self.in_corso)

    @property
    def prossima(self) -> Optional[GaraVicina]:
        return self.in_programma[0] if self.in_programma else None

    @property
    def prossime_gare(self) -> List[GaraVicina]:
        """Le gare in programma da elencare: tutte nel caso 4, dopo la prima
        nel caso 3 (la prima è già nel blocco scuro)."""
        if self.con_gara_in_corso:
            return self.in_programma[:MASSIMO_PROSSIME_GARE]
        return self.in_programma[1 : 1 + MASSIMO_PROSSIME_GARE]

    @property
    def soglia_richieste(self) -> int:
        from models.demand.service import DEMAND_THRESHOLD

        return DEMAND_THRESHOLD


def _distanza(centro: Tuple[float, float], luogo: Luogo) -> Optional[float]:
    if not luogo.ha_posizione:
        return None
    assert luogo.latitude is not None and luogo.longitude is not None
    return haversine_km(centro[0], centro[1], luogo.latitude, luogo.longitude)


def _giocatori_nel_raggio(centro: Tuple[float, float], raggio_km: int) -> int:
    """Quanti giocatori hanno nel profilo una città che cade nel raggio.

    Riusa i conti per città di `ZonaService.statistiche_citta` (anche i nomi
    scritti a mano), poi legge le coordinate delle sole città con giocatori
    dentro il riquadro del raggio: una query in più.
    """
    from models.location.citta import Citta
    from models.location.zona import ZonaService

    conti = ZonaService.statistiche_citta()
    con_giocatori = [cid for cid, c in conti.items() if c["giocatori"] > 0]
    if not con_giocatori:
        return 0
    min_lat, max_lat, min_lng, max_lng = bounding_box(centro[0], centro[1], raggio_km)
    totale = 0
    for cid, lat, lng in (
        db.session.query(Citta.id, Citta.latitude, Citta.longitude)
        .filter(
            Citta.id.in_(con_giocatori),
            Citta.latitude.between(min_lat, max_lat),
            Citta.longitude.between(min_lng, max_lng),
        )
        .all()
    ):
        if haversine_km(centro[0], centro[1], lat, lng) <= raggio_km:
            totale += conti[cid]["giocatori"]
    return totale


def _iscritti_per_gara(ids: List[int]) -> Dict[int, int]:
    """Iscrizioni attive per gara, in una query raggruppata."""
    from models.competition.models import Inscription

    if not ids:
        return {}
    return dict(
        db.session.query(Inscription.gara_id, db.func.count())
        .filter(
            Inscription.gara_id.in_(ids),
            Inscription.is_withdrawn.is_(False),
            Inscription.is_waitlist.is_(False),
        )
        .group_by(Inscription.gara_id)
        .all()
    )


def _partita_in_vetrina(gara, turno: int) -> Optional[PartitaInVetrina]:
    """Una partita del turno da mostrare: quella in gioco più avanti nel
    punteggio, se no l'ultima chiusa. Una query, solo per la gara della
    diretta."""
    from models.match.models import Match
    from models.status_enum import MatchStatus

    partite = (
        Match.query.filter(Match.gara_id == gara.id, Match.round_number == turno)
        .filter(Match.player1_id.isnot(None), Match.player2_id.isnot(None))
        .all()
    )
    if not partite:
        return None
    in_gioco = [m for m in partite if MatchStatus.is_active(m.status)]
    scelta_fra = in_gioco or [m for m in partite if MatchStatus.is_finished(m.status)]
    if not scelta_fra:
        return None
    m = max(
        scelta_fra,
        key=lambda p: ((p.player1_score or 0) + (p.player2_score or 0), p.id),
    )
    return PartitaInVetrina(
        nome1=m.player1.username if m.player1 else "",
        nome2=m.player2.username if m.player2 else "",
        punti1=m.player1_score or 0,
        punti2=m.player2_score or 0,
    )


class VicinoATeService:
    """La zona vista dalla home pubblica (ADR-092)."""

    @staticmethod
    def vista(zona: Zona) -> Optional[VistaZona]:
        """La vista della zona, o None se la zona non ha un centro noto."""
        centro = zona.centro
        if centro is None:
            return None
        raggio = zona.raggio_km
        vista = VistaZona(zona=zona)

        # Sale: tutte quelle da mostrare (sono poche), con la distanza.
        luoghi = luoghi_delle_sale()
        per_sala = giocatori_per_sala()
        dentro: List[SalaVicina] = []
        fuori: List[SalaVicina] = []
        for luogo in luoghi.values():
            d = _distanza(centro, luogo)
            if d is None:
                continue
            sala = SalaVicina(luogo, d, per_sala.get(luogo.id, 0))
            (dentro if d <= raggio else fuori).append(sala)
        dentro.sort(key=lambda s: (-s.giocatori, s.distanza_km, s.luogo.nome))
        vista.sale = dentro
        fuori = [s for s in fuori if s.distanza_km <= DISTANZA_PIU_LONTANO_KM]
        vista.sala_lontana = min(fuori, key=lambda s: s.distanza_km, default=None)

        vista.giocatori = _giocatori_nel_raggio(centro, raggio)

        # Gare: le sole in programma o in corso. Le sale delle gare possono
        # non esserci ancora fra le vicine, o essere spente: per localizzarle
        # servono tutte.
        tutte = dict(luoghi)
        stati = _stati_in_programma() + _stati_in_corso()
        dal = oggi() - timedelta(days=GIORNI_DIRETTA)
        candidate = _gare_attive(stati, dal)
        if any(sala_id not in tutte for _g, sala_id in candidate):
            tutte = luoghi_delle_sale(solo_vicine=False)
        lontane: List[GaraVicina] = []
        for gara, sala_id in candidate:
            luogo = tutte.get(sala_id)
            if luogo is None:
                continue
            d = _distanza(centro, luogo)
            if d is None:
                continue
            g = GaraVicina(gara, luogo, d)
            in_corso = gara.status in _stati_in_corso()
            if not in_corso and gara.date < oggi():
                continue  # in programma con la data passata: un residuo
            if d <= raggio:
                (vista.in_corso if in_corso else vista.in_programma).append(g)
            elif not in_corso and d <= DISTANZA_PIU_LONTANO_KM:
                lontane.append(g)
        vista.gara_lontana = min(
            lontane, key=lambda g: (g.distanza_km, g.gara.date), default=None
        )

        mostrate = vista.in_programma[: 1 + MASSIMO_PROSSIME_GARE] + vista.in_corso[:1]
        if vista.gara_lontana:
            mostrate.append(vista.gara_lontana)
        iscritti = _iscritti_per_gara([g.gara.id for g in mostrate])
        for g in mostrate:
            g.iscritti = iscritti.get(g.gara.id, 0)

        if vista.in_corso:
            g = vista.in_corso[0]
            turno = g.gara.display_round or 1
            vista.diretta = Diretta(
                vicina=g,
                turno=turno,
                turni=g.gara.rounds_count or None,
                partita=_partita_in_vetrina(g.gara, turno),
            )

        from models.demand.service import DemandSignalService

        vista.richieste = DemandSignalService.count_active_within(
            centro[0], centro[1], raggio
        )
        return vista

    @staticmethod
    def gare_in_corso(limite: int = MASSIMO_IN_CORSO) -> List[GaraVicina]:
        """Le gare in corso adesso, ovunque: per chi non ha ancora una zona."""
        luoghi = luoghi_delle_sale(solo_vicine=False)
        dal = oggi() - timedelta(days=GIORNI_DIRETTA)
        elenco: List[GaraVicina] = []
        for gara, sala_id in _gare_attive(_stati_in_corso(), dal):
            luogo = luoghi.get(sala_id)
            if luogo is not None:
                elenco.append(GaraVicina(gara, luogo, 0.0))
        return elenco[:limite]


# ── la mappa ────────────────────────────────────────────────────────────────

#: Lo schema della mappa è un quadrato di lato 2×`LATO`, centrato sulla città;
#: il cerchio del raggio ha raggio `CERCHIO`. Ciò che cade fuori dal quadrato
#: non si disegna.
LATO = 100
CERCHIO = 72


def punti_della_mappa(vista: VistaZona) -> List[dict]:
    """I segnaposto: sale nel raggio e attorno, con la gara in programma.

    Ogni punto porta solo dati pubblici: il nome della sala, il conto dei
    giocatori se mostrabile, l'etichetta della data della gara. ``x`` e ``y``
    sono la posizione nello schema disegnato dal server (vedi `LATO`); ``lat``
    e ``lng`` servono alla mappa vera.
    """
    centro = vista.zona.centro
    if centro is None:
        return []
    raggio = vista.zona.raggio_km
    scala = CERCHIO / raggio
    coslat = math.cos(math.radians(centro[0]))
    etichette: Dict[int, str] = {}
    evidenza = vista.diretta.vicina if vista.diretta else vista.prossima
    if evidenza is not None and evidenza.gara.date and not vista.diretta:
        etichette[evidenza.luogo.id] = _testo_data(evidenza.gara.date, "d MMM").upper()

    sale = list(vista.sale)
    if vista.sala_lontana is not None:
        sale.append(vista.sala_lontana)
    gia = {s.luogo.id for s in sale}
    # La sala di una gara che non è fra le vicine si mostra lo stesso.
    for g in [vista.prossima, vista.diretta.vicina if vista.diretta else None]:
        if g is not None and g.luogo.id not in gia:
            sale.append(SalaVicina(g.luogo, g.distanza_km, 0))
            gia.add(g.luogo.id)

    punti = []
    for s in sale:
        lat, lng = s.luogo.latitude, s.luogo.longitude
        if lat is None or lng is None:
            continue
        dx = (lng - centro[1]) * 111.32 * coslat * scala
        dy = -(lat - centro[0]) * 110.57 * scala
        punti.append(
            {
                "lat": round(lat, 5),
                "lng": round(lng, 5),
                "x": round(dx, 1),
                "y": round(dy, 1),
                "nello_schema": abs(dx) <= LATO - 8 and abs(dy) <= LATO - 8,
                "nome": s.luogo.nome,
                "si_gioca": s.si_gioca,
                "giocatori": s.giocatori_mostrati,
                "etichetta": etichette.get(s.luogo.id),
            }
        )
    # Le sale vuote sotto, così un segnaposto pieno non resta coperto.
    punti.sort(key=lambda p: (p["si_gioca"], p["etichetta"] is not None))
    return punti
