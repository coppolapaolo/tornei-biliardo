"""La card per organizzare e l'etichetta «chi organizza» non condividono il msgid.

In italiano «Organizza» vuol dire due cose: l'invito della card nella home del
giocatore («organizza tu») e l'etichetta davanti al nome di chi ha organizzato
una gara. Un msgid si traduce una volta sola, e il progetto non usa
`pgettext`: finché le due cose hanno lo stesso testo, in inglese la card
diceva «ORGANISED BY» sopra il pulsante «Organize a competition». Visto nella
figura `organizza-una-gara` della guida, dicembre 2026.

Il presidio legge i template come testo, perché è lì che nasce il msgid, e il
catalogo inglese, perché è lì che si vede il difetto.
"""

from __future__ import annotations

import re
from pathlib import Path

from babel.messages.pofile import read_po

ROOT = Path(__file__).resolve().parents[3]
CARD = ROOT / "templates" / "components" / "_organizza_una_gara.html"
#: I template dove «Organizza» è l'etichetta davanti a chi ha organizzato.
CHI_ORGANIZZA = [
    ROOT / "templates" / "components" / "_gara_organizza.html",
    ROOT / "templates" / "public" / "vetrina_gara.html",
    ROOT / "templates" / "public" / "vetrina_campionato.html",
]
CATALOGO_EN = ROOT / "translations" / "en" / "LC_MESSAGES" / "messages.po"

_MSGID = re.compile(r"""_\(\s*(['"])(.+?)\1\s*[,)]""")


def _msgid_del_kicker() -> str:
    testo = CARD.read_text(encoding="utf-8")
    riga = re.search(r'class="c7-kicker">(.*?)</div>', testo)
    assert riga, "la card per organizzare non ha più il suo kicker"
    trovato = _MSGID.search(riga.group(1))
    assert trovato, "il kicker della card non passa più da _()"
    return trovato.group(2)


def _msgid_di(percorso: Path) -> set[str]:
    return {m.group(2) for m in _MSGID.finditer(percorso.read_text(encoding="utf-8"))}


def test_il_kicker_della_card_ha_un_msgid_suo():
    kicker = _msgid_del_kicker()
    for percorso in CHI_ORGANIZZA:
        assert kicker not in _msgid_di(percorso), (
            f"«{kicker}» è anche in {percorso.relative_to(ROOT)}, dove vuol dire "
            "«organizzato da»: in inglese la card lo direbbe."
        )


def test_in_inglese_il_kicker_invita_e_non_attribuisce():
    kicker = _msgid_del_kicker()
    with CATALOGO_EN.open("rb") as f:
        catalogo = read_po(f)
    voce = catalogo.get(kicker)
    assert (
        voce is not None and voce.string and not voce.fuzzy
    ), f"«{kicker}» non è tradotto in inglese"
    assert " by" not in str(voce.string).lower(), (
        f"in inglese il kicker dice «{voce.string}»: è l'etichetta di chi "
        "ha organizzato, non l'invito a organizzare"
    )
