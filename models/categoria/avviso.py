"""L'avviso sugli iscritti senza categoria (ADR-049, ADR-095)."""

from flask_babel import gettext as _
from flask_babel import ngettext

from models.categoria.service import CategoriaService
from models.competition.models import Gara, Inscription


def avviso_senza_categoria(gara: Gara) -> str:
    """L'avviso da mostrare prima di avviare il primo turno, o "" se non serve.

    Vive qui e non nel template perché lo usano in due: la pagina, che lo
    stampa al caricamento, e l'endpoint di assegnazione, che lo **ricompone a
    ogni salvataggio**. Il campo salva senza ricaricare, quindi un conteggio
    calcolato una volta sola resterebbe fermo a com'era all'apertura: si
    assegnavano le categorie, si andava ad avviare il turno e l'app diceva
    ancora che mancavano — finché non si ricaricava la pagina.

    Il plurale si risolve qui, dove il numero è noto: comporlo in JavaScript
    darebbe «1 iscritti non hanno».
    """
    if not gara.effective_has_handicap:
        return ""

    if gara.handicap_in_triangoli:
        # Qui non è un avviso ma un blocco: lo dice prima ciò che
        # `handicap_triangoli.verifica_avvio` direbbe dopo.
        mancanze = CategoriaService.mancanze_per_il_vantaggio(gara)
        if not mancanze:
            return ""
        return _(
            "Il turno non partirà: l'handicap in triangoli si calcola dalle "
            "categorie. %(mancanze)s",
            mancanze=" ".join(mancanze),
        )

    senza = CategoriaService.count_senza_categoria(gara.id)
    if not senza:
        return ""

    totale = Inscription.query.filter(
        Inscription.gara_id == gara.id,
        Inscription.is_withdrawn.is_(False),
        Inscription.is_waitlist.is_(False),
    ).count()

    return ngettext(
        "%(num)s iscritto su %(tot)s non ha una categoria: le sue partite non "
        "conteranno per l'Elo. Una categoria data a gara avviata vale per le "
        "partite dei turni successivi.",
        "%(num)s iscritti su %(tot)s non hanno una categoria: le loro partite "
        "non conteranno per l'Elo. Una categoria data a gara avviata vale per "
        "le partite dei turni successivi.",
        senza,
        # `num` lo lega flask_babel dal conteggio: passarlo di nuovo qui
        # solleva «got multiple values for argument 'num'».
        tot=totale,
    )
