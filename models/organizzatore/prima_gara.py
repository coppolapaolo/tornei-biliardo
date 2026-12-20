"""Chi è alla prima gara, e che cosa comporta (ADR-089).

Chiunque abbia un account e abbia finito l'onboarding può creare una gara
singola, senza approvazione. Il freno al rumore — gare finte, gare create e
mai giocate — non è un permesso ma uno stato: chi non ha ancora **portato a
termine** una gara è *alla prima gara*, e finché lo è

* la sua gara porta l'etichetta «PRIMA GARA», accanto a chi organizza;
* può averne aperta **una sola alla volta**;
* la gara si gioca solo da **3 iscritti** in su (o dal minimo della gara, se
  è più alto).

Le gare di prova (ADR-058) non contano in nessuno di questi conti, non sono
limitate e non danno il ruolo di direttore. SPECIFICHE.md, «Chi organizza una gara».

La domanda «è alla prima gara?» vive **solo qui**: la riusano l'etichetta, il
limite delle gare aperte, l'avvio, e il voto a chi organizza (ADR-091).

Chi è esente: l'amministratore, che non organizza da giocatore, e il direttore
che ha avuto il ruolo da un amministratore (approvazione o nomina diretta)
prima che esistesse questa strada — quell'approvazione era già la garanzia che
la prima gara sostituisce. Si riconosce perché ``self_promoted_director_at`` è
vuoto: lo scrive solo :func:`models.organizzatore.service.diventa_direttore`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Set

from sqlalchemy import or_, select

from models.base import db
from models.competition.models import Gara, Inscription
from models.status_enum import EntityType, GaraStatus
from models.user.models import DirectorAssignment, User

#: Da quanti iscritti in su si gioca la prima gara. SPECIFICHE.md, «Chi
#: organizza una gara». Era 4 fino al 2026-12-20, quando il committente l'ha
#: abbassato a 3: un girone all'italiana a tre si gioca. Se il minimo della
#: gara è più alto — l'eliminazione diretta ne chiede 4 — vale quello.
MINIMO_ISCRITTI_PRIMA_GARA = 3

#: Quante gare deve aver organizzato chi il ruolo l'ha preso da sé per creare
#: un campionato: «campionato dopo tre gare, senza approvazione», confermato
#: dal committente il 2026-12-20.
GARE_PER_IL_CAMPIONATO = 3

#: Quante gare alla volta può avere aperte chi è alla prima gara.
GARE_APERTE_ALLA_PRIMA_GARA = 1

#: Gli stati di una gara che non è più «aperta»: finita o annullata.
_STATI_CHIUSI = (GaraStatus.COMPLETED.value, GaraStatus.CANCELLED.value)

#: Gli stati in cui una gara può ancora partire: solo lì ha senso il conto
#: verso il minimo. Una gara annullata prima del turno 1 non è fra questi.
STATI_PRIMA_DELL_AVVIO = (GaraStatus.SETUP.value, GaraStatus.INSCRIPTION.value)


def conta_per_la_prima_gara(user: Optional[User]) -> bool:
    """Se un iscritto conta fra quelli che fanno partire la prima gara.

    Contano solo gli account veri: un giocatore non ancora registrato
    (ADR-085) lo crea chi dirige, e tre nomi scritti da lui non
    dimostrano che la gara si giochi. **Scelta da confermare** col
    committente: è l'unico punto da cambiare per farli contare.
    """
    return user is not None and not user.is_placeholder


# ── La domanda ──────────────────────────────────────────────────────────────


def _gare_dirette_da(user_ids: Iterable[int]):
    """Condizione SQL: la gara è diretta da uno di questi utenti.

    Le tre strade per dirigere una gara (`PermissionChecker.
    can_manage_competition`): il direttore della gara singola, l'assegnazione
    sulla gara, l'assegnazione sul campionato a cui la gara appartiene.
    """
    ids = list(user_ids)
    sulla_gara = select(DirectorAssignment.entity_id).where(
        DirectorAssignment.entity_type == EntityType.GARA.value,
        DirectorAssignment.user_id.in_(ids),
    )
    sul_campionato = select(DirectorAssignment.entity_id).where(
        DirectorAssignment.entity_type == EntityType.CAMPIONATO.value,
        DirectorAssignment.user_id.in_(ids),
    )
    return or_(
        Gara.director_id.in_(ids),
        Gara.id.in_(sulla_gara),
        Gara.campionato_id.in_(sul_campionato),
    )


def gare_organizzate(user_id: int) -> int:
    """Quante gare ha organizzato ``user_id``: la soglia del campionato.

    Le stesse tre strade di :func:`_gare_dirette_da`, e solo gare vere: non
    una prova, non una gara **annullata**, non una gara **contestata**
    (ADR-093), e non una cancellata — quella la toglie già il filtro della
    soft delete, che vale su ogni query di `Gara`.
    Conta anche le gare non ancora giocate: «organizzare» è il verbo della
    regola del campionato. Chi è alla prima gara ne ha comunque una aperta
    alla volta, quindi per arrivare a tre deve averne portata a termine una.

    Fino al 2026-12-20 la metrica `tournaments_organized` contava solo le
    righe di `DirectorAssignment` sulla gara — cioè i co-direttori — e la gara
    singola creata da sé, che ha solo `director_id`, non contava mai.
    """
    from models.organizzatore.garanzia import condizione_non_contestata

    return (
        db.session.query(Gara.id)
        .filter(
            Gara.is_prova.is_(False),
            Gara.status != GaraStatus.CANCELLED.value,
            _gare_dirette_da([user_id]),
            condizione_non_contestata(),
        )
        .distinct()
        .count()
    )


def puo_creare_un_campionato(user: Optional[User]) -> bool:
    """Se ``user`` può aprire la creazione di un campionato, lato server.

    Il committente ha confermato il 2026-12-20: «campionato dopo tre gare,
    senza approvazione» per chi il ruolo l'ha preso da sé. Le route del wizard
    chiedevano il ruolo e basta, e chi si era appena fatto direttore apriva un
    campionato sfuggendo ai limiti della prima gara.

    Per lui servono **entrambe**: le tre gare organizzate, contate qui e
    non affidate alla voce `create_campionato` delle funzioni sbloccabili —
    se quella voce manca, il motore apre a tutti, e nel database di sviluppo
    manca davvero — e la voce stessa, così l'amministratore può ancora
    stringere da `/admin/features`.

    Chi passa come oggi, senza contare niente: l'amministratore e il
    direttore che ha avuto il ruolo da un amministratore. Così la regola non
    toglie il campionato a nessun direttore esistente: i direttori da sé
    nascono con questa PR.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if user.is_admin:
        return True
    if not user.is_director:
        return False
    if user.self_promoted_director_at is None:
        return True
    if gare_organizzate(user.id) < GARE_PER_IL_CAMPIONATO:
        return False
    from models.user.permissions import PermissionChecker

    return PermissionChecker.can_create_campionato(user)


def _esente(user: User) -> bool:
    if user.is_admin or user.is_placeholder:
        return True
    return user.is_director and user.self_promoted_director_at is None


def _hanno_portato_a_termine(user_ids: Set[int]) -> Set[int]:
    """Fra questi utenti, chi ha diretto almeno una gara conclusa vera."""
    if not user_ids:
        return set()
    from models.organizzatore.garanzia import condizione_non_contestata

    concluse = (
        db.session.query(Gara)
        .filter(
            Gara.status == GaraStatus.COMPLETED.value,
            Gara.is_prova.is_(False),
            _gare_dirette_da(user_ids),
            # Una gara contestata (ADR-093) non è «portata a termine».
            condizione_non_contestata(),
        )
        .all()
    )
    trovati: Set[int] = set()
    assegnazioni = (
        db.session.query(DirectorAssignment)
        .filter(DirectorAssignment.user_id.in_(user_ids))
        .all()
    )
    for gara in concluse:
        if gara.director_id in user_ids:
            trovati.add(gara.director_id)
        for a in assegnazioni:
            if not _assegnato_in_tempo(a, gara):
                continue
            if (a.entity_type == EntityType.GARA.value and a.entity_id == gara.id) or (
                a.entity_type == EntityType.CAMPIONATO.value
                and gara.campionato_id is not None
                and a.entity_id == gara.campionato_id
            ):
                trovati.add(a.user_id)
    return trovati


def _assegnato_in_tempo(assegnazione: DirectorAssignment, gara: Gara) -> bool:
    """L'assegnazione c'era il giorno della gara?

    I co-direttori si aggiungono anche a gara conclusa: chi viene nominato
    dopo non l'ha diretta, e una nomina tardiva non deve valere come
    esperienza. Conta solo chi era assegnato entro il giorno della gara.
    """
    if assegnazione.assigned_at is None or gara.date is None:
        return True
    return assegnazione.assigned_at.date() <= gara.date


def e_alla_prima_gara(user: Optional[User]) -> bool:
    """True se chi organizza non ha ancora portato a termine una gara.

    «Portato a termine» è una gara **conclusa** (non annullata, non di prova)
    che ha diretto, singola o di campionato. Vedi il docstring del modulo per
    chi è esente.
    """
    if user is None or _esente(user):
        return False
    return user.id not in _hanno_portato_a_termine({user.id})


def alla_prima_gara_fra(utenti: Iterable[Optional[User]]) -> Set[int]:
    """La stessa domanda per molti utenti insieme, con due query.

    Per gli elenchi: una tessera per gara, e chiederlo una volta per tessera
    costerebbe una query per gara.
    """
    candidati = {u.id: u for u in utenti if u is not None and not _esente(u)}
    if not candidati:
        return set()
    esperti = _hanno_portato_a_termine(set(candidati))
    return set(candidati) - esperti


# ── La gara ─────────────────────────────────────────────────────────────────


def _ha_un_organizzatore(gara: Gara) -> bool:
    return gara.campionato_id is None and gara.director_id is not None


def chi_organizza(gara: Gara) -> Optional[User]:
    """Chi organizza la gara: il direttore della gara singola.

    Le gare di un campionato non passano di qui — il campionato resta del
    direttore nominato — e non portano l'etichetta.
    """
    if not _ha_un_organizzatore(gara):
        return None
    return db.session.get(User, gara.director_id)


def e_prima_gara(gara: Gara) -> bool:
    """True se la gara è di chi è alla prima gara (e non è una prova)."""
    if gara.is_prova:
        return False
    return e_alla_prima_gara(chi_organizza(gara))


def prime_gare_fra(gare: Iterable[Gara]) -> Set[int]:
    """Gli id delle gare, fra queste, che sono una prima gara.

    Gli organizzatori si caricano in blocco, con una query sola: chiederli
    gara per gara costerebbe una query per organizzatore. Restano nella
    sessione, quindi chi poi mostra il nome (``gara.director``) li trova lì.
    """
    candidate = [g for g in gare if not g.is_prova and _ha_un_organizzatore(g)]
    ids = {g.director_id for g in candidate}
    if not ids:
        return set()
    organizzatori = db.session.query(User).filter(User.id.in_(ids)).all()
    alla_prima = alla_prima_gara_fra(organizzatori)
    return {g.id for g in candidate if g.director_id in alla_prima}


def gare_aperte_di(user_id: int) -> List[Gara]:
    """Le gare singole vere che questo utente organizza e non sono chiuse."""
    return (
        db.session.query(Gara)
        .filter(
            Gara.director_id == user_id,
            Gara.campionato_id.is_(None),
            Gara.is_prova.is_(False),
            Gara.status.notin_(_STATI_CHIUSI),
        )
        .order_by(Gara.id)
        .all()
    )


def gara_che_blocca(user: Optional[User]) -> Optional[Gara]:
    """La gara aperta che impedisce a ``user`` di crearne un'altra, o None.

    Solo chi è alla prima gara ha il limite: `GARE_APERTE_ALLA_PRIMA_GARA`.
    """
    if user is None or not e_alla_prima_gara(user):
        return None
    aperte = gare_aperte_di(user.id)
    if len(aperte) >= GARE_APERTE_ALLA_PRIMA_GARA:
        return aperte[0]
    return None


# ── L'avvio ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class RequisitoDiAvvio:
    """Quanti iscritti servono perché la gara parta, e quanti ce ne sono.

    ``iscritti`` e ``minimo`` sono la coppia del requisito che **ferma** la
    gara, e ``solo_registrati`` dice di quale si tratta:

    * ``True`` — i 3 account veri della prima gara: ``iscritti`` conta i soli
      registrati;
    * ``False`` — il minimo della gara: ``iscritti`` conta tutti gli attivi,
      non registrati compresi.

    Alla prima gara valgono tutti e due: si mostra prima quello che manca, e a
    requisiti soddisfatti il più alto. ``registrati`` e ``attivi`` restano
    sempre distinti, così nessuna schermata confonde i due numeri.
    """

    iscritti: int
    minimo: int
    attivi: int
    prima_gara: bool
    registrati: int = 0
    solo_registrati: bool = False

    @property
    def mancano(self) -> int:
        return max(0, self.minimo - self.iscritti)

    @property
    def bloccato(self) -> bool:
        return self.mancano > 0

    @property
    def non_registrati_esclusi(self) -> int:
        """Quanti iscritti attivi non contano per i 3 della prima gara."""
        return self.attivi - self.registrati if self.solo_registrati else 0


def _iscritti_attivi(gara_id: int):
    return db.session.query(Inscription).filter_by(
        gara_id=gara_id, is_waitlist=False, is_withdrawn=False
    )


def requisito_di_avvio(gara: Gara) -> RequisitoDiAvvio:
    """Il requisito di iscritti per avviare questa gara."""
    minimo_gara = gara.min_participants or 0
    if not e_prima_gara(gara):
        attivi = gara.get_active_inscriptions_count()
        return RequisitoDiAvvio(attivi, minimo_gara, attivi, False, attivi)

    attive = _iscritti_attivi(gara.id).all()
    attivi = len(attive)
    veri = sum(1 for i in attive if conta_per_la_prima_gara(i.user))

    def dei_registrati() -> RequisitoDiAvvio:
        return RequisitoDiAvvio(
            veri, MINIMO_ISCRITTI_PRIMA_GARA, attivi, True, veri, True
        )

    def della_gara() -> RequisitoDiAvvio:
        return RequisitoDiAvvio(attivi, minimo_gara, attivi, True, veri, False)

    if veri < MINIMO_ISCRITTI_PRIMA_GARA:
        return dei_registrati()
    if attivi < minimo_gara:
        return della_gara()
    return (
        della_gara() if minimo_gara > MINIMO_ISCRITTI_PRIMA_GARA else dei_registrati()
    )


__all__ = [
    "GARE_APERTE_ALLA_PRIMA_GARA",
    "GARE_PER_IL_CAMPIONATO",
    "MINIMO_ISCRITTI_PRIMA_GARA",
    "gare_organizzate",
    "puo_creare_un_campionato",
    "RequisitoDiAvvio",
    "STATI_PRIMA_DELL_AVVIO",
    "alla_prima_gara_fra",
    "chi_organizza",
    "conta_per_la_prima_gara",
    "e_alla_prima_gara",
    "e_prima_gara",
    "gara_che_blocca",
    "gare_aperte_di",
    "prime_gare_fra",
    "requisito_di_avvio",
]
