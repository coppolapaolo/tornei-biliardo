"""`models/pagina_gara/`: le sezioni, chi legge, e i nomi che i template usano."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Set

import pytest
from flask_login import AnonymousUserMixin
from jinja2 import meta

from models.pagina_gara import Lettore, pagina_del_direttore, pagina_di_chi_guarda
from models.pagina_gara.sezione import Sezione
from tests.new.integration.test_turno_aspetta_x_ed_esercizi import _gara

pytestmark = pytest.mark.integration


@dataclass(frozen=True)
class _Interna(Sezione):
    tavoli: int


@dataclass(frozen=True)
class _Pagina(Sezione):
    titolo: str
    interna: _Interna


@dataclass(frozen=True)
class _PaginaConUnDoppione(Sezione):
    tavoli: int
    interna: _Interna


def test_le_sezioni_si_aprono_sullo_stesso_piano():
    pagina = _Pagina(titolo="Gara", interna=_Interna(tavoli=3))
    assert pagina.contesto() == {"titolo": "Gara", "tavoli": 3}


def test_lo_stesso_nome_in_due_sezioni_e_un_errore():
    """Altrimenti una delle due sparirebbe dalla pagina senza dirlo."""
    with pytest.raises(ValueError, match="tavoli"):
        _PaginaConUnDoppione(tavoli=1, interna=_Interna(tavoli=3)).contesto()


def test_chi_legge(db_session, isolated_admin_user, isolated_players):
    gara, direttore, iscritti = _gara(db_session, giocatori=4, turni=1)

    ospite = Lettore.di(AnonymousUserMixin(), gara)
    assert (ospite.id, ospite.gestisce, ospite.iscrizione) == (None, False, None)

    iscritto = Lettore.di(iscritti[0], gara)
    assert not iscritto.gestisce
    assert iscritto.iscrizione.user_id == iscritti[0].id

    di_passaggio = Lettore.di(isolated_players[0], gara)
    assert (di_passaggio.gestisce, di_passaggio.iscrizione) == (False, None)

    assert Lettore.di(direttore, gara).gestisce
    admin = Lettore.di(isolated_admin_user, gara)
    assert admin.gestisce and admin.e_admin


def _nomi_letti(app, template: str) -> Set[str]:
    """I nomi che il template e quelli che include prendono dal contesto."""
    ambiente = app.jinja_env
    letti: Set[str] = set()
    visti: Set[str] = set()
    da_vedere = [template]
    while da_vedere:
        nome = da_vedere.pop()
        if nome in visti:
            continue
        visti.add(nome)
        albero = ambiente.parse(ambiente.loader.get_source(ambiente, nome)[0])
        letti |= meta.find_undeclared_variables(albero)
        da_vedere += [t for t in meta.find_referenced_templates(albero) if t]
    return letti


@pytest.mark.parametrize(
    "componi, template, dirige",
    [
        (pagina_del_direttore, "direttore/gara.html", True),
        (pagina_di_chi_guarda, "gara_detail.html", False),
    ],
)
def test_ogni_campo_della_pagina_serve_a_un_template(
    app, db_session, componi, template, dirige
):
    """Un campo che nessuno legge costa una query a ogni apertura."""
    gara, direttore, iscritti = _gara(db_session, giocatori=4, turni=1)
    lettore = Lettore.di(direttore if dirige else iscritti[0], gara)
    # `is_ssr_phase` sta nella sezione comune e lo legge solo chi guarda;
    # `has_ssr_data` solo chi dirige.
    comuni = {"is_ssr_phase", "has_ssr_data"}

    with app.test_request_context():
        campi = set(componi(gara, lettore).contesto())

    assert campi - _nomi_letti(app, template) - comuni == set()
