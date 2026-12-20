"""La mappa della zona: il fornitore delle tessere (ADR-092).

Un posto solo per l'indirizzo delle tessere di OpenStreetMap, perché lo
leggono in due: la Content-Security-Policy (`app.py`, direttiva `img-src`) e
la pagina che disegna la mappa. Se cambiassero in un posto solo, la mappa
resterebbe grigia senza un errore sul server — è già successo con Google
Analytics, bloccato dalla CSP per settimane.

Regole d'uso del fornitore (https://operations.osmfoundation.org/policies/tiles/):
citazione «© OpenStreetMap contributors» visibile sulla mappa, niente
scaricamenti in massa né precaricamento, il browser manda il suo Referer
(nessun `Referrer-Policy: no-referrer` sulle pagine con la mappa).
"""

#: L'origine delle tessere, per la CSP.
ORIGINE_TESSERE = "https://tile.openstreetmap.org"

#: Il modello d'indirizzo che Leaflet riempie con zoom e coordinate.
URL_TESSERE = ORIGINE_TESSERE + "/{z}/{x}/{y}.png"

#: Lo zoom più alto che chiediamo: oltre non serve a vedere una zona.
ZOOM_MASSIMO = 16

#: La pagina dei diritti d'autore, a cui punta la citazione.
URL_COPYRIGHT = "https://www.openstreetmap.org/copyright"
