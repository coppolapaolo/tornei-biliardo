"""Genera le tavole della home B (casi), della posizione e dell'organizzare.

Ogni tavola e' una pagina .dc.html a 390px; i frammenti comuni (testata, mappa,
righe) stanno qui una volta sola, cosi' i casi restano identici dove devono.
"""

import pathlib
import sys

OUT = pathlib.Path(sys.argv[1])

PAGE = """<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<title>@TITLE@</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Manrope:wght@500;600;700;800&display=swap">
<style>
body{margin:0}
a{color:inherit;text-decoration:none}
</style>
</helmet>
<div style="width: @W@px; min-height: @MINH@px; box-sizing: border-box; background: #E4E8E7; color: #1B2124; font-family: Manrope, system-ui, sans-serif">
@BODY@
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{"$preview":{"width":@W@,"height":@MINH@}}'>
class Component extends DCLogic {
renderVals() {
return {};
}
}
</script>
</body>
</html>
"""

CHEV = '<svg aria-hidden="true" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#9AA3A6" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M9 5l7 7-7 7"/></svg>'
ARROW = '<svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
LOCATE = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="6"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>'
SEARCH = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#6B7679" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/></svg>'
CLOSE = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>'
BACK = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M11 6l-6 6 6 6"/></svg>'
DOWN = '<svg aria-hidden="true" width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 9l7 7 7-7"/></svg>'
CHECK = '<svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>'
MINUS = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 12h12"/></svg>'
PLUS = '<svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 12h12M12 6v12"/></svg>'


def testata():
    return """
  <div style="padding: 20px 18px 0; display: flex; align-items: center; gap: 12px">
    <div style="flex: 1; font-size: 17px; font-weight: 800; letter-spacing: -.025em">Tornei Biliardo</div>
    <a href="#accedi" style="height: 44px; padding: 0 16px; border-radius: 999px; background: #F5F7F6; color: #3D474A; display: flex; align-items: center; font-size: 13px; font-weight: 700">Accedi</a>
  </div>"""


def titolo_zona(citta, raggio=30):
    def chip(km):
        if km == raggio:
            return f'<button type="button" style="height: 44px; padding: 0 16px; border: 0; border-radius: 999px; background: #2C4A52; color: #fff; font-family: inherit; font-size: 13px; font-weight: 700">{km} km</button>'
        return f'<button type="button" style="height: 44px; padding: 0 16px; border: 0; border-radius: 999px; background: #F5F7F6; color: #3D474A; font-family: inherit; font-size: 13px; font-weight: 700">{km}</button>'

    return f"""
  <div style="padding: 26px 18px 0">
    <div style="font-size: 30px; font-weight: 800; letter-spacing: -.04em; line-height: 1.08">Il pool vicino a te</div>
    <div style="margin-top: 14px; display: flex; gap: 8px">
      <button type="button" style="height: 44px; padding: 0 14px 0 16px; border: 0; border-radius: 999px; background: #1B2124; color: #fff; font-family: inherit; font-size: 13px; font-weight: 700; display: flex; align-items: center; gap: 8px">{citta} {DOWN}</button>
      {chip(30)}{chip(50)}{chip(100)}
    </div>
  </div>"""


def mappa(aria, pieni=(), vuoti=(), gara=None, alta=300, specchio=False, legenda=None):
    """La mappa-schizzo: strade, raggio, punto dell'utente, sale.

    pieni = [(x, y, n)] sale dove si gioca; vuoti = [(x, y)] sale senza nessuno;
    gara = (x, y, etichetta) segna la sala della gara.
    """
    cy = alta / 2
    k = alta / 300
    pieni = [(x, round(y * k), n) for x, y, n in pieni]
    vuoti = [(x, round(y * k)) for x, y in vuoti]
    if gara:
        gara = (gara[0], round(gara[1] * k), gara[2])
    r = min(118, alta / 2 - 22)
    flip = ' transform="translate(354,0) scale(-1,1)"' if specchio else ""
    s = f"""
  <div style="padding: 16px 18px 0">
    <div style="position: relative; border-radius: 24px; overflow: hidden; background: #DCE1E0; height: {alta}px">
      <svg role="img" aria-label="{aria}" width="354" height="{alta}" viewBox="0 0 354 {alta}" style="display: block">
        <g{flip}>
          <path d="M-10 250 C60 236 96 262 150 244 S250 214 364 232 L364 310 L-10 310Z" fill="#D3DAD8"/>
          <path d="M214 -10 C206 60 232 100 222 160 S196 240 206 310" fill="none" stroke="#C5D3D6" stroke-width="9" stroke-linecap="round"/>
          <g fill="none" stroke="#EDF0EF" stroke-linecap="round">
            <path d="M-10 92 L364 128" stroke-width="7"/>
            <path d="M96 -10 L142 310" stroke-width="7"/>
            <path d="M-10 214 L364 60" stroke-width="5"/>
            <path d="M286 -10 L262 310" stroke-width="5"/>
            <path d="M-10 160 L364 176" stroke-width="3"/>
            <path d="M30 -10 L52 310" stroke-width="3"/>
            <path d="M170 -10 L182 310" stroke-width="3"/>
            <path d="M-10 36 L364 22" stroke-width="3"/>
            <path d="M320 -10 L340 310" stroke-width="3"/>
          </g>
        </g>
        <circle cx="177" cy="{cy}" r="{r}" fill="rgba(44,74,82,.06)" stroke="#6B7679" stroke-width="1.5" stroke-dasharray="3 6"/>
        <circle cx="177" cy="{cy}" r="7" fill="#1B2124" stroke="#F5F7F6" stroke-width="3"/>"""
    for x, y, n in pieni:
        s += f"""
        <circle cx="{x}" cy="{y}" r="20" fill="#2C4A52" stroke="#F5F7F6" stroke-width="3"/>
        <text x="{x}" y="{y + 5}" text-anchor="middle" font-family="Manrope, sans-serif" font-size="14" font-weight="800" fill="#FFFFFF">{n}</text>"""
    for x, y in vuoti:
        s += f"""
        <circle cx="{x}" cy="{y}" r="11" fill="#F5F7F6" stroke="#6B7679" stroke-width="2.5"/>"""
    if gara:
        x, y, lab = gara
        s += f"""
        <rect x="{x - 30}" y="{y - 52}" width="60" height="26" rx="13" fill="#1B2124" stroke="#F5F7F6" stroke-width="2.5"/>
        <text x="{x}" y="{y - 34.500}" text-anchor="middle" font-family="Manrope, sans-serif" font-size="11" font-weight="800" letter-spacing=".5" fill="#FFFFFF">{lab}</text>"""
    s += """
      </svg>"""
    if legenda:
        s += '\n      <div style="position: absolute; left: 10px; bottom: 10px; display: flex; gap: 6px">'
        for forma, testo in legenda:
            if forma == "pieno":
                dot = '<span style="width: 10px; height: 10px; border-radius: 50%; background: #2C4A52"></span>'
            elif forma == "vuoto":
                dot = '<span style="width: 10px; height: 10px; box-sizing: border-box; border-radius: 50%; border: 2px solid #6B7679"></span>'
            else:
                dot = ""
            s += f'<span style="height: 28px; padding: 0 10px; border-radius: 999px; background: #F5F7F6; display: flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 700; color: #3D474A">{dot}{testo}</span>'
        s += "</div>"
    s += """
    </div>
  </div>"""
    return s


def kpi(tre):
    s = '\n  <div style="padding: 12px 18px 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px">'
    for n, lab in tre:
        col = "; color: #7F8A8D" if n == 0 else ""
        s += f'\n    <div style="border-radius: 20px; background: #F5F7F6; padding: 14px"><div style="font-size: 26px; font-weight: 800; letter-spacing: -.04em{col}">{n}</div><div style="margin-top: 6px; font-size: 11px; font-weight: 700; color: #6B7679; line-height: 1.3">{lab}</div></div>'
    return s + "\n  </div>"


def barrette(piene, tot):
    s = '<div style="margin-top: 14px; display: flex; gap: 5px">'
    for i in range(tot):
        bg = "#5AA6C9" if i < piene else "rgba(242,248,247,.22)"
        s += f'<span style="flex: 1; height: 6px; border-radius: 999px; background: {bg}"></span>'
    return s + "</div>"


def richiesta(titolo, n, bottone="Vorrei una gara qui"):
    return f"""
  <div style="padding: 12px 18px 0">
    <div style="border-radius: 24px; background: #2C4A52; color: #F2F8F7; padding: 20px">
      <div style="display: flex; align-items: flex-end; gap: 12px">
        <div style="flex: 1; font-size: 17px; font-weight: 800; letter-spacing: -.02em; line-height: 1.25">{titolo}</div>
        <div style="display: flex; align-items: baseline; gap: 4px"><span style="font-size: 32px; font-weight: 800; letter-spacing: -.04em; line-height: 1">{n}</span><span style="font-size: 14px; font-weight: 700; color: #A9C4C7">/ 6</span></div>
      </div>
      {barrette(n, 6)}
      <div style="margin-top: 9px; font-size: 12px; font-weight: 600; color: #A9C4C7">A sei richieste avvisiamo sale e direttori di gara</div>
      <a href="#richiesta" style="margin-top: 18px; height: 54px; border-radius: 18px; background: #5AA6C9; color: #0D2A36; display: flex; align-items: center; justify-content: center; font-size: 15px; font-weight: 800">{bottone}</a>
    </div>
  </div>"""


def sezione(t, destra="", didascalia=""):
    d = (
        f'<a href="#tutte" style="font-size: 13px; font-weight: 700; color: #2C4A52">{destra}</a>'
        if destra
        else ""
    )
    if didascalia:
        d = f'<span style="font-size: 12px; font-weight: 700; color: #6B7679; padding-right: 30px">{didascalia}</span>'
    return f'\n  <div style="padding: 24px 18px 0; display: flex; align-items: baseline; justify-content: space-between"><strong style="font-size: 17px; font-weight: 800; letter-spacing: -.02em">{t}</strong>{d}</div>'


def righe(voci, fondo=12):
    """voci = [(titolo, sotto, destra)] dove destra e' un numero, un'etichetta fra [] o ''."""
    s = f'\n  <div style="padding: 12px 18px {fondo}px">\n    <div style="border-radius: 24px; background: #F5F7F6; overflow: hidden">'
    for i, (t, sub, dx) in enumerate(voci):
        bordo = "border-bottom: 1px solid #E4E8E7; " if i < len(voci) - 1 else ""
        if dx.startswith("["):
            d = f'<span style="height: 26px; padding: 0 10px; border-radius: 999px; background: #E4E8E7; color: #5A6568; display: flex; align-items: center; font-size: 10px; font-weight: 800; letter-spacing: .04em; white-space: nowrap">{dx[1:-1]}</span>'
        elif dx:
            d = f'<span style="font-size: 13px; font-weight: 800">{dx}</span>'
        else:
            d = ""
        sotto = (
            f'<div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #6B7679">{sub}</div>'
            if sub
            else ""
        )
        s += f"""
      <a href="#riga" style="padding: 15px 18px; {bordo}display: flex; align-items: center; gap: 12px">
        <div style="flex: 1"><div style="font-size: 14px; font-weight: 800">{t}</div>{sotto}</div>
        {d}
        {CHEV}
      </a>"""
    return s + "\n    </div>\n  </div>"


def gara_riga(g, m, nome, sotto, fondo=0, bottone="Iscriviti"):
    return f"""
  <div style="padding: 12px 18px {fondo}px">
    <div style="border-radius: 22px; background: #F5F7F6; padding: 16px; display: flex; align-items: center; gap: 14px">
      <div style="width: 54px; height: 54px; border-radius: 18px; background: #E4E8E7; display: flex; flex-direction: column; align-items: center; justify-content: center">
        <span style="font-size: 18px; font-weight: 800; line-height: 1">{g}</span><span style="margin-top: 3px; font-size: 10px; font-weight: 700; color: #6B7679; letter-spacing: .06em">{m}</span>
      </div>
      <div style="flex: 1"><div style="font-size: 15px; font-weight: 700; letter-spacing: -.01em">{nome}</div><div style="margin-top: 4px; font-size: 12px; font-weight: 500; color: #6B7679">{sotto}</div></div>
      <a href="#iscriviti" style="height: 44px; padding: 0 16px; border-radius: 999px; background: #2C4A52; color: #fff; display: flex; align-items: center; font-size: 13px; font-weight: 700">{bottone}</a>
    </div>
  </div>"""


SALE_BO = [
    ("Accademia del Pool", "Bologna · 2,4 km · 8 tavoli", "12"),
    ("Biliardi San Lazzaro", "San Lazzaro · 7,8 km · 5 tavoli", "4"),
    ("Sala Reno", "Casalecchio · 6,1 km", "[GIOCHI QUI?]"),
]
PIENI_BO = [(118, 104, 12), (250, 204, 4)]
VUOTI_BO = [(244, 76), (86, 216), (312, 138)]

# ---------------------------------------------------------------- posizione


def p1():
    return (
        testata()
        + f"""
  <div style="padding: 26px 18px 0">
    <div style="font-size: 30px; font-weight: 800; letter-spacing: -.04em; line-height: 1.08">Il pool vicino a te</div>
    <div style="margin-top: 8px; font-size: 14px; font-weight: 600; color: #6B7679">Sale, giocatori e gare della tua zona</div>
  </div>

  <div style="padding: 20px 18px 0">
    <div style="border-radius: 24px; background: #F5F7F6; padding: 18px">
      <div style="font-size: 12px; font-weight: 800; letter-spacing: .08em; color: #6B7679">DOVE GIOCHI?</div>
      <button type="button" style="margin-top: 14px; width: 100%; height: 56px; border: 0; border-radius: 18px; background: #1B2124; color: #fff; font-family: inherit; font-size: 15px; font-weight: 800; display: flex; align-items: center; justify-content: center; gap: 10px">{LOCATE} Usa la mia posizione</button>
      <label style="margin-top: 10px; height: 56px; border-radius: 18px; background: #E4E8E7; padding: 0 16px; display: flex; align-items: center; gap: 10px">{SEARCH}<input type="text" placeholder="Oppure scrivi la città" style="flex: 1; min-width: 0; border: 0; background: transparent; font-family: inherit; font-size: 15px; font-weight: 700; color: #1B2124; outline: none"></label>
      <div style="margin-top: 12px; font-size: 12px; font-weight: 600; color: #6B7679; line-height: 1.45">La posizione serve a ordinare sale e gare. Non viene salvata.</div>
    </div>
  </div>
"""
        + sezione("Dove si gioca già", didascalia="giocatori")
        + righe(
            [
                ("Udine", "3 sale · 2 gare in programma", "41"),
                ("Trieste", "2 sale · 1 gara in programma", "18"),
                ("Bologna", "5 sale", "16"),
                ("Padova", "1 sala", "7"),
            ]
        )
        + sezione("In corso adesso")
        + """
  <div style="padding: 12px 18px 32px">
    <a href="#gara" style="border-radius: 22px; background: #F5F7F6; padding: 16px; display: flex; align-items: center; gap: 12px">
      <div style="flex: 1"><div style="font-size: 15px; font-weight: 700; letter-spacing: -.01em">Gara 4 — 9-Ball</div><div style="margin-top: 4px; font-size: 12px; font-weight: 500; color: #6B7679">Udine · turno 3 di 5</div></div>
      <span style="height: 26px; padding: 0 10px; border-radius: 999px; background: #FDEDEB; color: #C4443A; display: flex; align-items: center; font-size: 10px; font-weight: 800; letter-spacing: .04em; white-space: nowrap">IN CORSO</span>
      """
        + CHEV
        + """
    </a>
  </div>"""
    )


def foglio_testa(titolo, sotto=""):
    s = (
        f'<div style="font-size: 12px; font-weight: 600; color: #6B7679">{sotto}</div>'
        if sotto
        else ""
    )
    return f"""
  <div style="padding: 20px 18px 12px; display: flex; align-items: center; gap: 12px">
    <button type="button" aria-label="Chiudi" style="width: 46px; height: 46px; border-radius: 50%; background: #F5F7F6; border: 0; color: #2C4A52; display: grid; place-items: center">{CLOSE}</button>
    <div style="flex: 1"><div style="font-size: 18px; font-weight: 800; letter-spacing: -.025em">{titolo}</div>{s}</div>
  </div>"""


def campo_citta(valore=""):
    v = f' value="{valore}"' if valore else ""
    return f"""
  <div style="padding: 6px 18px 0">
    <label style="height: 58px; border-radius: 18px; background: #F5F7F6; padding: 0 16px; display: flex; align-items: center; gap: 10px">{SEARCH}<input type="text"{v} placeholder="Scrivi la città" style="flex: 1; min-width: 0; border: 0; background: transparent; font-family: inherit; font-size: 16px; font-weight: 700; color: #1B2124; outline: none"></label>
  </div>"""


def riga_posizione():
    return f"""
  <div style="padding: 10px 18px 0">
    <button type="button" style="width: 100%; height: 56px; border: 0; border-radius: 18px; background: #F5F7F6; color: #2C4A52; font-family: inherit; font-size: 14px; font-weight: 800; padding: 0 16px; display: flex; align-items: center; gap: 10px">{LOCATE} Usa la mia posizione</button>
  </div>"""


def p2():
    return (
        foglio_testa("Dove giochi?")
        + campo_citta("Bolo")
        + """
  <div style="padding: 12px 18px 0">
    <div style="border-radius: 24px; background: #F5F7F6; overflow: hidden">
      <a href="#bologna" style="padding: 15px 18px; border-bottom: 1px solid #E4E8E7; display: flex; align-items: center; gap: 12px">
        <div style="flex: 1"><div style="font-size: 15px; font-weight: 800"><span style="color: #2C4A52">Bolo</span>gna</div><div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #6B7679">Emilia-Romagna · 5 sale · 16 giocatori</div></div>
        """
        + CHEV
        + """
      </a>
      <a href="#c" style="padding: 15px 18px; border-bottom: 1px solid #E4E8E7; display: flex; align-items: center; gap: 12px">
        <div style="flex: 1"><div style="font-size: 15px; font-weight: 800"><span style="color: #2C4A52">Bolo</span>gnano</div><div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #6B7679">Abruzzo</div></div>
        """
        + CHEV
        + """
      </a>
      <a href="#c" style="padding: 15px 18px; border-bottom: 1px solid #E4E8E7; display: flex; align-items: center; gap: 12px">
        <div style="flex: 1"><div style="font-size: 15px; font-weight: 800"><span style="color: #2C4A52">Bolo</span>gnola</div><div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #6B7679">Marche</div></div>
        """
        + CHEV
        + """
      </a>
      <a href="#c" style="padding: 15px 18px; display: flex; align-items: center; gap: 12px">
        <div style="flex: 1"><div style="font-size: 15px; font-weight: 800"><span style="color: #2C4A52">Bolo</span>tana</div><div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #6B7679">Sardegna</div></div>
        """
        + CHEV
        + """
      </a>
    </div>
  </div>"""
        + riga_posizione()
        + """
  <div style="height: 40px"></div>"""
    )


def p3():
    return (
        foglio_testa("Dove giochi?")
        + """
  <div style="padding: 6px 18px 6px">
    <div style="border-radius: 20px; background: #F0E9D8; padding: 15px 16px">
      <div style="font-size: 13px; font-weight: 800; color: #6E5417">Posizione non disponibile</div>
      <div style="margin-top: 4px; font-size: 12px; font-weight: 600; line-height: 1.5; color: #6E6047">Scrivi la città: funziona allo stesso modo.</div>
    </div>
  </div>"""
        + campo_citta()
        + sezione("Dove si gioca già", didascalia="giocatori")
        + righe(
            [
                ("Udine", "3 sale · 2 gare in programma", "41"),
                ("Trieste", "2 sale · 1 gara in programma", "18"),
                ("Bologna", "5 sale", "16"),
                ("Padova", "1 sala", "7"),
            ],
            fondo=40,
        )
    )


# ---------------------------------------------------------------- home B, i casi


def b0():
    return (
        testata()
        + titolo_zona("Campobasso")
        + mappa(
            "Mappa di Campobasso: nessuna sala entro 30 chilometri",
            specchio=True,
            legenda=[("", "nessuna sala entro 30 km")],
        )
        + richiesta("Porta una gara<br>a Campobasso", 0)
        + righe(
            [
                ("Conosci una sala?", "Aggiungila alla mappa", ""),
                ("Vuoi organizzare tu?", "Crea una gara", ""),
            ],
            fondo=0,
        )
        + sezione("Intanto")
        + righe(
            [
                ("Segna una partita", "Con chi vuoi, in qualsiasi sala", ""),
                ("Allenati", "Esercizi con il punteggio", ""),
            ],
            fondo=0,
        )
        + sezione("Più lontano")
        + righe(
            [
                ("Biliardi Adriatico", "Termoli · 58 km · 6 tavoli", "9"),
            ],
            fondo=0,
        )
        + gara_riga("19", "AGO", "Open di Foggia", "79 km · 5 posti liberi", fondo=32)
    )


def b1():
    return (
        testata()
        + titolo_zona("Bologna")
        + mappa(
            "Mappa di Bologna: due sale dove si gioca, tre senza giocatori",
            pieni=PIENI_BO,
            vuoti=VUOTI_BO,
            legenda=[("pieno", "si gioca"), ("vuoto", "nessuno, per ora")],
        )
        + kpi([(5, "Sale"), (16, "Giocatori"), (0, "Gare")])
        + richiesta("Manca una gara<br>a Bologna", 4)
        + sezione("Sale", didascalia="giocatori")
        + righe(SALE_BO, fondo=0)
        + sezione("Più lontano")
        + gara_riga("12", "AGO", "Open di Modena", "41 km · 3 posti liberi", fondo=32)
    )


def tessera_gara():
    return f"""
  <div style="padding: 12px 18px 0">
    <div style="border-radius: 28px; background: #2C4A52; color: #F2F8F7; padding: 20px">
      <div style="display: flex; align-items: center; gap: 8px">
        <span style="height: 30px; padding: 0 12px; border-radius: 999px; background: rgba(242,248,247,.14); color: #F2F8F7; display: flex; align-items: center; font-size: 11px; font-weight: 700; letter-spacing: .06em">SABATO 12 AGOSTO</span>
        <span style="margin-left: auto; font-size: 12px; font-weight: 600; color: #A9C4C7">20:30</span>
      </div>
      <div style="margin-top: 18px; font-size: 22px; font-weight: 800; letter-spacing: -.03em; line-height: 1.15">9-Ball del sabato</div>
      <div style="margin-top: 6px; font-size: 13px; font-weight: 600; color: #A9C4C7">Accademia del Pool · 2,4 km · Al 5</div>
      {barrette(5, 8)}
      <div style="margin-top: 9px; font-size: 12px; font-weight: 600; color: #A9C4C7">5 iscritti · 3 posti liberi</div>
      <a href="#iscriviti" style="margin-top: 18px; height: 54px; border-radius: 18px; background: #5AA6C9; color: #0D2A36; display: flex; align-items: center; justify-content: center; gap: 8px; font-size: 15px; font-weight: 800">Iscriviti {ARROW}</a>
    </div>
  </div>"""


def b2():
    tessera = tessera_gara()
    return (
        testata()
        + titolo_zona("Bologna")
        + mappa(
            "Mappa di Bologna: la gara di sabato 12 agosto all'Accademia del Pool",
            pieni=PIENI_BO,
            vuoti=VUOTI_BO,
            gara=(118, 104, "12 AGO"),
            alta=220,
        )
        + tessera
        + kpi([(5, "Sale"), (16, "Giocatori"), (1, "Gare")])
        + sezione("Sale", didascalia="giocatori")
        + righe(SALE_BO, fondo=0)
        + sezione("Più lontano")
        + gara_riga("19", "AGO", "Open di Modena", "41 km · 3 posti liberi", fondo=32)
    )


def b3():
    tessera = f"""
  <div style="padding: 16px 18px 0">
    <div style="border-radius: 28px; background: #2C4A52; color: #F2F8F7; padding: 20px">
      <div style="display: flex; align-items: center; gap: 8px">
        <span style="display: flex; align-items: center; gap: 7px; height: 30px; padding: 0 12px; border-radius: 999px; background: rgba(224,90,78,.22); color: #FFC2BB; font-size: 11px; font-weight: 700; letter-spacing: .06em"><span style="width: 7px; height: 7px; border-radius: 50%; background: #FF7A6E"></span>IN CORSO</span>
        <span style="margin-left: auto; font-size: 12px; font-weight: 600; color: #A9C4C7">Accademia del Pool · 2,4 km</span>
      </div>
      <div style="margin-top: 20px; display: flex; align-items: center; justify-content: space-between">
        <div style="display: flex; flex-direction: column; align-items: center; gap: 8px; width: 100px">
          <div style="width: 46px; height: 46px; border-radius: 50%; background: #F2F8F7; color: #2C4A52; display: grid; place-items: center; font-size: 14px; font-weight: 800">MR</div>
          <span style="font-size: 13px; font-weight: 700">Rossi M.</span>
        </div>
        <div style="display: flex; align-items: baseline; gap: 8px">
          <span style="font-size: 52px; font-weight: 800; letter-spacing: -.05em; line-height: 1">4</span>
          <span style="font-size: 22px; font-weight: 600; color: #7FA1A6">–</span>
          <span style="font-size: 52px; font-weight: 800; letter-spacing: -.05em; line-height: 1; color: #A9C4C7">3</span>
        </div>
        <div style="display: flex; flex-direction: column; align-items: center; gap: 8px; width: 100px">
          <div style="width: 46px; height: 46px; border-radius: 50%; background: rgba(242,248,247,.18); color: #F2F8F7; display: grid; place-items: center; font-size: 14px; font-weight: 800">BL</div>
          <span style="font-size: 13px; font-weight: 700">Bianchi L.</span>
        </div>
      </div>
      {barrette(2, 3)}
      <div style="margin-top: 9px; font-size: 12px; font-weight: 600; color: #A9C4C7">9-Ball del sabato · turno 2 di 3</div>
      <a href="#gara" style="margin-top: 18px; height: 54px; border-radius: 18px; background: #5AA6C9; color: #0D2A36; display: flex; align-items: center; justify-content: center; gap: 8px; font-size: 15px; font-weight: 800">Guarda la gara {ARROW}</a>
    </div>
  </div>"""
    return (
        testata()
        + titolo_zona("Bologna")
        + tessera
        + kpi([(5, "Sale"), (19, "Giocatori"), (2, "Gare")])
        + sezione("Prossime gare", "Vedi tutte")
        + gara_riga("26", "AGO", "8-Ball del sabato", "Bologna · 6 posti liberi")
        + mappa(
            "Mappa di Bologna: tre sale dove si gioca, due senza giocatori",
            pieni=[(118, 104, 14), (250, 204, 4), (244, 76, 1)],
            vuoti=[(86, 216), (312, 138)],
            alta=220,
        )
        + sezione("Sale", didascalia="giocatori")
        + righe(
            [
                ("Accademia del Pool", "Bologna · 2,4 km · 8 tavoli", "14"),
                ("Biliardi San Lazzaro", "San Lazzaro · 7,8 km · 5 tavoli", "4"),
                ("Sala Reno", "Casalecchio · 6,1 km", "1"),
            ],
            fondo=32,
        )
    )


# ---------------------------------------------------------------- organizzare


def etichetta(t):
    return f'<div style="font-size: 12px; font-weight: 800; letter-spacing: .06em; color: #6B7679; padding-left: 4px">{t}</div>'


def g1():
    return (
        f"""
  <div style="padding: 20px 18px 12px; display: flex; align-items: center; gap: 12px">
    <button type="button" aria-label="Indietro" style="width: 46px; height: 46px; border-radius: 50%; background: #F5F7F6; border: 0; color: #2C4A52; display: grid; place-items: center">{BACK}</button>
    <div style="flex: 1"><div style="font-size: 18px; font-weight: 800; letter-spacing: -.025em">Nuova gara</div><div style="font-size: 12px; font-weight: 600; color: #6B7679">Gara singola</div></div>
  </div>

  <div style="padding: 6px 18px 0">
    <div style="border-radius: 20px; background: #F5F7F6; padding: 8px; display: flex; gap: 8px">
      <button type="button" aria-pressed="true" style="flex: 1; height: 48px; border: 0; border-radius: 14px; background: #2C4A52; color: #fff; font-family: inherit; font-size: 14px; font-weight: 800">Semplice</button>
      <button type="button" aria-pressed="false" style="flex: 1; height: 48px; border: 0; border-radius: 14px; background: #E4E8E7; color: #3D474A; font-family: inherit; font-size: 14px; font-weight: 700">Completa</button>
    </div>
  </div>

  <div style="padding: 20px 18px 0; display: flex; flex-direction: column; gap: 20px">
    <div style="display: flex; gap: 12px">
      <div style="flex: 1.4">{etichetta("QUANDO")}<div style="margin-top: 9px; height: 58px; border-radius: 18px; background: #F5F7F6; padding: 0 16px; display: flex; align-items: center; font-size: 15px; font-weight: 700">sab 12 agosto</div></div>
      <div style="flex: 1">{etichetta("ORA")}<div style="margin-top: 9px; height: 58px; border-radius: 18px; background: #F5F7F6; padding: 0 16px; display: flex; align-items: center; font-size: 15px; font-weight: 700">20:30</div></div>
    </div>

    <div>{etichetta("DOVE")}
      <div style="margin-top: 9px; height: 58px; border-radius: 18px; background: #F5F7F6; padding: 0 16px; display: flex; align-items: center; gap: 10px; font-size: 15px; font-weight: 700">Accademia del Pool<span style="margin-left: auto; color: #6B7679; display: flex">{DOWN}</span></div>
    </div>

    <div>{etichetta("DISCIPLINA")}
      <div style="margin-top: 9px; display: flex; gap: 8px">
        <span style="flex: 1; height: 48px; border-radius: 16px; background: #1B2124; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 800">9-Ball</span>
        <span style="flex: 1; height: 48px; border-radius: 16px; background: #F5F7F6; color: #3D474A; display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 700">8-Ball</span>
        <span style="flex: 1; height: 48px; border-radius: 16px; background: #F5F7F6; color: #3D474A; display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 700">10-Ball</span>
      </div>
    </div>

    <div>{etichetta("FORMATO")}
      <div style="margin-top: 9px; display: flex; flex-direction: column; gap: 8px">
        <div style="border-radius: 20px; background: #2C4A52; color: #F2F8F7; padding: 16px; display: flex; align-items: center; gap: 12px">
          <div style="flex: 1"><div style="font-size: 15px; font-weight: 800">Girone all'italiana</div><div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #A9C4C7">Tutti contro tutti, da 3 a 8 giocatori</div></div>
          <span style="width: 26px; height: 26px; border-radius: 50%; background: #5AA6C9; color: #0D2A36; display: grid; place-items: center">{CHECK}</span>
        </div>
        <div style="border-radius: 20px; background: #F5F7F6; padding: 16px; display: flex; align-items: center; gap: 12px">
          <div style="flex: 1"><div style="font-size: 15px; font-weight: 800">Eliminazione diretta</div><div style="margin-top: 3px; font-size: 12px; font-weight: 600; color: #6B7679">Chi perde esce, da 4 a 32 giocatori</div></div>
          <span style="width: 26px; height: 26px; box-sizing: border-box; border-radius: 50%; border: 2px solid #C3CBCA"></span>
        </div>
      </div>
    </div>

    <div>{etichetta("DISTANZA")}
      <div style="margin-top: 9px; border-radius: 20px; background: #F5F7F6; padding: 16px; display: flex; align-items: center; gap: 12px">
        <button type="button" aria-label="Meno" style="width: 52px; height: 52px; border-radius: 16px; background: #E4E8E7; border: 0; color: #2C4A52; display: grid; place-items: center">{MINUS}</button>
        <div style="flex: 1; text-align: center"><div style="font-size: 30px; font-weight: 800; letter-spacing: -.04em; line-height: 1">5</div><div style="margin-top: 6px; font-size: 12px; font-weight: 700; color: #6B7679">si vince a 5 rack</div></div>
        <button type="button" aria-label="Più" style="width: 52px; height: 52px; border-radius: 16px; background: #E4E8E7; border: 0; color: #2C4A52; display: grid; place-items: center">{PLUS}</button>
      </div>
    </div>
  </div>
"""
        + righe(
            [
                ("Provala prima", "Una gara finta che non vede nessuno", ""),
            ],
            fondo=0,
        ).replace("padding: 12px 18px 0px", "padding: 20px 18px 0")
        + f"""
  <div style="padding: 20px 18px 24px; display: flex; gap: 10px">
    <a href="#annulla" style="height: 56px; padding: 0 20px; border-radius: 18px; background: #F5F7F6; color: #5A6568; display: flex; align-items: center; font-size: 14px; font-weight: 700">Annulla</a>
    <a href="#crea" style="flex: 1; height: 56px; border-radius: 18px; background: #1F7A5C; color: #fff; display: flex; align-items: center; justify-content: center; gap: 9px; font-size: 15px; font-weight: 800">{CHECK} Crea gara</a>
  </div>"""
    )


def organizzatore(sigla, nome, sotto, destra=""):
    return f"""
    <div style="border-radius: 22px; background: #F5F7F6; padding: 16px; display: flex; align-items: center; gap: 14px">
      <div style="width: 44px; height: 44px; border-radius: 50%; background: #2C4A52; color: #fff; display: grid; place-items: center; font-size: 13px; font-weight: 800">{sigla}</div>
      <div style="flex: 1"><div style="font-size: 14px; font-weight: 800">{nome}</div><div style="margin-top: 2px; font-size: 12px; font-weight: 600; color: #6B7679">{sotto}</div></div>
      {destra}
    </div>"""


def g2():
    info = [
        ("Disciplina", "9-Ball · Al 5"),
        ("Formato", "Girone all'italiana"),
        ("Posti", "8"),
    ]
    rows = ""
    for i, (k, v) in enumerate(info):
        b = "border-bottom: 1px solid #E4E8E7; " if i < len(info) - 1 else ""
        rows += f'\n      <div style="padding: 14px 18px; {b}display: flex; align-items: center; gap: 12px"><span style="font-size: 12px; font-weight: 700; color: #6B7679; width: 110px">{k}</span><span style="flex: 1; font-size: 14px; font-weight: 700; text-align: right">{v}</span></div>'
    return (
        f"""
  <div style="padding: 20px 18px 12px; display: flex; align-items: center; gap: 12px">
    <button type="button" aria-label="Indietro" style="width: 46px; height: 46px; border-radius: 50%; background: #F5F7F6; border: 0; color: #2C4A52; display: grid; place-items: center">{BACK}</button>
    <div style="flex: 1"><div style="font-size: 18px; font-weight: 800; letter-spacing: -.025em">9-Ball del sabato</div><div style="font-size: 12px; font-weight: 600; color: #6B7679">Accademia del Pool, Bologna</div></div>
  </div>

  <div style="padding: 6px 18px 0">
    <div style="border-radius: 28px; background: #2C4A52; color: #F2F8F7; padding: 20px">
      <div style="display: flex; align-items: center; gap: 8px">
        <span style="height: 30px; padding: 0 12px; border-radius: 999px; background: rgba(242,248,247,.14); color: #F2F8F7; display: flex; align-items: center; font-size: 11px; font-weight: 700; letter-spacing: .06em">SABATO 12 AGOSTO</span>
        <span style="margin-left: auto; font-size: 12px; font-weight: 600; color: #A9C4C7">20:30</span>
      </div>
      <div style="margin-top: 18px; display: flex; align-items: baseline; gap: 6px"><span style="font-size: 52px; font-weight: 800; letter-spacing: -.05em; line-height: 1">2</span><span style="font-size: 16px; font-weight: 700; color: #A9C4C7">iscritti</span></div>
      {barrette(2, 3)}
      <div style="margin-top: 9px; font-size: 12px; font-weight: 600; color: #A9C4C7">Con 3 iscritti la gara si gioca</div>
      <a href="#iscriviti" style="margin-top: 18px; height: 54px; border-radius: 18px; background: #5AA6C9; color: #0D2A36; display: flex; align-items: center; justify-content: center; gap: 8px; font-size: 15px; font-weight: 800">Iscriviti {ARROW}</a>
    </div>
  </div>

  <div style="padding: 22px 18px 0">{etichetta("ORGANIZZA")}</div>
  <div style="padding: 12px 18px 0">"""
        + organizzatore(
            "MV",
            "marcov",
            "14 partite giocate",
            '<span style="height: 26px; padding: 0 10px; border-radius: 999px; background: #E4E8E7; color: #5A6568; display: flex; align-items: center; font-size: 10px; font-weight: 800; letter-spacing: .04em; white-space: nowrap">PRIMA GARA</span>',
        )
        + f"""
  </div>

  <div style="padding: 12px 18px 0">
    <div style="border-radius: 24px; background: #F5F7F6; overflow: hidden">{rows}
    </div>
  </div>
"""
        + sezione("Iscritti")
        + righe(
            [
                ("Rossi M.", "", ""),
                ("Bianchi L.", "", ""),
                ("Ferri A.", "", ""),
            ],
            fondo=32,
        )
    )


def bilie(scelte):
    s = '<div style="margin-top: 16px; display: flex; justify-content: space-between">'
    for i in range(1, 6):
        if i <= scelte:
            s += f'<button type="button" aria-label="{i} su 5" style="width: 52px; height: 52px; border-radius: 50%; border: 0; background: #2C4A52; color: #fff; font-family: inherit; font-size: 17px; font-weight: 800">{i}</button>'
        else:
            s += f'<button type="button" aria-label="{i} su 5" style="width: 52px; height: 52px; border-radius: 50%; border: 0; background: #E4E8E7; color: #5A6568; font-family: inherit; font-size: 17px; font-weight: 800">{i}</button>'
    return s + "</div>"


def g3():
    def chip(t, on):
        if on:
            return f'<span style="height: 44px; padding: 0 16px; border-radius: 999px; background: #2C4A52; color: #fff; display: flex; align-items: center; font-size: 13px; font-weight: 700">{t}</span>'
        return f'<span style="height: 44px; padding: 0 16px; border-radius: 999px; background: #E4E8E7; color: #3D474A; display: flex; align-items: center; font-size: 13px; font-weight: 700">{t}</span>'

    return (
        foglio_testa("Gara conclusa", "9-Ball del sabato · 12 agosto")
        + f"""
  <div style="padding: 6px 18px 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px">
    <div style="border-radius: 20px; background: #F5F7F6; padding: 14px"><div style="font-size: 26px; font-weight: 800; letter-spacing: -.04em">2º</div><div style="margin-top: 6px; font-size: 11px; font-weight: 700; color: #6B7679; line-height: 1.3">Su 6 giocatori</div></div>
    <div style="border-radius: 20px; background: #F5F7F6; padding: 14px"><div style="font-size: 26px; font-weight: 800; letter-spacing: -.04em">4</div><div style="margin-top: 6px; font-size: 11px; font-weight: 700; color: #6B7679; line-height: 1.3">Vittorie</div></div>
    <div style="border-radius: 20px; background: #F5F7F6; padding: 14px"><div style="font-size: 26px; font-weight: 800; letter-spacing: -.04em">+7</div><div style="margin-top: 6px; font-size: 11px; font-weight: 700; color: #6B7679; line-height: 1.3">Rack</div></div>
  </div>

  <div style="padding: 12px 18px 0">
    <div style="border-radius: 24px; background: #F5F7F6; padding: 18px">
      <div style="font-size: 17px; font-weight: 800; letter-spacing: -.02em">Com'è andata la gara?</div>
      {bilie(4)}
      <div style="margin-top: 18px; display: flex; flex-wrap: wrap; gap: 8px">
        {chip("Puntuale", True)}{chip("Ben organizzata", True)}{chip("Tavoli a posto", False)}{chip("Bel clima", False)}
      </div>
      <a href="#invia" style="margin-top: 18px; height: 56px; border-radius: 18px; background: #1B2124; color: #fff; display: flex; align-items: center; justify-content: center; font-size: 15px; font-weight: 800">Invia</a>
    </div>
  </div>

  <div style="padding: 12px 18px 0">"""
        + organizzatore("MV", "marcov", "Ha organizzato · il voto si vede da 5 giudizi")
        + """
  </div>

  <div style="padding: 12px 18px 32px">
    <a href="#non-giocata" style="height: 52px; border-radius: 18px; background: #FDEDEB; color: #A8352C; display: flex; align-items: center; justify-content: center; font-size: 14px; font-weight: 800">La gara non si è giocata</a>
  </div>"""
    )


def d1():
    def chip(t, on):
        if on:
            return f'<button type="button" style="height: 44px; padding: 0 16px; border: 0; border-radius: 999px; background: #2C4A52; color: #fff; font-family: inherit; font-size: 13px; font-weight: 700">{t}</button>'
        return f'<button type="button" style="height: 44px; padding: 0 16px; border: 0; border-radius: 999px; background: #F5F7F6; color: #3D474A; font-family: inherit; font-size: 13px; font-weight: 700">{t}</button>'

    def pin(x, y, n):
        return f'<circle cx="{x}" cy="{y}" r="22" fill="#2C4A52" stroke="#F5F7F6" stroke-width="3"/><text x="{x}" y="{y + 5}" text-anchor="middle" font-family="Manrope, sans-serif" font-size="15" font-weight="800" fill="#FFFFFF">{n}</text>'

    def vuoto(x, y):
        return f'<circle cx="{x}" cy="{y}" r="12" fill="#F5F7F6" stroke="#6B7679" stroke-width="2.5"/>'

    return (
        f"""
  <div style="padding: 24px 40px 0; display: flex; align-items: center; gap: 10px">
    <div style="flex: 1; font-size: 19px; font-weight: 800; letter-spacing: -.025em">Tornei Biliardo</div>
    <a href="#accedi" style="height: 44px; padding: 0 18px; border-radius: 999px; background: #F5F7F6; color: #3D474A; display: flex; align-items: center; font-size: 13px; font-weight: 700">Accedi</a>
    <a href="#registrati" style="height: 44px; padding: 0 18px; border-radius: 999px; background: #1B2124; color: #fff; display: flex; align-items: center; font-size: 13px; font-weight: 800">Registrati</a>
  </div>

  <div style="padding: 36px 40px 0; display: flex; align-items: flex-end; gap: 24px">
    <div style="flex: 1; font-size: 44px; font-weight: 800; letter-spacing: -.045em; line-height: 1.02">Il pool vicino a te</div>
    <div style="display: flex; gap: 8px">
      <button type="button" style="height: 44px; padding: 0 14px 0 16px; border: 0; border-radius: 999px; background: #1B2124; color: #fff; font-family: inherit; font-size: 13px; font-weight: 700; display: flex; align-items: center; gap: 8px">Bologna {DOWN}</button>
      {chip("30 km", True)}{chip("50", False)}{chip("100", False)}
    </div>
  </div>

  <div style="padding: 24px 22px 40px; display: grid; grid-template-columns: minmax(0, 1fr) 426px; align-items: start">
    <div style="padding-left: 18px">
      <div style="position: relative; border-radius: 24px; overflow: hidden; background: #DCE1E0; height: 560px">
        <svg role="img" aria-label="Mappa di Bologna: la gara di sabato 12 agosto all'Accademia del Pool" width="792" height="560" viewBox="0 0 792 560" preserveAspectRatio="xMidYMid slice" style="display: block; width: 100%">
          <g transform="scale(2.24, 1.87)">
            <path d="M-10 250 C60 236 96 262 150 244 S250 214 364 232 L364 310 L-10 310Z" fill="#D3DAD8"/>
            <path d="M214 -10 C206 60 232 100 222 160 S196 240 206 310" fill="none" stroke="#C5D3D6" stroke-width="7" stroke-linecap="round"/>
            <g fill="none" stroke="#EDF0EF" stroke-linecap="round">
              <path d="M-10 92 L364 128" stroke-width="5"/><path d="M96 -10 L142 310" stroke-width="5"/>
              <path d="M-10 214 L364 60" stroke-width="4"/><path d="M286 -10 L262 310" stroke-width="4"/>
              <path d="M-10 160 L364 176" stroke-width="2"/><path d="M30 -10 L52 310" stroke-width="2"/>
              <path d="M170 -10 L182 310" stroke-width="2"/><path d="M-10 36 L364 22" stroke-width="2"/>
              <path d="M320 -10 L340 310" stroke-width="2"/><path d="M-10 276 L364 262" stroke-width="2"/>
              <path d="M62 -10 L70 310" stroke-width="1.5"/><path d="M-10 62 L364 70" stroke-width="1.5"/>
            </g>
          </g>
          <circle cx="396" cy="280" r="222" fill="rgba(44,74,82,.06)" stroke="#6B7679" stroke-width="1.5" stroke-dasharray="3 6"/>
          <circle cx="396" cy="280" r="7" fill="#1B2124" stroke="#F5F7F6" stroke-width="3"/>
          {pin(286, 196, 12)}{pin(540, 388, 4)}{vuoto(528, 142)}{vuoto(210, 410)}{vuoto(668, 258)}
          <rect x="254" y="140" width="64" height="26" rx="13" fill="#1B2124" stroke="#F5F7F6" stroke-width="2.5"/>
          <text x="286" y="157.500" text-anchor="middle" font-family="Manrope, sans-serif" font-size="11" font-weight="800" letter-spacing=".5" fill="#FFFFFF">12 AGO</text>
        </svg>
        <div style="position: absolute; left: 12px; bottom: 12px; display: flex; gap: 6px">
          <span style="height: 28px; padding: 0 10px; border-radius: 999px; background: #F5F7F6; display: flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 700; color: #3D474A"><span style="width: 10px; height: 10px; border-radius: 50%; background: #2C4A52"></span>si gioca</span>
          <span style="height: 28px; padding: 0 10px; border-radius: 999px; background: #F5F7F6; display: flex; align-items: center; gap: 6px; font-size: 11px; font-weight: 700; color: #3D474A"><span style="width: 10px; height: 10px; box-sizing: border-box; border-radius: 50%; border: 2px solid #6B7679"></span>nessuno, per ora</span>
        </div>
      </div>
      <div style="margin: 0 -18px">"""
        + kpi([(5, "Sale"), (16, "Giocatori"), (1, "Gare")])
        + """
      </div>
    </div>
    <div style="margin-top: -12px">"""
        + tessera_gara()
        + sezione("Sale", didascalia="giocatori")
        + righe(SALE_BO, fondo=0)
        + sezione("Più lontano")
        + gara_riga("19", "AGO", "Open di Modena", "41 km · 3 posti liberi")
        + """
    </div>
  </div>"""
    )


TAVOLE = [
    ("HomeBDesktop", "Home B al computer: gara in programma", d1),
    ("Posizione1", "Posizione: primo arrivo", p1),
    ("Posizione2", "Posizione: cerca la città", p2),
    ("Posizione3", "Posizione: non disponibile", p3),
    ("HomeB0", "Home B: non c'è niente", b0),
    ("HomeB1", "Home B: sale e giocatori, nessuna gara", b1),
    ("HomeB2", "Home B: gara in programma", b2),
    ("HomeB3", "Home B: gara in corso", b3),
    ("Gara1", "Nuova gara: semplice", g1),
    ("Gara2", "Gara di chi organizza per la prima volta", g2),
    ("Gara3", "Dopo la gara: il giudizio", g3),
]

LARGHE = {"HomeBDesktop": 1280}
BASSE = {"HomeBDesktop": 800, "Posizione2": 560, "Posizione3": 600, "Gara3": 700}
OUT.mkdir(parents=True, exist_ok=True)
for nome, titolo, f in TAVOLE:
    (OUT / f"{nome}.dc.html").write_text(
        PAGE.replace("@TITLE@", titolo)
        .replace("@BODY@", f())
        .replace("@MINH@", str(BASSE.get(nome, 844)))
        .replace("@W@", str(LARGHE.get(nome, 390))),
        encoding="utf-8",
    )
    print(nome)
