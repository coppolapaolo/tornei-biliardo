#!/usr/bin/env python
"""I disegni degli esercizi del dataset dimostrativo, fatti col disegnatore.

Il catalogo mostra i disegni **visti da vicino** (ADR-115), e per farlo legge la
scena: con delle foto al loro posto la guida mostrerebbe un'app diversa da
quella che si usa. Le scene stanno qui; le immagini, generate dal disegnatore
vero, stanno in `scripts/help_docs/disegni/` e il seed le copia fra i
caricamenti, che nel repository non ci sono.

Cambiata una scena, si rigenerano le immagini con l'app accesa:

    python scripts/help_docs/disegni.py --base-url http://127.0.0.1:5099
"""

from __future__ import annotations

import argparse
import base64
from pathlib import Path
from typing import Any, Dict, List, Tuple

CARTELLA = Path(__file__).resolve().parent / "disegni"

Voce = Dict[str, Any]


def _bilia(quale: str, x: int, y: int) -> Voce:
    return {
        "id": f"b-{quale}-{x}-{y}",
        "type": "ball",
        "ball": quale,
        "x": x,
        "y": y,
    }


def _tiro(battente: Tuple[int, int], mira: Tuple[int, int]) -> List[Voce]:
    """La battente e il tiro che parte da lei."""
    bilia = _bilia("cue", *battente)
    return [
        bilia,
        {
            "id": "tiro",
            "type": "shot",
            "cueId": bilia["id"],
            "aim": {"x": mira[0], "y": mira[1]},
            "tip": {"x": 0, "y": 0.4},
            "elev": 0,
            "force": 30,
            "showPost": True,
            "showObj": True,
            "showStick": True,
            "showCard": True,
            "showAngle": False,
        },
    ]


def _scena(*voci: Voce) -> Dict[str, Any]:
    return {
        "v": 4,
        "title": "",
        "orient": "h",
        "cloth": "blu",
        "ballScale": 1,
        "items": list(voci),
        "frame": None,
    }


#: Il bersaglio dell'esercizio colpo per colpo, nelle coordinate del
#: disegnatore (1 diamante = 100 unità, panno 800 × 400). Tre anelli da mezzo
#: diamante: 3 punti al centro, poi 2 e 1. Da qui discende anche il punteggio
#: massimo della prova — vedi `_create_challenges` nel seed.
BERSAGLIO: Voce = {
    "type": "target",
    "id": "t1",
    "x": 600,
    "y": 200,
    "step": 50,
    "values": [3, 2, 1],
}

_SERIE = [(500, 12), (600, 12), (700, 12), (787, 100), (787, 300)]
_SERIE += [(700, 388), (600, 388), (400, 100)]
_SPARSE = [(3, 200, 50), (5, 599, 350), (7, 640, 120), (9, 130, 300)]

#: Per ogni esercizio, dal nome del file: la scena che lo disegna.
SCENE: Dict[str, Dict[str, Any]] = {
    "spot-shot-rally": _scena(_bilia("1", 330, 208), *_tiro((170, 278), (309, 217))),
    "serie-da-otto": _scena(
        *[_bilia(str(n), x, y) for n, (x, y) in enumerate(_SERIE, start=1)],
        *_tiro((375, 174), (394, 121)),
    ),
    "ferma-nel-cerchio": _scena(
        *[_bilia(str(n), 1 + 50 * n, 199) for n in range(1, 5)],
        *_tiro((101, 273), (56, 221)),
    ),
    "stop-nel-bersaglio": _scena(
        BERSAGLIO, _bilia("1", 470, 200), *_tiro((250, 200), (449, 200))
    ),
    "kicking-madness": _scena(
        *[_bilia(str(n), x, y) for n, x, y in _SPARSE],
        *_tiro((310, 138), (438, 12)),
    ),
    "stop-shot": _scena(_bilia("2", 200, 100), *_tiro((310, 200), (215, 114))),
    "tiro-lungo-di-sponda": _scena(
        _bilia("3", 620, 388), *_tiro((180, 250), (601, 378))
    ),
}


def disegna(base_url: str) -> None:
    """Rifà le immagini, aprendo ogni scena nel disegnatore."""
    from playwright.sync_api import sync_playwright

    from capture_screenshots import _launch_chromium

    CARTELLA.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = _launch_chromium(playwright)
        pagina = browser.new_page()
        pagina.goto(f"{base_url}/debug/login/Luca Bianchi")
        pagina.goto(f"{base_url}/challenges/builder", wait_until="networkidle")
        for nome, scena in SCENE.items():
            contenuto = pagina.evaluate(
                """scena => new Promise(fatto => {
                    DrillBuilder.load(scena);
                    DrillBuilder.png(2, blob => {
                        const lettore = new FileReader();
                        lettore.onload = () => fatto(lettore.result);
                        lettore.readAsDataURL(blob);
                    });
                })""",
                scena,
            )
            dati = base64.b64decode(contenuto.split(",", 1)[1])
            (CARTELLA / f"{nome}.jpg").write_bytes(dati)
            print(f"  {nome}.jpg")
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True)
    disegna(parser.parse_args().base_url)
