# routes/admin/competition/detail.py
"""La pagina di una gara: chi la dirige ne vede una, chi la guarda un'altra.

Che cosa mostrano lo compone `models/pagina_gara/` (ADR-099). Qui restano la
richiesta e gli indirizzi: i parametri della pagina, il passaggio dal giudizio,
i link.
"""

from typing import Any, Dict

from flask import redirect, render_template, request, url_for
from flask_login import current_user

from models import db, Gara
from models.pagina_gara import (
    Lettore,
    giudizio_in_sospeso,
    pagina_del_direttore,
    pagina_di_chi_guarda,
)
from models.status_enum import GaraStatus

from . import competition_bp
from .vetrina import contesto_vetrina, url_pubblica


@competition_bp.route("/<int:gara_id>")
def gara_detail(gara_id):
    """La pagina della gara, uguale per tutti nell'indirizzo."""
    gara = db.get_or_404(Gara, gara_id)
    # La gara può essere già in sessione, letta prima di una scrittura.
    db.session.refresh(gara)
    lettore = Lettore.di(current_user, gara)

    # Due chiamate letterali, non un nome in variabile: l'analisi di
    # raggiungibilita' dei template (`test_no_orphan_templates`) legge il
    # sorgente e non seguirebbe la variabile.
    if lettore.gestisce:
        return render_template(
            "direttore/gara.html",
            **pagina_del_direttore(gara, lettore).contesto(),
            **_indirizzi_per_chi_dirige(gara),
        )

    # Chi ha giocato una gara conclusa e non l'ha ancora giudicata trova prima
    # la pagina del giudizio (ADR-091). La sua croce torna qui con
    # `?giudizio=dopo`, e la pagina della gara lo ricorda con una card.
    if request.args.get("giudizio") != "dopo" and giudizio_in_sospeso(gara, lettore):
        return redirect(url_for("player.giudizio_gara", gara_id=gara_id))

    pagina = pagina_di_chi_guarda(gara, lettore)
    return render_template(
        "gara_detail.html",
        **pagina.contesto(),
        # Dopo un'iscrizione la squadra si chiede subito, in un modale (US-8);
        # a sorteggio fatto non c'e' piu' niente da scegliere.
        chiedi_squadra=bool(
            request.args.get("chiedi_squadra")
            and lettore.iscrizione
            and pagina.squadre_editable
        ),
    )


def _indirizzi_per_chi_dirige(gara: Gara) -> Dict[str, Any]:
    """Il link da condividere e, in preparazione, i passi e la vetrina.

    Una prova non ha link pubblico: da fuori non deve esistere (ADR-058), e il
    template lo spiega al posto del link.
    """
    from .preparazione import passi_della_preparazione

    indirizzi: Dict[str, Any] = {
        "public_invite_url": None if gara.is_prova else url_pubblica(gara)
    }
    # In preparazione il desktop porta in linea i passi e il modulo della
    # vetrina (canvas 1.9).
    if gara.status == GaraStatus.SETUP.value:
        indirizzi["passi"] = passi_della_preparazione(gara)
        if not gara.is_prova:
            indirizzi.update(contesto_vetrina(gara))
    return indirizzi
