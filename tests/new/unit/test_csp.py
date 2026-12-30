"""La Content-Security-Policy: che cosa il browser può caricare, e da dove."""


def _csp(client) -> str:
    return client.get("/privacy").headers["Content-Security-Policy"]


class TestNessunoStrumentoDiStatistica:
    """Google Analytics è stato tolto il 2026-12-30: partiva senza consenso.

    Il sito non chiede il consenso, quindi nessuna pagina può parlare con un
    servizio di statistica.
    """

    def test_le_pagine_non_lo_caricano(self, client):
        for pagina in ("/", "/privacy", "/auth/login"):
            html = client.get(pagina).get_data(as_text=True)
            assert "googletagmanager" not in html
            assert "gtag(" not in html

    def test_il_browser_parla_solo_con_noi(self, client):
        direttive = [d.strip() for d in _csp(client).split(";")]
        assert "connect-src 'self'" in direttive
        assert "google-analytics" not in _csp(client)


class TestCspFontDelTema:
    """I font del design system 7c devono poter essere caricati.

    `base.html` chiede Manrope e JetBrains Mono a Google Fonts, ma la CSP
    elencava solo i due CDN storici. Il
    browser bloccava il foglio e i woff2, la tipografia cadeva sul fallback
    di sistema su **ogni** pagina e nulla lo segnalava lato server — il
    sintomo somiglia a un design sbagliato, non a un header.

    La CSP è impostata in un `after_request` non condizionato all'ambiente,
    quindi il blocco vale anche in sviluppo.
    """

    def test_style_src_consente_il_foglio_dei_font(self, client):
        assert "fonts.googleapis.com" in _csp(client)

    def test_font_src_consente_i_woff2(self, client):
        font_src = [d for d in _csp(client).split(";") if "font-src" in d]
        assert font_src, "direttiva font-src assente"
        assert "fonts.gstatic.com" in font_src[0]
