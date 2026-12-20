# [090] Il modulo della gara singola: Semplice o Completa

**Data**: 2026-12-20
**Stato**: Accepted
**Decisori**: Paolo Coppola

## Contesto

Il modulo della gara singola (`templates/admin/gara_create_standalone.html`)
è un wizard in quattro passi con una trentina di campi: abbinamenti, dispari,
catene degli spareggi, gironi, fase finale, limite di tempo, regole di
apertura, listino. È giusto per chi dirige gare da anni, ed è troppo per chi
organizza la prima: il progetto «accoglienza» apre la creazione delle gare a
più persone (ADR-089), e quelle persone arrivano proprio da qui.

Il committente ha deciso (consegna `docs/redesign-7c/accoglienza/README.md`,
«Modulo semplice e completo»):

1. in cima al modulo un selettore **Semplice / Completa**, che si ricorda
   **per utente**;
2. chi ha già creato una gara parte da «Completa», gli altri da «Semplice»; il
   completo resta quello di oggi;
3. il semplice chiede cinque cose: quando, dove, disciplina, formato,
   distanza; i formati sono **Girone all'italiana** (da 3 a 8 giocatori) ed
   **Eliminazione diretta** (da 4 a 32);
4. tutto il resto prende i valori di partenza, e l'invio passa dallo stesso
   controllo del completo: **il semplice precompila, non è una seconda
   strada**, come i preset (ADR-082);
5. «Provala prima» porta alla gara di prova (ADR-058).

## Decisione

### Un modulo solo, due viste

Il semplice è un pannello **senza campi propri da inviare**: i suoi comandi
non hanno `name` e scrivono nei campi del completo, che restano nel form —
nascosti — con i loro valori di partenza. Il server riceve sempre lo stesso
modulo e lo legge con `GaraFormParser`, con gli stessi controlli
(`validate_strategy`, `bracket_derived_fields`, il servizio della gara).

Da qui discendono due proprietà che non vanno difese con codice apposta:

* una gara creata dal semplice è **uguale campo per campo** a quella creata
  dal completo con gli stessi cinque valori (presidio:
  `tests/new/integration/test_modulo_semplice_o_completo.py`, che legge i
  valori di partenza dalla pagina come farebbe un browser);
* passare dal semplice al completo **non perde niente**: i valori sono già nei
  campi del completo. Vale anche al contrario: il semplice mostra ciò che c'è
  nei campi, e non riscrive una scelta fatta nel completo che non sa
  rappresentare (una disciplina o un formato fuori dalle sue tre e due voci
  restano come sono, e il pannello non ne accende nessuna).

I valori del semplice che non coincidono coi default del completo —
disciplina Palla 9, formato girone coi suoi limiti, distanza al 5 — il
pannello li scrive **solo nei campi che nessuno ha toccato**, cioè ancora al
valore arrivato dal server (`defaultValue`, `defaultSelected`): sempre quando
la pagina si apre in semplice, e passando dal completo solo se là quei campi
sono rimasti come erano. Una scelta fatta nel completo, a mano o da un preset,
non si riscrive. La distanza di partenza del completo resta al 4: il completo
non cambia. _Precisato il 2026-12-20 dopo la revisione della PR #787: la
prima versione applicava i valori anche a una strategia scelta nel completo,
alla prima apertura del semplice._

I salvataggi del selettore partono in fila, uno dopo la risposta del
precedente: con due tocchi ravvicinati sul DB resta l'ultima scelta.

### Le uniche regole del semplice

Stanno in `models/competition/modulo_gara.py`:

* **i due formati coi loro limiti** (`FORMATI_SEMPLICI`): scegliere il formato
  scrive strategia, minimo e massimo di iscritti. Girone: da 3 a 8, dove 3 è il
  più piccolo girone che `RoundRobinStrategy` accetta (tre turni, ognuno
  riposa una volta); il completo continua a partire da 6. _Nota del
  2026-12-20: in prima stesura il minimo era il 6 del completo, e il
  semplice diceva «fino a 8» partendo da 6; il committente ha deciso il 3._ Eliminazione diretta: minimo 4, che è
  `minimum_players_for` (il tabellone più piccolo del dominio, non un numero
  scritto qui), massimo 32 posti. `SPECIFICHE.md` dice minimo e massimo
  «opzionali» e non contraddice nessuno dei due;
* **il nome**, che il semplice non chiede: lo compone il server da disciplina
  e data (`nome_composto`, «Palla 9 del 12 agosto»), solo se il modulo dice
  `modulo=semplice` e il nome è vuoto. Il completo continua a pretenderlo;
* **quale modulo si apre** (`modulo_di_partenza`).

### Dove si ricorda la scelta

Su `User.modulo_gara` (`semplice`/`completa`, NULL = mai scelto), sul DB e non
nel browser: la scelta si ritrova su un altro telefono. Il selettore sta da
solo, senza una riga che lo spieghi: la tavola ne aveva una («La prossima volta
si apre come l'hai lasciata») e il committente l'ha tolta. Si scrive a ogni cambio
del selettore (`POST /admin/gara/modulo`, «la prossima volta si apre come l'hai
lasciata», anche se la gara non la crei) e a ogni creazione.

Chi non ha mai scelto parte dal completo se ha già creato una gara vera: una
gara singola che dirige, o una gara di un campionato che dirige. Le
competizioni di prova non contano.

### «Provala prima»

La gara di prova è la stessa gara con la spunta `is_prova` (ADR-058): la riga
spunta la casella del completo e invia il modulo. Senza data la prova si fa
oggi. Al limite di prove aperte la riga si spegne con la spiegazione, e il
server rifiuta comunque.

## Alternative Considerate

### Alternativa 1: una route e un parser del semplice

**Descrizione**: un modulo a sé con cinque campi, e una funzione che
costruisce i `kwargs` di `GaraService.create_gara`.

- **Pro**: markup e server più piccoli.
- **Contro**: è la seconda strada che la consegna esclude. I default
  andrebbero ricopiati, e divergerebbero alla prima modifica del completo —
  il difetto che `routes/CLAUDE.md` chiama «drift silenzioso».

### Alternativa 2: ricordare la scelta nel browser

**Descrizione**: `localStorage`, come la modalità aiuto.

- **Pro**: nessuna colonna, nessuna route.
- **Contro**: la consegna chiede la scelta «per utente»; chi passa dal
  computer al telefono la perderebbe.

### Alternativa 3: il semplice impone i suoi valori a ogni apertura

**Descrizione**: tornando al semplice, rimettere girone, Palla 9 e al 5.

- **Contro**: cancellerebbe in silenzio ciò che si è scelto nel completo.

## Conseguenze

### Positive

- I direttori esperti non vedono differenze, salvo il selettore.
- Una regola nuova del completo vale subito anche per il semplice.

### Negative

- Il semplice dipende dal JavaScript: senza, i suoi comandi non scrivono nei
  campi. Vale già per il completo, che è un wizard.
- Il semplice e il completo partono da minimi diversi per il girone, 3 contro
  6: chi passa dal semplice al completo vede il 3 che il semplice ha scritto.
  Anche la prima gara di chi organizza si gioca da 3 iscritti (#791), quindi
  il 3 vale per tutti.

### Rischi

- Chi apre il completo, sceglie per esempio Amalfi e torna al semplice crea
  una gara Amalfi: il pannello non accende nessun formato, ma non la cambia.

## Note Implementative

- Dominio: `models/competition/modulo_gara.py`.
- Route: `routes/admin/competition/crud.py` (`create_gara_standalone`,
  `ricorda_modulo_gara`); allowlist in `utils/feature_flags.py`.
- Interfaccia: `templates/admin/_gara_modulo_semplice.html`,
  `static/js/modulo_semplice.js`, sezione in fondo a `static/css/theme-7c.css`.
- Migration: `migrations/20261220_user_modulo_gara.py`.

## Riferimenti

- ADR-058 (gara di prova), ADR-082 (preset: precompilano soltanto), ADR-089
  (chiunque organizza).
- Tavola `Gara1` del progetto «accoglienza».
