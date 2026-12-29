"""La fine di una sfida: com'è finita, com'è andata, e che cosa resta da fare."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from flask_babel import gettext as _
from flask_babel import ngettext

from models.grafici.altalena import Altalena, Passo, altalena
from models.individual_match.match_models import IndividualMatch, IndividualRack
from models.partite.conteggio import Esiti
from models.rating.models import RatingSystem
from models.rating.storia import elo_della_sfida
from models.sfide.segno import col_segno
from models.sfide.testa_a_testa import partite_fra
from models.statistiche.partite import esiti
from models.status_enum import MatchStatus
from models.user.models import User

#: Quante partite precedenti si ricordano accanto al risultato.
PRECEDENTI = 5


@dataclass(frozen=True)
class FinePartita:
    altro: User
    miei: int
    suoi: int
    #: ``won``, ``lost`` o ``tie``.
    esito: str
    #: Tocca a me dire se il risultato è giusto.
    da_firmare: bool
    #: Ho firmato e manca l'altro.
    in_attesa: bool
    #: Quanto si è mosso il mio Elo; ``None`` se la sfida non l'ha mosso.
    elo: Optional[int]
    altalena: Optional[Altalena]
    racconto: Optional[str]
    #: Il conto fra i due senza questa sfida, e come sono finite le ultime,
    #: dalla più vecchia.
    fra_voi: Esiti
    precedenti: List[str]

    @property
    def elo_scritto(self) -> str:
        return col_segno(self.elo or 0)


def fine_di(sfida: IndividualMatch, user_id: int) -> Optional[FinePartita]:
    """La fine vista da uno dei due giocatori; ``None`` se si gioca ancora."""
    altro = sfida.get_opponent(user_id)
    if altro is None or not _e_giocata(sfida):
        return None
    firmata = sfida.decision_of(user_id) is not None
    aperta = sfida.status == MatchStatus.IN_PROGRESS
    # La partita segnata da un terzo ha la sua card, con le sue parole (ADR-084).
    da_noi = aperta and not sfida.is_scored_by_third_party
    vinti = triangoli_di(sfida, user_id)
    prima = [
        voce
        for voce in partite_fra(user_id, altro.id)
        if (voce.source, voce.match_id) != ("individual", sfida.id)
    ]
    miei, suoi = sfida.get_user_score(user_id), sfida.get_user_score(altro.id)
    return FinePartita(
        altro=altro,
        miei=miei,
        suoi=suoi,
        # Finché mancano le firme il vincitore non è scritto: lo dice il
        # punteggio. Dopo un forfait è il contrario.
        esito=_dal_punteggio(miei, suoi) if aperta else sfida.outcome_for(user_id),
        da_firmare=da_noi and not firmata,
        in_attesa=da_noi and firmata,
        elo=elo_della_sfida(user_id, sfida.id, RatingSystem.ELO_GLOBAL),
        altalena=altalena(_passi(sfida, user_id, altro.username)) if vinti else None,
        racconto=racconto(vinti, altro.username),
        fra_voi=esiti(prima),
        precedenti=[voce.outcome for voce in reversed(prima[:PRECEDENTI])],
    )


def _e_giocata(sfida: IndividualMatch) -> bool:
    """Finita, o arrivata alla distanza e in attesa delle firme.

    Senza distanza la sfida è «pronta» dal primo triangolo: lì finisce quando
    qualcuno firma. E finché il referto TPA è aperto decide lui (ADR-044).
    """
    if MatchStatus.is_finished(sfida.status.value):
        return True
    if sfida.is_played_awaiting_confirmation:
        return True
    referto = getattr(sfida, "tpa_referto", None)
    return (
        sfida.distance is not None
        and sfida.is_ready_for_validation()
        and not sfida.is_scored_by_third_party
        and (referto is None or referto.is_closed)
    )


def _dal_punteggio(miei: int, suoi: int) -> str:
    if miei == suoi:
        return "tie"
    return "won" if miei > suoi else "lost"


def triangoli_di(sfida: IndividualMatch, user_id: int) -> List[bool]:
    """Chi ha vinto ogni triangolo, in ordine: vero se ``user_id``.

    Vuoto quando i triangoli non raccontano il risultato: a set il punteggio
    conta i set, e dopo un forfait il vincitore ne ha più di quanti ne ha vinti.
    """
    vinti = [rack.winner_id == user_id for rack in _in_ordine(sfida)]
    contati = (sum(vinti), len(vinti) - sum(vinti))
    punteggio = (
        sfida.get_user_score(user_id),
        sfida.get_user_score(sfida.opponent_of(user_id) or 0),
    )
    return vinti if not sfida.is_multi_set and contati == punteggio else []


def _in_ordine(sfida: IndividualMatch) -> List[IndividualRack]:
    return sorted(
        (rack for rack in sfida.racks if not rack.is_deleted),
        key=lambda rack: rack.rack_number,
    )


def _passi(sfida: IndividualMatch, user_id: int, altro: str) -> List[Passo]:
    passi: List[Passo] = []
    miei = suoi = 0
    for numero, rack in enumerate(_in_ordine(sfida), start=1):
        mio = rack.winner_id == user_id
        miei, suoi = miei + mio, suoi + (not mio)
        testo = _(
            "Triangolo %(numero)s: %(chi)s, %(punteggio)s",
            numero=numero,
            chi=_("tu") if mio else altro,
            punteggio=f"{miei}–{suoi}",
        )
        if rack.is_run_out:
            colpo = _("break and run") if rack.is_break_and_run else _("runout")
            testo = f"{testo}, {colpo}"
        passi.append((1 if mio else -1, testo))
    return passi


def racconto(vinti: Sequence[bool], altro: str) -> Optional[str]:
    """La partita in una frase: rimonta, volata finale, o sempre in testa."""
    if not vinti:
        return None
    parziali = [(0, 0)]
    for mio in vinti:
        miei, suoi = parziali[-1]
        parziali.append((miei + mio, suoi + (not mio)))
    miei, suoi = parziali[-1]
    if miei == suoi:
        return _("Finita in parità.")
    ho_vinto = miei > suoi

    peggiore = min(parziali, key=lambda p: (p[0] - p[1]) * (1 if ho_vinto else -1))
    if abs(peggiore[0] - peggiore[1]) >= 2 and (peggiore[0] < peggiore[1]) == ho_vinto:
        quando = f"{peggiore[0]}–{peggiore[1]}"
        if ho_vinto:
            return _("Eri sotto %(punteggio)s e l'hai ribaltata.", punteggio=quando)
        return _(
            "Eri avanti %(punteggio)s, poi %(name)s l'ha ribaltata.",
            punteggio=quando,
            name=altro,
        )

    pari = max(i for i, (mio, suo) in enumerate(parziali) if mio == suo)
    if pari == 0:
        if ho_vinto:
            return _("Sempre avanti tu.")
        return _("Sempre avanti %(name)s.", name=altro)
    quando = f"{parziali[pari][0]}–{parziali[pari][1]}"
    volata = vinti[pari:]
    if len(volata) == 1:
        return _("Decisa dall'ultimo triangolo, sul %(punteggio)s.", punteggio=quando)
    if len(set(volata)) > 1:
        return _("Siete stati pari fino al %(punteggio)s.", punteggio=quando)
    if ho_vinto:
        return ngettext(
            "Dal %(punteggio)s hai chiuso con %(num)d triangolo di fila.",
            "Dal %(punteggio)s hai chiuso con %(num)d triangoli di fila.",
            len(volata),
            punteggio=quando,
        )
    return ngettext(
        "Dal %(punteggio)s %(name)s ha chiuso con %(num)d triangolo di fila.",
        "Dal %(punteggio)s %(name)s ha chiuso con %(num)d triangoli di fila.",
        len(volata),
        punteggio=quando,
        name=altro,
    )
