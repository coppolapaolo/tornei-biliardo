"""CSS e JS a un indirizzo che cambia col contenuto (`utils/asset.py`, ADR-124).

In produzione `/static/` non porta `Cache-Control`: il browser ogni poche ore
richiedeva i fogli di stile, e la pagina aspettava la risposta.
"""

from __future__ import annotations

import gzip
import os
import re
from pathlib import Path

import pytest

from utils.asset import PER_UN_ANNO, Assets

RADICE = Path(__file__).resolve().parents[3]
TEMPLATES = RADICE / "templates"


@pytest.fixture
def static(tmp_path):
    (tmp_path / "css").mkdir()
    (tmp_path / "uploads").mkdir()
    (tmp_path / "css" / "x.css").write_text("/* perché */\na { color: red }\n")
    (tmp_path / "uploads" / "foto.css").write_text("a{}")
    return tmp_path


class TestLIndirizzo:
    def test_non_cambia_se_il_file_non_cambia(self, static):
        file = static / "css" / "x.css"
        prima = Assets(static).indirizzo("css/x.css")
        os.utime(file, ns=(1, 1))
        assert Assets(static).indirizzo("css/x.css") == prima

    def test_cambia_col_contenuto_anche_ad_app_avviata(self, static):
        assets = Assets(static)
        prima = assets.indirizzo("css/x.css")
        file = static / "css" / "x.css"
        file.write_text("a { color: blue }")
        os.utime(file, ns=(1, 1))
        assert assets.indirizzo("css/x.css") != prima

    @pytest.mark.parametrize("nome", ["css/non-c-e.css", "uploads/foto.css"])
    def test_un_nome_sbagliato_si_vede_subito(self, static, nome):
        with pytest.raises(KeyError):
            Assets(static).indirizzo(nome)


class TestLaRisposta:
    @staticmethod
    def _indirizzo(app, nome="css/theme-7c.css"):
        return app.jinja_env.globals["asset"](nome)

    @pytest.mark.parametrize(
        ("nome", "tipo"),
        [("css/theme-7c.css", "text/css"), ("js/polling.js", "javascript")],
    )
    def test_si_tiene_un_anno(self, app, client, nome, tipo):
        risposta = client.get(self._indirizzo(app, nome))
        assert risposta.status_code == 200
        assert tipo in risposta.headers["Content-Type"]
        assert risposta.headers["Cache-Control"] == PER_UN_ANNO

    def test_con_l_impronta_di_ieri_arriva_il_file_di_oggi_e_non_si_tiene(self, client):
        """Una pagina aperta prima di un aggiornamento resta vestita."""
        risposta = client.get("/asset/vecchia/css/theme-7c.css")
        assert risposta.status_code == 200
        assert risposta.headers["Cache-Control"] == "no-store"

    def test_compresso_solo_per_chi_lo_sa_leggere(self, app, client):
        indirizzo = self._indirizzo(app)
        intero = client.get(indirizzo)
        compresso = client.get(indirizzo, headers={"Accept-Encoding": "gzip, br"})
        assert "Content-Encoding" not in intero.headers
        assert compresso.headers["Content-Encoding"] == "gzip"
        assert gzip.decompress(compresso.data) == intero.data
        assert int(compresso.headers["Content-Length"]) == len(compresso.data)

    def test_senza_commenti_ma_con_i_calcoli_interi(self, app, client):
        """In `calc()` gli spazi intorno a `+` e `-` sono parte della sintassi."""
        foglio = client.get(self._indirizzo(app)).get_data(as_text=True)
        assert "/*" not in foglio
        assert not re.search(r"calc\([^;{}]*\)[+-]\S", foglio)

    @pytest.mark.parametrize(
        "percorso",
        [
            "/asset/x/css/non-c-e.css",
            "/asset/x/../config.py",
            "/asset/x/css/../../config.py",
            "/asset/",
            "/asset/x",
        ],
    )
    def test_non_esce_dalle_cartelle(self, client, percorso):
        assert client.get(percorso).status_code == 404


class TestOgniTemplateUsaAsset:
    """Incidente 2026-09-21: il disegnatore rifatto e' arrivato in produzione
    col foglio nuovo sul server e quello vecchio nei browser."""

    def test_nessun_css_o_js_citato_da_static(self):
        vietato = re.compile(r"""filename\s*=\s*['"](?:css|js)/|/static/(?:css|js)/""")
        trovati = [
            f"{file.relative_to(TEMPLATES)}:{numero}"
            for file in TEMPLATES.rglob("*.html")
            for numero, riga in enumerate(file.read_text("utf-8").splitlines(), 1)
            if vietato.search(riga)
        ]
        assert trovati == []

    def test_ogni_file_citato_esiste(self):
        assets = Assets(RADICE / "static")
        nomi = {
            nome
            for file in TEMPLATES.rglob("*.html")
            for nome in re.findall(
                r"""\basset\(\s*['"]([^'"]+)['"]""", file.read_text("utf-8")
            )
        }
        assert len(nomi) >= 20
        for nome in nomi:
            assert assets.indirizzo(nome)
