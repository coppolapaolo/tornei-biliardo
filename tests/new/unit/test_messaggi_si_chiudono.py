"""Regressione: la «x» dei messaggi in cima alla pagina non chiudeva niente.

`data-bs-dismiss="alert"` dice a Bootstrap di togliere il più vicino antenato
con classe `alert`. Il riquadro aveva solo le classi del design system 7c,
quindi Bootstrap non trovava nulla da chiudere, per nessun tono di messaggio.
"""

from html.parser import HTMLParser

import pytest

VOID_TAGS = frozenset(
    "area base br col embed hr img input link meta source wbr".split()
)


class _DismissTargets(HTMLParser):
    """Per ogni «x» di un messaggio, le classi del riquadro che chiuderà."""

    def __init__(self) -> None:
        super().__init__()
        self._open: list[tuple[str, set[str]]] = []
        self.targets: list[set[str] | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if attributes.get("data-bs-dismiss") == "alert":
            self.targets.append(
                next(
                    (css for _, css in reversed(self._open) if "alert" in css),
                    None,
                )
            )
        if tag not in VOID_TAGS:
            self._open.append((tag, set((attributes.get("class") or "").split())))

    def handle_endtag(self, tag: str) -> None:
        while self._open and self._open.pop()[0] != tag:
            pass


@pytest.mark.parametrize("category", ["success", "error", "warning", "info"])
def test_la_x_chiude_il_riquadro_del_messaggio(client, category):
    with client.session_transaction() as session:
        session["_flashes"] = [(category, "Simulate 3 partite del turno 3")]

    parser = _DismissTargets()
    parser.feed(client.get("/privacy").get_data(as_text=True))

    assert len(parser.targets) == 1
    target = parser.targets[0]
    assert target is not None, "la x non ha un riquadro `.alert` da chiudere"
    assert f"c7-flash--{category}" in target
