"""Il giudizio dopo la gara: chi giudica, cosa si salva, cosa si calcola (ADR-091).

Tre domande, e per ognuna **una funzione sola**:

* chi può giudicare questa gara? → `puo_giudicare` / `chi_puo_giudicare`
  (la notifica alla conclusione e il permesso della route leggono la stessa);
* che voto ha chi organizza, e si può mostrare? → `voto_di_chi_organizza`
  (lo leggono il profilo, la pagina del giudizio e, dopo, la scheda di chi
  organizza nella pagina della gara);
* quante gare ha diretto e quante non sono state disputate? →
  `conto_di_chi_organizza`.

Il voto e il conto **si calcolano e non si salvano**: una media salvata va
tenuta allineata a ogni giudizio, a ogni gara cancellata e a ogni unione di
account, e il giorno che non lo è mostra un numero falso senza errori.

Niente XP, niente gamification, niente ELO: un giudizio non è un'attività di
gioco, e premiarlo inviterebbe a darne a caso.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any, Iterable, List, Optional

from flask import has_request_context, url_for
from flask_babel import gettext as _
from flask_babel import lazy_gettext as _l

from models.base import db, utc_now
from models.competition.models import Gara, Inscription
from models.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from models.giudizio.models import (
    EtichettaGiudizio,
    GaraContesa,
    GiudizioAttivazione,
    GiudizioGara,
)
from models.giudizio.regole import (
    GIUDIZI_PER_MOSTRARE_IL_VOTO,
    ORE_PER_NON_DISPUTATA,
    VOTO_MASSIMO,
    VOTO_MINIMO,
    gara_contesa,
)
from models.match.models import Match, TrioMatch
from models.status_enum import EntityType, GaraStatus, MatchStatus
from models.transaction.manager import transactional
from models.user.models import DirectorAssignment, User

# ── Chi organizza ────────────────────────────────────────────────────────────


def organizzatori_della_gara(gara: Any) -> List[Any]:
    """Chi ha organizzato la gara: i titolari, senza gli amministratori.

    Il titolare è `gara.director_id` in una gara singola e i direttori del
    campionato in una gara di campionato (`direzione_della_gara`). I
    co-direttori aiutano a dirigere ma non hanno organizzato: il voto non va a
    loro. Gli amministratori restano fuori come nella pagina della gara.
    """
    from models.competition.direzione import direzione_della_gara

    return [
        d.utente
        for d in direzione_della_gara(gara)
        if d.titolare and not d.utente.is_admin
    ]


def _gare_organizzate(user_id: int):
    """La condizione SQL «gara di cui `user_id` è titolare».

    Fuori le prove e le gare contestate (ADR-093).
    """
    campionati = db.select(DirectorAssignment.entity_id).where(
        DirectorAssignment.user_id == user_id,
        DirectorAssignment.entity_type == EntityType.CAMPIONATO.value,
    )
    from models.organizzatore.garanzia import condizione_non_contestata

    return db.and_(
        Gara.is_prova.is_(False),
        db.or_(
            db.and_(Gara.campionato_id.is_(None), Gara.director_id == user_id),
            Gara.campionato_id.in_(campionati),
        ),
        # Una gara in attesa di garanzia e poi contestata non vale fra le gare
        # di chi organizza, e i suoi voti non lo fanno diventare garante
        # (ADR-093).
        condizione_non_contestata(),
    )


@dataclass(frozen=True)
class VotoOrganizzatore:
    """Il voto di chi organizza, e se si può mostrare."""

    #: La media dei voti delle sue gare, o None senza giudizi.
    media: Optional[float]
    #: Quanti giudizi con un voto (le segnalazioni non contano).
    giudizi: int

    @property
    def mostrabile(self) -> bool:
        return self.giudizi >= GIUDIZI_PER_MOSTRARE_IL_VOTO

    @property
    def mancano(self) -> int:
        """Quanti giudizi mancano perché il voto si veda (0 se si vede)."""
        return max(0, GIUDIZI_PER_MOSTRARE_IL_VOTO - self.giudizi)

    @property
    def soglia(self) -> int:
        return GIUDIZI_PER_MOSTRARE_IL_VOTO


def voto_di_chi_organizza(user_id: int) -> VotoOrganizzatore:
    """Che voto ha questo organizzatore, e si può mostrare?

    La media dei voti dati alle gare di cui è titolare, gare di prova escluse
    (non si giudicano comunque). Si mostra solo da
    `GIUDIZI_PER_MOSTRARE_IL_VOTO` giudizi in su: chi legge `mostrabile`
    sa se scriverla, chi legge `mancano` sa cosa dire al suo posto.
    """
    media, quanti = db.session.execute(
        db.select(db.func.avg(GiudizioGara.voto), db.func.count(GiudizioGara.id))
        .join(Gara, Gara.id == GiudizioGara.gara_id)
        .where(
            GiudizioGara.non_giocata.is_(False),
            Gara.deleted_at.is_(None),
            _gare_organizzate(user_id),
        )
    ).one()
    return VotoOrganizzatore(
        media=float(media) if media is not None else None, giudizi=int(quanti or 0)
    )


@dataclass(frozen=True)
class ContoOrganizzatore:
    """Le gare di chi organizza, per il profilo."""

    #: Gare concluse di cui è titolare.
    gare_dirette: int
    #: Gare mai avviate, con la data passata da più di `ORE_PER_NON_DISPUTATA`.
    non_disputate: int
    voto: VotoOrganizzatore

    @property
    def ha_organizzato(self) -> bool:
        return bool(self.gare_dirette or self.non_disputate)


def _inizio(gara: Any) -> datetime:
    """Quando comincia la gara: data e ora, mezzanotte se l'ora non c'è."""
    return datetime.combine(gara.date, gara.time or time(0, 0))


def gara_non_disputata(gara: Any, adesso: Optional[datetime] = None) -> bool:
    """True se la gara non è mai partita e la sua data è passata da tempo.

    Una gara annullata non conta: annullarla è il modo onesto di dire che non
    si fa. Data e ora sono quelle scritte dal direttore e il confronto è con
    l'ora UTC: lo scarto di un fuso è piccolo rispetto alla soglia.
    """
    if gara.is_prova or gara.status not in (
        GaraStatus.SETUP.value,
        GaraStatus.INSCRIPTION.value,
    ):
        return False
    adesso = adesso or utc_now()
    return _inizio(gara) + timedelta(hours=ORE_PER_NON_DISPUTATA) < adesso


def conto_di_chi_organizza(
    user_id: int, adesso: Optional[datetime] = None
) -> ContoOrganizzatore:
    """Gare dirette, gare non disputate e voto di chi organizza."""
    gare = (
        db.session.execute(db.select(Gara).where(_gare_organizzate(user_id)))
        .scalars()
        .all()
    )
    return ContoOrganizzatore(
        gare_dirette=sum(1 for g in gare if g.status == GaraStatus.COMPLETED.value),
        non_disputate=sum(1 for g in gare if gara_non_disputata(g, adesso)),
        voto=voto_di_chi_organizza(user_id),
    )


# ── Chi giudica ──────────────────────────────────────────────────────────────


def _giocatori_della_gara(gara_id: int) -> set:
    """Chi ha giocato almeno una partita finita della gara (la X non conta).

    Il trio ha il terzo giocatore solo su `TrioMatch.player3_id`: si leggono
    i tre giocatori dal trio, che una X non è mai.
    """
    giocata = (
        Match.gara_id == gara_id,
        Match.status.in_(MatchStatus.finished_values()),
        db.or_(Match.is_bye.is_(False), Match.is_bye.is_(None)),
    )
    coppie = db.session.execute(
        db.select(Match.player1_id, Match.player2_id).where(*giocata)
    ).all()
    trii = db.session.execute(
        db.select(TrioMatch.player1_id, TrioMatch.player2_id, TrioMatch.player3_id)
        .join(Match, Match.id == TrioMatch.match_id)
        .where(*giocata)
    ).all()
    return {pid for riga in (*coppie, *trii) for pid in riga if pid is not None}


def inizio_del_giudizio() -> Optional[datetime]:
    """Da quando si giudica su questo database, o None.

    Lo scrive la migration che porta il giudizio (`giudizio_attivazione`). Se
    la riga manca — succede solo dove lo schema nasce da `db.create_all()`,
    cioè nei test e nei database dimostrativi — non c'è un confine: conta solo
    che la gara abbia un momento di conclusione registrato.
    """
    return db.session.execute(
        db.select(GiudizioAttivazione.attivato_at).where(GiudizioAttivazione.id == 1)
    ).scalar_one_or_none()


def conclusa_col_giudizio(gara: Any) -> bool:
    """Se la gara si è conclusa dopo l'arrivo del giudizio (decisione del
    2026-12-20): una gara conclusa prima non si giudica.

    Conta il momento della **conclusione** (`gara.completed_at`), non la data
    in calendario. Una gara senza quel momento — concluse prima che la
    colonna esistesse — conta come conclusa prima.
    """
    concl = getattr(gara, "completed_at", None)
    if concl is None:
        return False
    inizio = inizio_del_giudizio()
    return inizio is None or concl >= inizio


def _gara_giudicabile(gara: Any) -> bool:
    return (
        gara.status == GaraStatus.COMPLETED.value
        and not gara.is_prova
        and conclusa_col_giudizio(gara)
    )


def _dirige(user: Any, gara: Any) -> bool:
    from models.competition.direzione import puo_gestire_gara

    return puo_gestire_gara(user, gara.id)


def puo_giudicare(gara: Any, user: Any, giocatori: Optional[set] = None) -> bool:
    """Se `user` può dare un giudizio su `gara` (giudizio già dato o no).

    La gara è conclusa e non di prova; chi giudica è registrato, non dirige
    la gara (né la organizza, né la amministra) e ci ha giocato almeno una
    partita finita. `giocatori` è l'insieme di `_giocatori_della_gara`, se chi
    chiama l'ha già: chi scorre tutti i giocatori non lo ricarica per ognuno.
    """
    if user is None or not getattr(user, "is_authenticated", True):
        return False
    if not _gara_giudicabile(gara):
        return False
    if getattr(user, "is_placeholder", False) or user.is_admin:
        return False
    if giocatori is None:
        giocatori = _giocatori_della_gara(gara.id)
    if user.id not in giocatori:
        return False
    return not _dirige(user, gara)


def chi_puo_giudicare(gara: Any) -> List[int]:
    """Gli id di chi può giudicare la gara: la notifica va a loro."""
    if not _gara_giudicabile(gara):
        return []
    ids = _giocatori_della_gara(gara.id)
    if not ids:
        return []
    utenti = db.session.execute(db.select(User).where(User.id.in_(ids))).scalars()
    return sorted(u.id for u in utenti if puo_giudicare(gara, u, ids))


def giudizio_di(gara_id: int, user_id: Optional[int]) -> Optional[GiudizioGara]:
    """Il giudizio che il giocatore ha dato sulla gara, o None."""
    if not user_id:
        return None
    return db.session.execute(
        db.select(GiudizioGara).where(
            GiudizioGara.gara_id == gara_id, GiudizioGara.user_id == user_id
        )
    ).scalar_one_or_none()


def da_giudicare(gara: Any, user: Any) -> bool:
    """Se il giocatore può giudicare la gara e non l'ha ancora fatto."""
    return puo_giudicare(gara, user) and giudizio_di(gara.id, user.id) is None


def registrati_in_gara(gara: Any) -> set:
    """Gli id di chi era in gara e può smentirla: la base della contesa.

    Gli iscritti effettivi — non chi è rimasto in lista d'attesa o si è
    ritirato prima di giocare — e chi ci ha giocato, anche se un'esclusione ne
    ha cancellato l'iscrizione. Solo registrati, e non chi organizza o dirige.
    """
    ids = {i.user_id for i in Inscription.active_for_gara(gara.id)}
    ids |= _giocatori_della_gara(gara.id)
    utenti = db.session.execute(
        db.select(User).where(User.id.in_(ids), User.is_placeholder.is_(False))
    ).scalars()
    return {u.id for u in utenti if not u.is_admin and not _dirige(u, gara)}


def _e_contesa(gara: Any) -> bool:
    """Se le segnalazioni raccolte bastano a rendere la gara contesa.

    Segnalazioni e registrati si contano sulle stesse persone: chi era in
    lista d'attesa toglie le proprie partite, ma non spegne la gara altrui.
    """
    segnalano = set(
        db.session.execute(
            db.select(GiudizioGara.user_id).where(
                GiudizioGara.gara_id == gara.id, GiudizioGara.non_giocata.is_(True)
            )
        ).scalars()
    )
    registrati = registrati_in_gara(gara)
    return gara_contesa(len(segnalano & registrati), len(registrati))


def _url_del_giudizio(gara_id: int) -> str:
    if has_request_context():
        return url_for("player.giudizio_gara", gara_id=gara_id)
    return f"/player/gara/{gara_id}/giudizio"


def _etichette_valide(etichette: Iterable[Any]) -> List[str]:
    valori = []
    for valore in etichette or []:
        try:
            etichetta = EtichettaGiudizio(str(valore))
        except ValueError:
            raise ValidationError(_("Etichetta sconosciuta: %(v)s", v=str(valore)))
        if etichetta.value not in valori:
            valori.append(etichetta.value)
    return [e.value for e in EtichettaGiudizio if e.value in valori]


class GiudizioService:
    """Scrive i giudizi. Un giudizio dato non si cambia (ADR-091)."""

    @staticmethod
    def _controlla(gara_id: int, user_id: int) -> tuple:
        gara = db.session.get(Gara, gara_id)
        if gara is None:
            raise NotFoundError(_("Gara non trovata"))
        user = db.session.get(User, user_id)
        if not puo_giudicare(gara, user):
            raise PermissionDeniedError(
                _(
                    "Giudica una gara solo chi l'ha giocata, a gara conclusa, "
                    "e non chi la organizza o la dirige."
                )
            )
        if giudizio_di(gara_id, user_id) is not None:
            raise ConflictError(_("Hai già dato il tuo giudizio su questa gara."))
        return gara, user

    @staticmethod
    @transactional(domain="giudizio")
    def giudica(
        gara_id: int, user_id: int, voto: object, etichette: Iterable[Any] = ()
    ) -> GiudizioGara:
        """Registra il voto (1–5 bilie) e le etichette scelte.

        Raises:
            NotFoundError: la gara non esiste
            PermissionDeniedError: chi giudica non può giudicare questa gara
            ConflictError: ha già dato il suo giudizio
            ValidationError: voto fuori scala o etichetta sconosciuta
        """
        try:
            valore = int(str(voto))
        except (TypeError, ValueError):
            raise ValidationError(_("Il voto è un numero da 1 a 5"))
        if isinstance(voto, bool) or not VOTO_MINIMO <= valore <= VOTO_MASSIMO:
            raise ValidationError(_("Il voto è un numero da 1 a 5"))
        scelte = _etichette_valide(etichette)
        GiudizioService._controlla(gara_id, user_id)

        giudizio = GiudizioGara(
            gara_id=gara_id,
            user_id=user_id,
            voto=valore,
            non_giocata=False,
            etichette_json=json.dumps(scelte),
        )
        db.session.add(giudizio)
        db.session.flush()
        return giudizio

    @staticmethod
    @transactional(domain="giudizio")
    def segnala_non_giocata(gara_id: int, user_id: int) -> GiudizioGara:
        """Registra «la gara non si è giocata» — «non ho giocato».

        Quando le segnalazioni bastano (`regole.gara_contesa`) la gara è
        contesa, e lo ricorda `GaraContesa`. Non avvisa nessuno: dal
        2026-12-20 la contestazione agisce da sola (ADR-093, emendamento
        all'ADR-091).

        Sulla gara di chi non è ancora garante la segnalazione è una
        **contestazione**: la può fare ogni iscritto, anche chi non ha giocato
        una partita, e toglie le sue partite dall'ELO e dal suo profilo; alla
        soglia la gara non conta per nessuno. Passata l'attesa l'ELO si
        rigioca da capo (`dopo_una_contestazione`). Sulle altre gare resta un
        fatto senza effetti. Classifiche e podio non si toccano mai.
        """
        from models.organizzatore.garanzia import (
            dopo_una_contestazione,
            puo_contestare,
        )

        gara = db.session.get(Gara, gara_id)
        if gara is None:
            raise NotFoundError(_("Gara non trovata"))
        user = db.session.get(User, user_id)
        if not (puo_giudicare(gara, user) or puo_contestare(gara, user)):
            raise PermissionDeniedError(
                _(
                    "Lo può dire solo chi era iscritto alla gara, a gara "
                    "conclusa, e non chi la organizza o la dirige."
                )
            )
        if giudizio_di(gara_id, user_id) is not None:
            raise ConflictError(_("Hai già dato il tuo giudizio su questa gara."))
        giudizio = GiudizioGara(
            gara_id=gara_id,
            user_id=user_id,
            voto=None,
            non_giocata=True,
            etichette_json="[]",
        )
        db.session.add(giudizio)
        db.session.flush()

        if _e_contesa(gara):
            GiudizioService._apri_la_contesa(gara)
        # Sulla gara che attende la garanzia, passata l'attesa, l'ELO si
        # rigioca senza le partite tolte. Durante l'attesa non c'è niente da
        # disfare: le partite non sono ancora entrate.
        dopo_una_contestazione(gara)
        return giudizio

    @staticmethod
    def _apri_la_contesa(gara: Any) -> None:
        """Scrive che la gara è contesa, una volta sola.

        Lo stato sta su `GaraContesa`, non nel conto delle segnalazioni: il
        conto può scendere e risalire (una riassegnazione cancella un
        giudizio), e una gara contestata non torna valida perché un conto è
        sceso. Fino al 2026-12-20 qui partiva anche un avviso agli
        amministratori: tolto, la contestazione agisce da sola (ADR-093).
        """
        gia = db.session.execute(
            db.select(GaraContesa.id).where(GaraContesa.gara_id == gara.id)
        ).scalar_one_or_none()
        if gia is not None:
            return
        db.session.add(GaraContesa(gara_id=gara.id, avvisata_at=utc_now()))
        db.session.flush()


# ── Notifiche ────────────────────────────────────────────────────────────────


def avvisa_chi_puo_giudicare(gara_id: int) -> int:
    """Alla conclusione della gara: una notifica a chi può giudicarla.

    Nella lingua di chi riceve, niente email e niente push. Torna quante
    notifiche ha creato. Chi ha già giudicato (una gara riaperta e richiusa)
    non riceve un secondo avviso.
    """
    from models.notification.models import NotificationPriority, NotificationType
    from models.notification.services import NotificationService

    gara = db.session.get(Gara, gara_id)
    if gara is None:
        return 0
    nome = gara.display_name
    gia_giudicato = set(
        db.session.execute(
            db.select(GiudizioGara.user_id).where(GiudizioGara.gara_id == gara_id)
        ).scalars()
    )
    create = 0
    for user_id in chi_puo_giudicare(gara):
        if user_id in gia_giudicato:
            continue
        notifica = NotificationService.create_notification(
            user_id=user_id,
            notification_type=NotificationType.GARA_DA_GIUDICARE,
            title=_l("Com'è andata «%(gara)s»?", gara=nome),
            message=_l(
                "La gara è conclusa: dai un voto a come è stata organizzata. "
                "Basta un tocco."
            ),
            priority=NotificationPriority.LOW,
            related_entities={"gara_id": gara_id},
            action_url=_url_del_giudizio(gara_id),
            action_text=_l("Dai il tuo giudizio"),
        )
        if notifica is not None:
            create += 1
    return create


__all__ = [
    "ContoOrganizzatore",
    "GiudizioService",
    "VotoOrganizzatore",
    "avvisa_chi_puo_giudicare",
    "chi_puo_giudicare",
    "conclusa_col_giudizio",
    "conto_di_chi_organizza",
    "da_giudicare",
    "gara_non_disputata",
    "giudizio_di",
    "inizio_del_giudizio",
    "organizzatori_della_gara",
    "puo_giudicare",
    "registrati_in_gara",
    "voto_di_chi_organizza",
]
