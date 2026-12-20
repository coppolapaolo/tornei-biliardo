# [088] La zona è una città più un raggio, con l'elenco delle città offline

**Data**: 2026-12-20
**Stato**: Accepted
**Decisori**: Paolo Coppola (progetto «accoglienza», 13/11–20/12/2026), Claude
**Correlati**: ADR-034 (prossimità, posizione mai salvata), ADR-035
(onboarding), ADR-036 (segnale-domanda), ADR-028 (allowlist), GAMIFICATION_V3
§10-bis; consegna in `docs/redesign-7c/accoglienza/README.md`, «Zona e
posizione»

## Contesto

L'app deve poter crescere in zone dove non la conosce nessuno: chi arriva —
spesso senza account — deve vedere in pochi secondi cosa c'è vicino a lui. La
home pubblica «vicino a te» (PR successiva) ha bisogno di una risposta sola
alla domanda **«qual è la zona di chi sta guardando?»**, valida per
registrati e anonimi.

Fino a qui la geografia aveva tre pezzi scollegati:

* `User.home_city`, testo libero scritto nell'onboarding o nel profilo;
* le coordinate delle sale, spesso vuote;
* il «centroide della città» (`AvailabilityService.city_centroid_for`): la
  media delle coordinate delle sale con quel nome di città. Una città senza
  sale con coordinate non aveva un centro.

GAMIFICATION_V3 §10-bis prevedeva già un elenco **offline** delle città
(GeoNames) per cercare mentre si scrive e per trovare la città più vicina alla
posizione del telefono, senza servizi esterni a runtime.

## Decisione

### 1. La zona è una città più un raggio

`Zona` (`models/location/zona.py`) è una città dell'elenco più un raggio fra
**30, 50 e 100 km**; 30 di partenza. Qualunque altro raggio letto da cookie o
da modulo diventa 30. Il centro della zona sono le coordinate **della città**:
nessuna coordinata di persona entra nel modello.

`ZonaService` è l'unico posto che risponde alla domanda; le pagine passano da
`routes.zona.zona_corrente()`.

### 2. Dove vive la zona

* **Registrato**: nel profilo. `User.home_city` resta il nome mostrato; si
  aggiungono `home_city_id` (la città dell'elenco, FK su `citta`) e
  `home_radius_km` (NULL = 30). Scegliere la zona da registrato scrive il
  profilo: la zona e la «città dove giochi» sono la stessa cosa.
* **Anonimo**: in un cookie dedicato, `zona`, con valore `<id città>:<raggio>`,
  durata un anno, `HttpOnly`, `SameSite=Lax`, `Secure` come il cookie di
  sessione.
* **Registrato senza città** che aveva scelto la zona prima di registrarsi:
  vale il cookie, e l'onboarding lo propone come città.

**Perché un cookie e non la sessione.** La sessione di Flask è anch'essa un
cookie firmato (niente memoria di processo, quindi i tre processi uWSGI non
sono un problema in nessuno dei due casi), ma la sua durata dipende dal login
(ADR-064: 30 giorni per chi spunta «Resta collegato», fine del browser
altrimenti) e il logout la svuota. La zona di chi non ha un account deve
sopravvivere «fra una visita e l'altra» senza legarsi a quelle regole. Il
cookie non è firmato perché non ne vale la pena: contiene solo una scelta di
chi lo porta, e chi lo altera cambia solo ciò che vede lui. Si rilegge sempre
contro l'elenco: un id che non esiste è «nessuna zona».

È un cookie di funzionalità chiesto dall'utente (lo scrive solo la sua scelta
esplicita): non richiede consenso, ed è descritto nell'informativa.

### 3. La posizione del telefono

Si usa al momento, solo per trovare il comune più vicino (`POST /zona/vicina`),
e non si salva: si salva la città (regola dell'ADR-034). Tre accorgimenti:

* è un **POST**: in una query string le coordinate finirebbero nella riga
  dell'access log;
* il browser le manda **arrotondate a due decimali** (circa un chilometro):
  bastano a indicare un comune;
* oltre **30 km** dal comune più vicino la risposta è «nessuna città» e il
  foglio mostra «Posizione non disponibile»: meglio chiedere di scrivere la
  città che proporne una lontana. La ricerca per nome fa lo stesso lavoro,
  mai un vicolo cieco.

### 4. L'elenco delle città: GeoNames, offline, solo Italia, solo comuni

* Fonte: GeoNames, dump `cities500` più i nomi alternativi italiani
  (`alternatenames/IT.zip`), licenza **CC BY 4.0**. L'attribuzione sta nel
  footer di ogni pagina («Città: GeoNames (CC BY 4.0)») e in
  `data/geonames/LEGGIMI.md`.
* Solo l'**Italia** per ora. La colonna `paese` c'è già, perché aggiungere un
  paese non chieda di cambiare lo schema.
* Solo i **comuni** (codici PPLA, PPLA2, PPLA3, PPLA4, PPLC): 8.377 righe.
  Frazioni e quartieri (PPL, PPLX) restano fuori: «la città più vicina» deve
  essere un nome che chi gioca riconosce come la propria città, non
  «Circoscrizione VIII». Il prezzo: Mestre, Ostia e simili non si trovano per
  nome, e si sceglie il comune (Venezia, Roma).
* I nomi sono quelli **italiani**: il dump scrive i capoluoghi in inglese
  («Rome», «Milan»). Quando GeoNames ha il nome con lingua `it` vince quello,
  che di solito è anche il nome ufficiale del comune. Nell'Alto Adige alcuni
  restano bilingui («Brennero - Brenner»): si trovano lo stesso per prefisso.
* Il file versionato è `data/geonames/citta_it.tsv` (546 KB, circa 200 KB
  compresso), generato da `scripts/genera_citta_it.py` partendo dai dump
  scaricati a mano. La migration `20261220_citta_e_zona` lo carica nella
  tabella `citta` aggiornando le righe per `id` (il geonameid, stabile fra un
  dump e l'altro): idempotente, e rilanciabile dopo una rigenerazione.
* La chiave di ricerca (`chiave`) è il nome in minuscolo, senza accenti né
  apostrofi (`utils.geo.normalizza_nome_citta`), calcolata quando si genera il
  file. Un test controlla che coincida con quella della ricerca.

### 5. I nomi scritti a mano restano

Nessun backfill. Chi aveva scritto la città a mano la tiene com'è: la zona la
ritrova **per nome** (con omonimi vince il comune più popoloso), e se il nome
non è nell'elenco la zona tiene quel nome con il centro delle sale di quella
città, se ce ne sono. Il campo città dei moduli la mostra con l'invito a
sceglierla dall'elenco; salvato senza toccarlo, resta com'era. Un nome scritto
a mano si collega all'elenco solo se indica **un comune solo**.

### 6. Quanti giocatori ci sono in una città

Le città «dove si gioca già» contano i giocatori che hanno quella città nel
profilo (anche scritta a mano) e le sale attive. Sotto **tre** giocatori il
conto non si mostra: «1 giocatore a Bolognola» indica una persona.

## Alternative Considerate

### Alternativa 1: nominatim o un altro geocoder online

- **Pro**: precisione fino all'indirizzo, nessun file da mantenere.
- **Contro**: dipendenza esterna a runtime (whitelist di PythonAnywhere,
  limiti d'uso, attribuzione), la posizione di chi guarda mandata a terzi.
  Scartata già da GAMIFICATION_V3 §10-bis.

### Alternativa 2: la zona dell'anonimo nella sessione

- **Pro**: nessun cookie in più.
- **Contro**: durata legata al login e al logout (vedi sopra).

### Alternativa 3: salvare le coordinate della zona sul profilo

- **Pro**: una query in meno.
- **Contro**: è proprio ciò che l'ADR-034 esclude; e con la città
  dell'elenco le coordinate si leggono da lì.

### Alternativa 4: tutto `cities500` (Europa compresa)

- **Pro**: pronta per l'estero.
- **Contro**: 185.000 righe, ricerca rumorosa, e la consegna dice «per ora
  solo l'Italia». Il passo resta piccolo: un file in più e la colonna `paese`.

## Conseguenze

### Positive

- Una risposta sola alla domanda «dove sei?», per registrati e anonimi.
- Ogni città ha un centro anche senza sale con coordinate.
- La privacy resta quella dell'ADR-034: si salva una città, mai una posizione.

### Negative

- Un file di dati da 546 KB nel repository, da rigenerare a mano se serve.
- Frazioni e quartieri non si trovano per nome.

### Rischi

- `AvailabilityService.city_centroid_for` (segnale-domanda, candidati
  direttori, classifica locale) usa ancora il centroide delle sale: non legge
  l'elenco. Allinearlo alla zona è un passo successivo, che cambia chi conta
  nei raggi di quelle funzioni e va deciso a parte.

## Note Implementative

- Modello: `models/location/citta.py` (`Citta`); servizio
  `models/location/zona.py` (`Zona`, `ZonaService`, `RAGGI_KM`).
- Route: `routes/zona.py` — `GET /zona/citta`, `POST /zona/vicina`,
  `POST /zona`; tutte aperte all'anonimo in `ENDPOINT_ROLES`, e le prime due
  esenti dal redirect dell'onboarding.
- Interfaccia: `templates/components/_dove_giochi.html` (foglio «Dove
  giochi?» e campo città) e `static/js/dove_giochi.js`; tavole Posizione2 e
  Posizione3. Il foglio ha due modi: `zona` (home pubblica) e `campo`
  (onboarding, profilo).
- Test: `tests/new/unit/test_zona.py`, `tests/new/unit/test_citta_offline.py`,
  `tests/new/integration/test_zona_route.py`.

## Riferimenti

- https://www.geonames.org · https://creativecommons.org/licenses/by/4.0/
- `docs/redesign-7c/accoglienza/README.md`, «Zona e posizione»
