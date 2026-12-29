# [0124] CSS e JavaScript a un indirizzo che cambia col contenuto

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: PaCo, Claude

## Contesto

In produzione `/static/` lo serve PythonAnywhere, senza passare dall'app. La
cache di un anno che `app.py` metteva su `css/` e `js/` lì non è mai arrivata: i
file escono con `Last-Modified` e senza `Cache-Control`, e nelle mappature
statiche di PythonAnywhere non si può aggiungere (lo dice il loro forum).

Senza `Cache-Control` il browser tiene un file per un decimo della sua età, poi
torna a chiedere se è cambiato. Con un rilascio al giorno succede di continuo.
Misure del 2026-12-29, dal browser di PaCo sul sito vero:

| Cosa | Tempo |
|---|---|
| `theme-7c.css`, «è cambiato?» «no» | 145–175 ms, e la pagina non si disegna |
| `theme-7c.css` da scaricare (89 KB compressi) | 263–288 ms |
| Font Awesome da cdnjs, 157 KB | 30–44 ms |
| Bootstrap, Font Awesome e caratteri dalla cache del browser | circa 30 ms |

## Decisione

1. **CSS e JS si citano con `asset('css/x.css')`**, che dà
   `/asset/<impronta>/css/x.css`. L'impronta è del contenuto, file per file: un
   rilascio che tocca un file fa riscaricare quello, non tutti. Prima
   `?v=ASSET_VERSION` era uno solo, e cambiava per tutti.
2. **Li serve un middleware WSGI** davanti a Flask (`utils/asset.py`), con
   `max-age` di un anno e `immutable`. Niente sessione, permessi, database.
3. **I fogli di stile partono senza commenti e spazi** (`rcssmin`): da 89 a circa
   45 KB compressi. Il sorgente resta commentato, e non c'è un passo di build.
4. **Un'impronta che non è quella di adesso** riceve il file di adesso, con
   `no-store`: una pagina aperta prima di un aggiornamento resta vestita, e il
   file nuovo non finisce sotto il nome vecchio.

## Alternative scartate

- **Portare icone e caratteri sul nostro sito.** Era nella proposta iniziale. Le
  misure dicono il contrario: dalle CDN arrivano in 30–44 ms, da qui un solo
  giro ne costa 140, e il nostro server parla HTTP/1.1 — sei file per volta.
- **Tornare a servire tutto `/static/` da Flask.** Anche immagini e file
  caricati occuperebbero i tre processi, senza guadagno.
- **Un passo di build** che scriva i file minificati: un pezzo in più da far
  girare nel deploy, per un lavoro che costa pochi centesimi di secondo per
  processo.
- **WhiteNoise**: fa di più di quello che serve, e l'indirizzo con l'impronta
  del contenuto sarebbe da scrivere comunque.

## Conseguenze

- Il primo passaggio di ogni browser dopo una modifica occupa un processo
  dell'app per pochi millisecondi a file. È l'unico costo, e poi mai più.
- Immagini, manifesto e `static/vendor/` restano su `/static/`, senza `?v=`:
  hanno la cache che dà PythonAnywhere.
- Un CSS o JS citato con `url_for('static', …)` fa fallire `test_asset.py`.
