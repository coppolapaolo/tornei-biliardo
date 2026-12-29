"""I template compilati restano su disco, e cambiano quando cambia il codice."""

from __future__ import annotations

from pathlib import Path

import pytest
from flask import Flask
from jinja2 import DictLoader, Environment

from utils import cache_dei_template
from utils.cache_dei_template import CacheDeiTemplate, tieni_i_template_compilati

pytestmark = pytest.mark.unit


def _pagina(cartella: Path, versione: str, filtro) -> str:
    """Quello che scrive un processo appena partito."""
    ambiente = Environment(
        loader=DictLoader({"pagina.html": "{{ 'ciao'|saluta }}"}),
        bytecode_cache=CacheDeiTemplate(cartella, versione),
    )
    ambiente.filters["saluta"] = filtro
    return ambiente.get_template("pagina.html").render()


def test_un_processo_nuovo_trova_il_template_gia_compilato(tmp_path):
    _pagina(tmp_path, "commit-a", str.upper)
    (compilato,) = tmp_path.iterdir()
    prima = compilato.stat().st_mtime_ns

    _pagina(tmp_path, "commit-a", str.upper)

    assert compilato.stat().st_mtime_ns == prima


def test_un_filtro_corretto_si_vede_anche_se_il_template_e_lo_stesso(tmp_path):
    """Jinja calcola i filtri sulle costanti quando traduce."""
    assert _pagina(tmp_path, "commit-a", str.upper) == "CIAO"

    assert _pagina(tmp_path, "commit-b", str.title) == "Ciao"
    assert len(list(tmp_path.iterdir())) == 1


def test_senza_disco_la_pagina_esce_lo_stesso(tmp_path):
    assert _pagina(tmp_path / "non_esiste", "commit-a", str.upper) == "CIAO"


def test_senza_il_commit_la_cache_resta_spenta(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_dei_template, "_commit", lambda _radice: None)
    app = Flask(__name__, instance_path=str(tmp_path / "instance"))

    tieni_i_template_compilati(app)

    assert app.jinja_env.bytecode_cache is None
    assert not (tmp_path / "instance").exists()


def test_l_app_tiene_i_template_nella_cartella_dell_istanza(tmp_path, monkeypatch):
    monkeypatch.setattr(cache_dei_template, "_commit", lambda _radice: "commit-a")
    app = Flask(__name__, instance_path=str(tmp_path / "instance"))

    tieni_i_template_compilati(app)

    assert isinstance(app.jinja_env.bytecode_cache, CacheDeiTemplate)
    assert (tmp_path / "instance" / "template_compilati").is_dir()
