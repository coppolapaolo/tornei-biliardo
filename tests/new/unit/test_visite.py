"""Dalle righe del registro alle visite (ADR-126)."""

from __future__ import annotations

import gzip
from datetime import date, datetime, timedelta

import pytest

from models.grafici.nastri import ALTEZZA, nastri
from models.visite.conteggio import conta_visite
from models.visite.pagine import Pagina, lettore_di_pagine
from models.visite.provenienza import Provenienza, provenienza_di
from models.visite.registro import Richiesta, file_del_registro, leggi_riga

IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) Safari/604.1"
ALLE_DIECI = datetime(2026, 12, 29, 9)


def _r(minuto=0, percorso="/", ip="1.1.1.1", **campi) -> Richiesta:
    valori = dict(
        quando=ALLE_DIECI + timedelta(minutes=minuto),
        ip=ip,
        metodo="GET",
        percorso=percorso,
        da=None,
        stato=200,
        referer="-",
        agente=IPHONE,
        secondi=0.1,
    )
    return Richiesta(**{**valori, **campi})


def _quante(richieste, app) -> int:
    conti = conta_visite(richieste, lettore_di_pagine(app), "www.torneibiliardo.it")
    return sum(sum(c.values()) for c in conti.values())


def test_una_riga_come_la_scrive_il_server():
    riga = (
        '10.0.0.1 - - [30/Dec/2026:12:03:04 +0000] "GET /gara/3?da=qr&x=1 HTTP/1.1" '
        f'200 3975 "https://www.google.com/" "{IPHONE}" "93.1.2.3" response-time=0.099'
    )
    r = leggi_riga(riga)
    assert r is not None
    assert (r.quando, r.ip) == (datetime(2026, 12, 30, 12, 3, 4), "93.1.2.3")
    assert (r.percorso, r.da, r.stato, r.secondi) == ("/gara/3", "qr", 200, 0.099)


def test_l_ora_si_porta_in_utc():
    riga = (
        '1.1.1.1 - - [30/Dec/2026:00:30:00 +0100] "GET / HTTP/1.1" '
        f'200 1 "-" "{IPHONE}" "-"'
    )
    r = leggi_riga(riga)
    assert r is not None
    assert r.quando == datetime(2026, 12, 29, 23, 30)
    assert (r.ip, r.secondi) == ("1.1.1.1", None)


@pytest.mark.parametrize(
    "riga",
    [
        "",
        "righe a caso",
        '1.1.1.1 - - [30/Dec/2026:12:00:00 +0000] "\\x16\\x03\\x01" 400 0 "-" "-" "-"',
        '1.1.1.1 - - [boh] "GET / HTTP/1.1" 200 1 "-" "x" "-"',
        '1.1.1.1 - - [30/Dec/2026:12:00:00 +0000] "GET //[x HTTP/1.1" 200 1 "-" "x"',
    ],
)
def test_le_righe_storte_si_saltano(riga):
    assert leggi_riga(riga) is None


def test_i_file_dal_piu_vecchio(tmp_path):
    for nome in ("a.log", "a.log.1", "a.log.2.gz", "a.log.10.gz", "a.log.bak"):
        (tmp_path / nome).write_bytes(gzip.compress(b"") if "gz" in nome else b"")
    nomi = [f.name for f in file_del_registro(tmp_path / "a.log")]
    assert nomi == ["a.log.10.gz", "a.log.2.gz", "a.log.1", "a.log"]


@pytest.mark.parametrize(
    "da, referer, attesa",
    [
        ("qr", "https://www.google.com/", Provenienza.QR),
        ("condiviso", "-", Provenienza.CONDIVISO),
        ("inventato", "-", Provenienza.DIRETTA),
        (None, "-", Provenienza.DIRETTA),
        (None, "https://www.torneibiliardo.it/garas", Provenienza.DIRETTA),
        (None, "https://web.whatsapp.com/", Provenienza.DIRETTA),
        (None, "https://www.google.it/", Provenienza.MOTORE),
        (None, "https://l.facebook.com/l.php", Provenienza.SOCIAL),
        (None, "https://t.co/x", Provenienza.SOCIAL),
        (None, "https://forum.example/t", Provenienza.ALTRO_SITO),
        (None, "http://[storto", Provenienza.DIRETTA),
    ],
)
def test_da_dove_si_viene(da, referer, attesa):
    assert provenienza_di(da, referer, "www.torneibiliardo.it") is attesa


def test_mezz_ora_di_silenzio_fa_una_visita_nuova(app):
    with app.app_context():
        assert _quante([_r(0), _r(20), _r(50)], app) == 1
        assert _quante([_r(0), _r(31)], app) == 2
        assert _quante([_r(0), _r(1, ip="2.2.2.2")], app) == 2


@pytest.mark.parametrize(
    "agente", ["Googlebot/2.1", "WhatsApp/2.23", "facebookexternalhit/1.1", "-", ""]
)
def test_i_programmi_non_sono_visite(app, agente):
    with app.app_context():
        assert _quante([_r(agente=agente)], app) == 0


@pytest.mark.parametrize("dopo", ["/dashboard", "/sse/poll/user/3"])
def test_chi_ha_un_account_non_conta(app, dopo):
    with app.app_context():
        assert _quante([_r(0), _r(1, dopo)], app) == 0


def test_chi_si_registra_ed_entra_conta(app):
    with app.app_context():
        richieste = [_r(0), _r(1, "/auth/register"), _r(4, "/dashboard")]
        assert _quante(richieste, app) == 1


def test_file_errori_e_rinvii_non_aprono_una_visita(app):
    with app.app_context():
        richieste = [
            _r(0, "/static/css/x.css"),
            _r(0, stato=404),
            _r(0, stato=302),
            _r(0, metodo="POST"),
        ]
        assert _quante(richieste, app) == 0


def test_di_un_indirizzo_segreto_resta_solo_la_pagina(app):
    with app.app_context():
        pagina = lettore_di_pagine(app)("/auth/reset-password/un-codice-segreto")
        assert pagina == Pagina("auth.reset_password")


def test_il_giorno_e_quello_italiano(app):
    with app.app_context():
        tardi = _r(quando=datetime(2026, 12, 29, 23, 30))
        conti = conta_visite([tardi], lettore_di_pagine(app), "")
        assert list(conti) == [date(2026, 12, 30)]


def test_i_nastri_riempiono_le_sponde():
    n = nastri({("a", "x"): 6, ("b", "x"): 1, ("b", "y"): 3}, ["x", "y", "z"])
    assert [(s.cosa, s.quanti) for s in n.origini] == [("a", 6), ("b", 4)]
    assert [(s.cosa, s.quanti) for s in n.destinazioni] == [("x", 7), ("y", 3)]
    for sponde in (n.origini, n.destinazioni):
        assert sum(s.altezza for s in sponde) == pytest.approx(ALTEZZA - 20)
        assert sponde[-1].y + sponde[-1].altezza <= ALTEZZA + 0.01


def test_nastri_senza_visite():
    assert nastri({}, ["x"]).nastri == []
