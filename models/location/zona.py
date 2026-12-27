"""La zona di chi guarda: una città più un raggio (ADR-088).

È l'unico posto che risponde alla domanda «qual è la zona di chi sta
guardando?». Per chi è registrato la zona è nel profilo (`User.home_city`,
`home_city_id`, `home_radius_km`); per chi non lo è sta in un cookie che
ricorda la scelta fra una visita e l'altra (`NOME_COOKIE`). Niente memoria di
processo: in produzione le richieste si dividono fra tre processi.

La posizione del telefono entra qui solo come argomento di
`citta_piu_vicina` e non si salva mai: si salva la città (ADR-034).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from models.base import db
from models.location.citta import Citta
from models.transaction.manager import transactional
from utils.geo import bounding_box, haversine_km, normalizza_nome_citta

#: I raggi fra cui si sceglie, in km. Il primo è quello di partenza.
RAGGI_KM: Tuple[int, ...] = (30, 50, 100)
RAGGIO_INIZIALE_KM = RAGGI_KM[0]

#: Oltre questa distanza dal comune più vicino la posizione non dice dove si
#: gioca (si è all'estero, in mare, o il telefono sbaglia): meglio chiedere di
#: scrivere la città che proporne una lontana.
DISTANZA_MASSIMA_CITTA_KM = 30

#: Sotto questo numero il conto dei giocatori di una città non si mostra: con
#: uno o due nomi, «1 giocatore a Bolognola» indica una persona.
MINIMO_GIOCATORI_MOSTRATI = 3

#: Il cookie della zona di chi non è registrato: «<id città>:<raggio>».
NOME_COOKIE = "zona"
DURATA_COOKIE_GIORNI = 365

#: Quante città restituisce la ricerca mentre si scrive.
LIMITE_RICERCA = 8


@dataclass(frozen=True)
class Zona:
    """Una città più un raggio. Le coordinate sono quelle della città."""

    nome: str
    raggio_km: int
    citta_id: Optional[int] = None
    provincia: Optional[str] = None
    regione: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    #: True quando viene dal profilo di chi è registrato, False dal cookie.
    da_profilo: bool = False

    @property
    def centro(self) -> Optional[Tuple[float, float]]:
        """Il centro della zona, o None se la città non ha coordinate note."""
        if self.latitude is None or self.longitude is None:
            return None
        return (self.latitude, self.longitude)

    @classmethod
    def da_citta(cls, citta: Citta, raggio_km: int, da_profilo: bool) -> "Zona":
        return cls(
            nome=citta.nome,
            raggio_km=raggio_km,
            citta_id=citta.id,
            provincia=citta.provincia,
            regione=citta.regione,
            latitude=citta.latitude,
            longitude=citta.longitude,
            da_profilo=da_profilo,
        )


def raggio_valido(valore) -> int:
    """Uno dei raggi ammessi; qualunque altra cosa diventa quello di partenza."""
    try:
        numero = int(valore)
    except (TypeError, ValueError):
        return RAGGIO_INIZIALE_KM
    return numero if numero in RAGGI_KM else RAGGIO_INIZIALE_KM


def _coordinate_valide(lat, lng) -> Optional[Tuple[float, float]]:
    try:
        la, ln = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if la != la or ln != ln:  # NaN
        return None
    if not (-90 <= la <= 90 and -180 <= ln <= 180):
        return None
    return (la, ln)


class ZonaService:
    """Città, ricerca e zona (ADR-088)."""

    # ── l'elenco delle città ────────────────────────────────────────────────

    @staticmethod
    def cerca_citta(testo: Optional[str], limite: int = LIMITE_RICERCA) -> List[Citta]:
        """Le città il cui nome, o una parola del nome, comincia col testo.

        Prima quelle che cominciano proprio così, poi le più popolose: «Bolo»
        dà Bologna prima di Bolognano. Meno di due lettere non cercano niente.
        """
        chiave = normalizza_nome_citta(testo)
        if len(chiave) < 2:
            return []
        # La chiave contiene solo lettere, cifre e spazi: niente da proteggere
        # nei caratteri jolly di LIKE.
        inizio = Citta.chiave.like(f"{chiave}%")
        parola = Citta.chiave.like(f"% {chiave}%")
        return (
            Citta.query.filter(db.or_(inizio, parola))
            .order_by(
                db.case((inizio, 0), else_=1),
                Citta.popolazione.desc(),
                Citta.nome,
            )
            .limit(max(1, min(int(limite), 20)))
            .all()
        )

    @staticmethod
    def citta_piu_vicina(lat, lng) -> Optional[Citta]:
        """Il comune più vicino alla posizione, entro `DISTANZA_MASSIMA_CITTA_KM`.

        La posizione si usa qui e basta: non si scrive da nessuna parte.
        """
        punto = _coordinate_valide(lat, lng)
        if punto is None:
            return None
        la, ln = punto
        min_lat, max_lat, min_lng, max_lng = bounding_box(
            la, ln, DISTANZA_MASSIMA_CITTA_KM
        )
        candidate = Citta.query.filter(
            Citta.latitude.between(min_lat, max_lat),
            Citta.longitude.between(min_lng, max_lng),
        ).all()
        migliore: Optional[Citta] = None
        distanza_migliore = float(DISTANZA_MASSIMA_CITTA_KM)
        for citta in candidate:
            d = haversine_km(la, ln, citta.latitude, citta.longitude)
            if d <= distanza_migliore:
                migliore, distanza_migliore = citta, d
        return migliore

    @staticmethod
    def citta_per_nome(testo: Optional[str], solo_se_unica: bool = False):
        """La città con quel nome (scritto in qualunque modo), o None.

        Con più comuni omonimi vince il più popoloso, a meno di
        ``solo_se_unica``: allora un nome ambiguo non dà nessuna città.
        """
        chiave = normalizza_nome_citta(testo)
        if not chiave:
            return None
        trovate = (
            Citta.query.filter(Citta.chiave == chiave)
            .order_by(Citta.popolazione.desc())
            .limit(2)
            .all()
        )
        if not trovate or (solo_se_unica and len(trovate) > 1):
            return None
        return trovate[0]

    @staticmethod
    def citta_dal_modulo(
        nome: Optional[str], citta_id=None
    ) -> Tuple[Optional[str], Optional[int]]:
        """Il valore di (`home_city`, `home_city_id`) da un modulo.

        - Città scelta dall'elenco (``citta_id`` valido): nome e id dall'elenco.
        - Solo il nome, scritto a mano: il nome resta com'era scritto, e
          l'id si collega solo se quel nome indica un comune solo.
        - Niente: la città si toglie.
        """
        try:
            scelta = db.session.get(Citta, int(citta_id)) if citta_id else None
        except (TypeError, ValueError):
            scelta = None
        if scelta is not None:
            return scelta.nome, scelta.id
        pulito = " ".join((nome or "").split())[:100] or None
        if pulito is None:
            return None, None
        unica = ZonaService.citta_per_nome(pulito, solo_se_unica=True)
        return pulito, (unica.id if unica else None)

    # ── la zona di chi guarda ───────────────────────────────────────────────

    @staticmethod
    def zona_di(utente, cookie: Optional[str] = None) -> Optional[Zona]:
        """La zona di chi guarda, o None se non l'ha ancora detta.

        Registrato con una città nel profilo → quella. Altrimenti il cookie,
        che vale anche per chi si è registrato dopo aver scelto la zona e non
        ha ancora scritto la città.
        """
        if getattr(utente, "is_authenticated", False):
            zona = ZonaService._zona_del_profilo(utente)
            if zona is not None:
                return zona
        return ZonaService.zona_da_cookie(cookie)

    @staticmethod
    def _zona_del_profilo(utente) -> Optional[Zona]:
        nome = (getattr(utente, "home_city", None) or "").strip()
        citta_id = getattr(utente, "home_city_id", None)
        if not nome and not citta_id:
            return None
        raggio = raggio_valido(getattr(utente, "home_radius_km", None))
        citta = db.session.get(Citta, citta_id) if citta_id else None
        if citta is None:
            citta = ZonaService.citta_per_nome(nome)
        if citta is not None:
            return Zona.da_citta(citta, raggio, da_profilo=True)
        # Un nome scritto a mano che non è nell'elenco: la zona c'è, col nome
        # com'è scritto; il centro, se si può, dalle sale di quella città.
        from models.individual_match.availability_service import AvailabilityService

        centro = AvailabilityService.city_centroid_for(nome)
        return Zona(
            nome=nome,
            raggio_km=raggio,
            latitude=centro[0] if centro else None,
            longitude=centro[1] if centro else None,
            da_profilo=True,
        )

    @staticmethod
    def zona_da_cookie(valore: Optional[str]) -> Optional[Zona]:
        """La zona scritta nel cookie, se è leggibile e la città esiste."""
        if not valore:
            return None
        citta_id, _, raggio = valore.partition(":")
        try:
            citta = db.session.get(Citta, int(citta_id))
        except (TypeError, ValueError):
            return None
        if citta is None:
            return None
        return Zona.da_citta(citta, raggio_valido(raggio), da_profilo=False)

    @staticmethod
    def valore_cookie(citta_id: int, raggio_km) -> str:
        return f"{int(citta_id)}:{raggio_valido(raggio_km)}"

    @staticmethod
    @transactional(domain="user")
    def salva_zona_utente(user_id: int, citta_id=None, raggio_km=None):
        """Scrive la zona nel profilo. Una città sconosciuta non cambia niente.

        ``citta_id`` None lascia la città com'è e cambia solo il raggio.
        """
        from models.user.models import User

        utente = db.session.get(User, user_id)
        if utente is None:
            raise ValueError(f"Utente {user_id} non trovato")
        if citta_id is not None:
            citta = db.session.get(Citta, int(citta_id))
            if citta is None:
                raise ValueError("Città sconosciuta")
            utente.home_city = citta.nome
            utente.home_city_id = citta.id
        if raggio_km is not None:
            utente.home_radius_km = raggio_valido(raggio_km)
        return utente

    # ── dove si gioca già ───────────────────────────────────────────────────

    @staticmethod
    def statistiche_citta(
        solo: Optional[List[Citta]] = None,
    ) -> Dict[int, Dict[str, int]]:
        """Per città: quanti giocatori ci dicono di giocare, quante sale e quante
        gare in programma ci sono.

        I giocatori sono quelli con quella città nel profilo, anche scritta a
        mano (si ritrova per nome). Le sale sono quelle attive con quella città;
        le gare in programma sono quelle la cui sala sta in quella città
        (`models.location.vicino.gare_in_programma_per_citta`).

        Con ``solo`` si contano soltanto quelle città: è il caso della ricerca,
        che chiama a ogni lettera e non deve leggere tutti gli utenti. I conti
        si fanno in SQL, raggruppati; in Python resta solo il confronto dei
        nomi scritti a mano, che vanno normalizzati (accenti, maiuscole) e
        quindi non si confrontano in SQL — ma arrivano già raggruppati, un
        nome distinto per riga.
        """
        from models.location.models import BilliardHall
        from models.location.sale import fra_le_vicine
        from models.user.models import User

        ammessi = {c.id for c in solo} if solo is not None else None
        conti: Dict[int, Dict[str, int]] = {}

        def aggiungi(cid: Optional[int], campo: str, quanti: int) -> None:
            if cid is None or (ammessi is not None and cid not in ammessi):
                return
            voce = conti.setdefault(cid, {"giocatori": 0, "sale": 0, "gare": 0})
            voce[campo] += quanti

        veri = User.is_placeholder.is_(False)
        per_id = db.session.query(User.home_city_id, db.func.count()).filter(
            User.home_city_id.isnot(None), veri
        )
        if ammessi is not None:
            per_id = per_id.filter(User.home_city_id.in_(ammessi))
        for cid, quanti in per_id.group_by(User.home_city_id).all():
            aggiungi(cid, "giocatori", quanti)

        a_mano = (
            db.session.query(User.home_city, db.func.count())
            .filter(User.home_city_id.is_(None), User.home_city.isnot(None), veri)
            .group_by(User.home_city)
            .all()
        )
        sale = (
            db.session.query(BilliardHall.city, db.func.count())
            .filter(fra_le_vicine(), BilliardHall.city.isnot(None))
            .group_by(BilliardHall.city)
            .all()
        )
        from models.location.vicino import gare_in_programma_per_citta

        gare = gare_in_programma_per_citta()
        if solo is not None:
            nomi = {c.chiave for c in solo}
        else:
            nomi = {normalizza_nome_citta(n) for n, _ in a_mano}
            nomi |= {normalizza_nome_citta(n) for n, _ in sale}
            nomi |= set(gare)
        nomi.discard("")
        per_chiave: Dict[str, int] = {}
        if nomi:
            # Più popolosa per ultima, così vince: con due omonimi il nome va
            # al comune grande, anche se quello cercato è il piccolo.
            for cid, chiave in (
                db.session.query(Citta.id, Citta.chiave)
                .filter(Citta.chiave.in_(nomi))
                .order_by(Citta.popolazione.asc())
                .all()
            ):
                per_chiave[chiave] = cid

        for nome, quanti in a_mano:
            aggiungi(per_chiave.get(normalizza_nome_citta(nome)), "giocatori", quanti)
        for nome, quanti in sale:
            aggiungi(per_chiave.get(normalizza_nome_citta(nome)), "sale", quanti)
        for chiave, quante in gare.items():
            aggiungi(per_chiave.get(chiave), "gare", quante)
        return conti

    @staticmethod
    def giocatori_da_mostrare(numero: int) -> Optional[int]:
        """Il conto dei giocatori, o None sotto `MINIMO_GIOCATORI_MOSTRATI`."""
        return numero if numero >= MINIMO_GIOCATORI_MOSTRATI else None

    @staticmethod
    def citta_dove_si_gioca(limite: int = 6) -> List[dict]:
        """Le città con sale o con abbastanza giocatori, le più vive prima.

        Ogni voce è la forma di `Citta.come_dict`. Il conto dei giocatori è
        None quando è troppo piccolo per essere mostrato.
        """
        conti = ZonaService.statistiche_citta()
        vive = {
            cid: c
            for cid, c in conti.items()
            if c["sale"] > 0
            or c["gare"] > 0
            or c["giocatori"] >= MINIMO_GIOCATORI_MOSTRATI
        }
        if not vive:
            return []
        elenco = Citta.query.filter(Citta.id.in_(list(vive))).all()
        elenco.sort(
            key=lambda c: (
                -(ZonaService.giocatori_da_mostrare(vive[c.id]["giocatori"]) or 0),
                -vive[c.id]["sale"],
                -vive[c.id]["gare"],
                c.nome,
            )
        )
        return [
            c.come_dict(
                sale=vive[c.id]["sale"],
                giocatori=ZonaService.giocatori_da_mostrare(vive[c.id]["giocatori"]),
                gare=vive[c.id]["gare"],
            )
            for c in elenco[:limite]
        ]
