---
name: deploy
description: Portare il codice in produzione su PythonAnywhere, e diagnosticare cosa non ha funzionato. Attiva quando si parla di deploy, scheduled task, variabili d'ambiente di produzione, GlitchTip, o quando uno script da console/task si comporta diversamente dalla web app.
---

# Deploy e operativita' in produzione

Il dettaglio operativo che serve **al momento del deploy** o di una diagnosi in
produzione. Le quattro cose che servono anche fuori da qui — «il merge su `main`
non deploya», il divieto di push diretti su `main`, il divieto di rimettere
`journal_mode=WAL`, e il titolo della PR che decide la versione — restano in
`CLAUDE.md`, perche' devono essere in contesto sempre, non solo quando si deploya.

**URL di produzione**: https://www.torneibiliardo.it

```bash
# Deploy manuale
cd /home/paolocoppola/mysite
git pull origin main
# ATTENZIONE: migrations SOLO con web app Disabled (tab Web)!
venv/bin/python migrations/runner.py
# poi Reload dal tab Web
```

**PythonAnywhere Scheduled Tasks** (daily):
- `scripts/auto_deploy.py`: git pull, pip install, migrations e reload. Le
  migrations girano SOLO se pendenti e con la web app disabilitata via API
  (Disable → migrate → Enable; token da `$API_TOKEN`). Senza token si ferma
  con istruzioni manuali. **Legge le env di produzione dal file WSGI**
  (`read_wsgi_env`, parsing AST senza eseguirlo): il task è un processo
  separato e non le eredita, e senza `ENCRYPTION_KEY` una migration sui PII
  non solleva — fallisce la decifratura, il backfill resta vuoto e la
  migration risulta comunque applicata (incidente 2026-06-25, vedi sotto). Se
  ci sono migrations pendenti e la chiave non è ricavabile, il deploy si ferma.

  > ⚠️ **Ogni scheduled task va configurato con `venv/bin/python`, mai con
  > `python` nudo** (incidente 2026-08-17). Su PythonAnywhere `python` è
  > l'interprete **di sistema**, e da lì `pip install` non ha i permessi per
  > scrivere: falliva, `install_dependencies` tornava `False` e lo script
  > stampava un WARNING e proseguiva fino al reload. Invisibile da febbraio ad
  > agosto perché in sei mesi non era stata aggiunta nessuna dipendenza — ogni
  > `pip install` era un no-op, e un no-op fallito non si distingue da uno
  > riuscito. Al primo pacchetto nuovo (PyYAML) `/aiuto` ha risposto **500 per
  > due giorni**, sopravvivendo a due deploy; verificato dopo: il pacchetto non
  > era né in `venv/` né in `~/.local`.
  >
  > Dal 2026-08-17 lo script risolve l'interprete da solo (`venv_python()`) e
  > **si ferma** se `pip install` fallisce, invece di ricaricare con le
  > dipendenze vecchie. Presidio: `tests/new/unit/test_deploy_usa_il_venv.py`.
  >
  > La regola vale per **tutti** i task, non solo per questo: uno script che
  > importa l'app col python di sistema si porta dietro i pacchetti di sistema
  > di PythonAnywhere. È da lì che veniva il «set di pacchetti diverso» citato
  > più sotto a proposito di `pyOpenSSL`/`pymongo`.

  > ⚠️ **Un deploy che si ferma dopo il pull riporta il disco al commit di
  > partenza** (`ripristina_codice`, `git reset --keep`), dal 2026-10-08.
  > Quella notte il `disable` ha risposto `502` e lo script si è fermato senza
  > migration, ma col codice nuovo già sul disco. Una web app non ricaricata
  > **non resta sul codice vecchio**: i moduli già importati sono vecchi,
  > template e import tardivi nuovi. Il risultato sono stati 500 su
  > `ClassificationSystem.POINTS` e su `ssr_fino_al` non definito, mentre i
  > processi nuovi (`daily_jobs`) trovavano lo schema senza `gara.points_win`.
  > Le chiamate all'API ora si ritentano tre volte sui 5xx. Presidio:
  > `tests/new/unit/test_auto_deploy_ripristino.py`.

  > ⚠️ **Nelle notti senza commit nuovi lo script decide se reinstallare con
  > `scripts/requirements_check.py`**, lanciato col venv: confronta
  > `requirements.txt` coi metadati dei pacchetti installati usando `packaging`.
  > Fino al 2026-09-14 lo chiedeva a `pip install --dry-run -q`, e sbagliava nei
  > due sensi: con pip 22 l'opzione non esisteva, il comando falliva e ogni
  > notte c'erano `pip install` e reload inutili; con pip 26 esiste, ma `-q`
  > zittisce «Would install» e un pacchetto mancante risultava installato. Se
  > il controllo non riesce a rispondere si reinstalla, e il log dice perché.
  > Presidio: `tests/new/unit/test_requirements_check.py`.
  >
  > **Ogni riga del log porta l'orario UTC** (`log()`), come i log della web
  > app: serve a incrociarlo col server log, per esempio per misurare quanto
  > dopo il `disable` i worker si fermano davvero.
- `scripts/backup_db.py`: backup giornaliero del DB (rotazione 7 copie in
  `backups/`).
- `scripts/daily_jobs.py`: **punto d'ingresso unico dei lavori di dominio
  giornalieri** (oggi: ciclo di vita dei segnali-domanda). Gli slot scheduled
  task su PythonAnywhere sono limitati, quindi un nuovo job quotidiano si
  aggiunge alla mappa `JOBS` dello script — **non** come nuovo task, e **non**
  dentro `auto_deploy`/`backup_db` (il primo esce prima del tempo quando non ci
  sono modifiche, il secondo non deve dipendere dal codice applicativo). Ogni
  job è isolato; exit code ≠ 0 se almeno uno fallisce. `venv/bin/python
  scripts/daily_jobs.py <nome>` per lanciarne uno solo. Ogni job, come la copia
  del database e il deploy, scrive com'è andato in `instance/lavori/`: lo mostra
  la pagina «Salute» dell'amministratore (ADR-127).

**Variabili d'ambiente richieste in produzione** (nel WSGI file
`/var/www/www_torneibiliardo_it_wsgi.py`): `FLASK_ENV=production` e
`ENCRYPTION_KEY` (la chiave cifra i PII — rotazione con
`scripts/rotate_encryption_key.py`, procedura nel docstring). Il fail-fast
scatta al **primo uso** della cifratura — cioè al primo PII toccato, non
all'import: `_resolve_key_string` è invocata da `_initialize_cipher`, che dal
2026-08-17 parte da `EncryptionManager._ensure_cipher()` e non più dal
costruttore. Il singleton eager derivava il cipher all'import di
`utils.encryption`, cioè **prima** che gli scheduled task avessero caricato le
env dal WSGI: la chiave usata era quella di sviluppo (nel log "Using default
encryption key" *precede* la riga delle env lette) e ogni email/telefono si
decifrava a stringa vuota, senza errori. Gli script da console che toccano PII
vanno comunque lanciati con `ENCRYPTION_KEY='...' venv/bin/python scripts/...` (la
console non eredita le env del WSGI; `auto_deploy.py` se le legge da solo,
vedi sopra).

**Variabili facoltative**: `PUBLIC_BASE_URL` è l'origine di **ogni link nelle
email** (verifica, reset password, attivazione di un non registrato). Nel WSGI
**non c'è, e va bene così**: in produzione `Config.environment_settings()` usa
`https://www.torneibiliardo.it` (`config.py`). Si imposta solo se il sito
cambia dominio. Non si torna mai a `request.host_url`: con un header `Host`
falsificato il link col token arriverebbe a un dominio altrui (presa
dell'account, ADR-086 emendamento 2026-10-19; un solo helper,
`utils/indirizzo_pubblico.py`). Se la variabile c'è con un valore sbagliato,
vince lei: è l'unico modo di rompere i link.

`LETTURA_UNICA=false` spegne la transazione di lettura unica delle pagine
(ADR-106, ultimo emendamento) **senza un deploy**: si aggiunge al WSGI
`os.environ["LETTURA_UNICA"] = "false"` prima dell'import dell'app, poi Reload.
Serve se i salvataggi rallentano o compaiono risposte 503 «Riprova fra un
momento». Senza la variabile è accesa.

**⚠️ Migration sui PII senza chiave (incidente 2026-06-25)**: il fail-fast
richiede `FLASK_ENV=production`. In console/task quella variabile non c'è,
quindi la mancanza di `ENCRYPTION_KEY` degrada in silenzio sulla chiave di
sviluppo. `20260625_add_email_hash` è girata così dallo scheduled task: la
decifratura falliva su ogni riga, il guard interno saltava (giustamente, per
non scrivere hash sbagliati) e il risultato è stato **0 hash su 37 utenti**,
con la migration marcata come applicata e quindi mai ritentata. Effetto:
recupero password muto per cinque settimane — `request_password_reset`
ritorna `True` anche a utente non trovato, per non esporre l'enumerazione
degli account, quindi nessun errore da nessuna parte. Diagnosi:
`SELECT COUNT(*) FROM user WHERE email IS NOT NULL AND email != '' AND
(email_hash IS NULL OR email_hash = '') AND deleted_at IS NULL`.

**Monitoring (GlitchTip)**: DSN in `GLITCHTIP_DSN` (WSGI). In `app.py`
`traces_sample_rate` deve restare **0.0**: le transaction di performance
contano nella quota GlitchTip Free (1000 eventi/mese) — con 0.1 la quota si
è esaurita in un giorno e il throttling scartava anche gli error event
(sintomo: retry `SSLEOFError ... /api/<id>/envelope/` nell'error log PA,
2026-06-10). Nota: ogni reload della web app ha una finestra di ~30s di
`502-backend` mentre l'app riparte — è normale, non un crash.

Sempre in `app.py`, `auto_enabling_integrations` deve restare **False** con le
integrazioni dichiarate a mano (`FlaskIntegration`, `SqlalchemyIntegration`,
`LoggingIntegration`):
di default `sentry_sdk.init` importa ~40 moduli di integrazione per scoprire
quali pacchetti ci sono, e su PythonAnywhere quel giro vede anche i pacchetti
di sistema. `pymongo` trascina un `pyOpenSSL` incompatibile con la
`cryptography` installata, quindi ogni script da console o scheduled task
moriva in `create_app` su `AttributeError: module 'lib' has no attribute
'X509_V_FLAG_NOTIFY_POLICY'` (la web app no: set di pacchetti diverso).
`LoggingIntegration` va chiesta dalla 3 dell'SDK: senza, un errore che il codice
cattura e scrive nel log non arriva più, e nessuno se ne accorge.

E `auto_session_tracking` deve restare **False** (dal 2026-09-14): di default
l'SDK spedisce una busta `sessions` per le richieste servite, che GlitchTip non
implementa (issue #206 del backend). Probabile origine di molti `Retrying ...
SSLEOFError ... /envelope/` nell'error log, non provata busta per busta.
Presidio: `tests/new/unit/test_glitchtip_no_sessions.py`, che arma l'SDK con le
opzioni vere e guarda cosa arriva al trasporto.

Gli eventi partono **senza i dati delle persone** (dal 2026-12-27):
`data_collection` in `app.py`, `hide_parameters` in `ProductionConfig`. Dalla 3
l'SDK manda di suo tutto ciò che `data_collection` non spegne: a ogni salto di
versione si guarda se è nata una categoria nuova. Una registrazione rifiutata dal
database aveva spedito nome e hash della password. Il prezzo è che su GlitchTip
si vedono URL, traccia e istruzione SQL ma non i valori: per quelli si guarda
il database. Presidio: `tests/new/unit/test_glitchtip_no_dati_personali.py`.

---

## GitHub Actions (`.github/workflows/ci.yml`) — nessun job tocca la produzione

| Job | Quando gira | Cosa fa |
|-----|-------------|---------|
| `scope` | push su `main` **e** PR **verso `main`** | decide se c'è qualcosa da provare: su una PR di sola documentazione i job delle prove si saltano |
| `stile-e-tipi`, `unit`, `integration`, `e2e`, `frontend` | come sopra | le prove, insieme, ognuna sul suo runner |
| `test-and-typecheck` | come sopra | riassume le altre: è lo status check richiesto, e una prova nuova va nei suoi `needs`. Il workflow ha `on: push: branches: [main]` e `pull_request: branches: [main]`, quindi **una PR con base diversa da `main` non fa girare nessun check** e resta bloccata per sempre: le PR impilate vanno riportate su `main` prima del merge |
| `pr-title` | PR verso `main` | titolo in formato Conventional Commits. Status check richiesto |

Il codice, le dipendenze, le migration e il reload li porta **solo**
`scripts/auto_deploy.py`. Dalla CI non si può fare il `git pull`: la console
API di PythonAnywhere vuole una sessione del browser.

> ⚠️ **Non rimettere un reload in CI** (tolto il 2026-09-14). I job
> `check-migrations`, `deploy` e `skip-deploy-notification` facevano un reload
> della web app a ogni merge senza migration nuove: il codice non cambiava,
> perché nessuno aveva fatto pull, ma l'app ripartiva sotto gli utenti
> collegati. Nei log di sei giorni: tutti i 16 errori 5xx caduti su un
> riavvio, 6 il solo 13/09 sui reload della CI, e con tre merge ravvicinati
> alle 16:30 dello stesso giorno i reload si sovrapponevano — `KeyboardInterrupt`
> dentro un import, `lost connection with my emperor`. I secret
> `PYTHONANYWHERE_*` della CI su GitHub non servono più.

Per un hotfix urgente con CI rotta serve togliere temporaneamente la protezione
(`gh api -X DELETE repos/coppolapaolo/tornei-biliardo/branches/main/protection`,
poi riapplicarla).

## Migrations

```bash
python migrations/runner.py                     # Run pending migrations
python migrations/runner.py --status            # Show migration status
python migrations/runner.py --mark-all-applied  # Init existing DB
```

In produzione: **solo con web app Disabled** (tab Web), poi Reload — e con
`venv/bin/python` al posto di `python`, come ogni comando lanciato lì.

## Script che toccano dati storici: dry-run per default

> ⚠️ **`recalc_elo.py` è un dry-run finché non gli si passa `--commit`.**
> Senza, rigioca tutta la storia, stampa cosa cambierebbe e fa rollback: sembra
> aver lavorato, e non ha scritto niente. Vale anche per
> `repair_match_ended_at.py`, `repair_round_classification_racks.py` e
> `scrivi_classifiche_di_turno_mancanti.py` (`--apply`): è la convenzione degli script che toccano dati storici, e va
> verificata sul singolo script invece che ricordata a memoria, perché il nome
> del flag non è lo stesso per tutti.

**Prova su una copia del database di produzione, senza fermare il sito.** Il
dry-run di uno script che ricalcola (classifiche, ELO) scrive dentro una
transazione e poi annulla: per quei secondi tiene il lock di scrittura, e la
web app che prova a scrivere aspetta o fallisce. Per vedere l'esito senza
toccare niente si fa una copia con il comando di backup di SQLite, che è sicuro
anche mentre l'app scrive (un `cp` del file no), e si lancia lo script con
`--database`:

```bash
sqlite3 instance/billiard_campionato.db ".backup /tmp/prova.db"
venv/bin/python scripts/<script>.py ... --database sqlite:////tmp/prova.db
```

`correggi_risultato_gara_conclusa.py` (19/11/2026) corregge un risultato in
una gara già conclusa, che l'app non permette: prova per default, `--commit`
per scrivere, e si **rifiuta da solo** se classifiche o ELO
salvati non coincidono con quelli che il codice ricalcolerebbe sui dati
invariati. In quel caso non va forzato: il messaggio dice dove sta la
differenza, che è un guasto da capire prima.

## Gli avvisi sul telefono

Si accendono con una variabile nel file WSGI, `VAPID_PRIVATE_KEY` (ADR-114).
La stampa `venv/bin/python scripts/genera_chiave_push.py`, **una volta sola**:
cambiarla scollega tutti i telefoni. Poi Reload. Senza, gli avvisi sono spenti
e le pagine non ne parlano. La prova: «Manda una prova» in Notifiche → Avvisi
sul telefono.

## Env di produzione negli script da console/task

Console e scheduled task sono processi separati e **non ereditano** le variabili
dal file WSGI, quindi `create_app("production")` fallirebbe subito su
`SECRET_KEY`. Uno script che avvia l'app chiama **`bootstrap_and_create_app()`**
da `scripts/prod_env.py`: legge le env dal WSGI (riusa `read_wsgi_env` di
`auto_deploy`, parsing AST senza eseguirlo), esce dicendo cosa manca e da dove
dovrebbe arrivare, e **poi** importa l'app. Un valore passato a mano sulla riga
di comando resta prioritario. Se lo script tocca i PII gli si passa
`required=PRODUCTION_REQUIRED + ("ENCRYPTION_KEY",)`, altrimenti la decifratura
degrada in silenzio sulla chiave di sviluppo (incidente 2026-06-25).
`auto_deploy.py` resta autonomo di proposito: è il punto d'ingresso del deploy e
non importa nulla dal progetto.

> ⚠️ **`from app import create_app` in cima a uno script è un guasto**, non
> uno stile. L'import esegue `config.py`, che legge `os.environ` — e a quel
> punto `bootstrap_or_exit()` non l'ha ancora popolato. Il valore congelato
> resta per sempre. È così che `daily_jobs.py` (giornaliero) e
> `send_match_reminders.py` (orario) sono morti a ogni esecuzione con
> `RuntimeError: SECRET_KEY env var must be set in production` — con nel log,
> la riga prima, la conferma di aver letto proprio `SECRET_KEY`: le due righe
> raccontano momenti diversi. Dal 2026-08-17 `config.py` rilegge l'ambiente in
> `Config.environment_settings()` (applicata da `create_app`) e il cipher PII
> si deriva al primo uso, quindi l'ordine non è più fatale; resta però
> l'unica regola facile da rispettare, ed è presidiata staticamente da
> `tests/new/unit/test_script_import_order.py`. Gli script di analisi che si
> lanciano a mano in sviluppo (`diagnose_elo.py`,
> `set_gara_handicap.py`) **non** usano `prod_env` e restano fuori
> dalla regola: non caricano env di produzione, quindi per loro l'ordine non
> significa nulla. Se un domani dovessero girare in produzione, vanno prima
> agganciati a `bootstrap_and_create_app`. `recalc_elo.py` invece usa già
> `bootstrap_and_create_app` e gira in console di produzione.

> ⚠️ `scripts/send_match_reminders.py` è **registrato** e gira ogni ora
> (confermato dal log del 2026-08-17). Non è accorpabile a `daily_jobs.py`:
> quello è il runner dei lavori *giornalieri*. Lo script era nato
> presupponendo di girare ogni 15 minuti, ma gli scheduled task di
> PythonAnywhere non scendono sotto l'ora: finestra e cadenza sono ora
> entrambe orarie, così il promemoria arriva fra le 2 e le 3 ore prima del
> match.
>
> Dal 2026-09-29 lo stesso task manda anche le **notifiche accorpate** delle
> modifiche alle gare (ADR-075, `AvvisiModifiche.invia_scaduti`): non serve
> un secondo scheduled task. Se il task si ferma, le notifiche restano in
> attesa (tabella `settings_notice`) e partono al primo giro utile, o dal
> pulsante «Invia ora» nella pagina di modifica della gara.

## Una pagina è lenta: dove va il tempo

- **Una pagina precisa**: aprila da amministratore e guarda `Server-Timing` nella
  scheda Rete del browser. Dice quante query ha fatto, quanto tempo ci ha messo
  il database e quanto la richiesta intera (`utils/tempi_di_risposta.py`). Agli
  altri utenti l'header non arriva.
- **Il disco**: `venv/bin/python scripts/misura_disco.py` in una console. Legge
  soltanto e si lancia col sito acceso; dice quanto costa ogni query fuori e
  dentro una transazione, e quanto pesa su una pagina intera.

## L'ELO prevede bene i triangoli?

`venv/bin/python scripts/calibrazione_elo.py` in una console. Legge soltanto e
si lancia col sito acceso; confronta ogni partita con l'ELO che i due avevano
prima di giocarla, e dice se le categorie sono collegate fra loro. Stampa solo
conteggi e medie, nessun nome.

`venv/bin/python scripts/partenze_handicap.py`, alle stesse condizioni, cerca da
quanto deve partire ogni categoria nella forza per l'handicap
(`models/rating/forza.py`).

---

## SQLite su NFS: diagnosticare un `malformed`

Il divieto di `journal_mode=WAL` sta in `CLAUDE.md` perché deve valere sempre
(ADR-045). Qui il corollario diagnostico, che serve solo davanti al guasto:

Un `database disk image is malformed` che **sparisce con un reload** non è un
file corrotto — è il WAL, e il file può essere intatto. Le due cose si
distinguono solo con `PRAGMA integrity_check`, da rifare **dopo** il checkpoint
(`PRAGMA journal_mode=DELETE`), perché è lì che un'eventuale incoerenza si
materializza su disco.

Il WAL coordina i processi con un file `-shm` in **memoria condivisa via mmap**,
che su NFS non è coerente: bastavano la web app e uno scheduled task, senza
nessuno alla console. Ecco perché la regola «script di scrittura solo con web
app Disabled», da sola, non avrebbe mai fermato i due incidenti del 2026-06-10 e
2026-08-17.

## Cambiare la versione di Python in produzione

Fatto una volta, il 27/09/2026: da 3.10 a 3.12, perché 3.10 usciva dal
supporto a fine ottobre e SQLAlchemy 2.1 vuole almeno 3.11. La versione di
produzione è scritta in **`.python-version`**, e la CI la legge da lì
(`test_python_di_produzione.py`). Quel file si cambia **dopo** aver migrato la
produzione, mai prima: se no la CI approva ciò che in produzione non si
installa.

**Le versioni disponibili dipendono dall'immagine di sistema** (Account →
System Image). `haggis` arriva a 3.10; `innit` (Ubuntu 22.04) ha 3.11, 3.12 e
3.13, e conserva anche 3.10. Gli interpreti stanno in `/usr/local/bin`, non in
`/usr/bin`: `ls /usr/local/bin/python3*` è il controllo giusto. Il venv del
2023 era nato da `~/.local/bin/python3`, un link a `/usr/local/bin/python3.10`.

**Il venv si chiama `venv` e si ricrea, non si rinomina**: il nome è scritto
in `auto_deploy.py` (`venv_python()`), negli scheduled task e nelle istruzioni
degli script. Un venv rinominato ha i percorsi sbagliati negli script di
`bin/`. Il vecchio si mette da parte con `mv`, e resta la strada per tornare
indietro.

```bash
# 0. Momento tranquillo: nessuna gara in corso, auto_deploy e backup_db non
#    nella prossima ora. Poi un backup.
cd ~/mysite && venv/bin/python scripts/backup_db.py
# 1. Tab Web → Disable. 2. Se serve, Account → System Image.
# 3. In una console Bash NUOVA (quelle aperte restano sull'immagine vecchia):
rm -rf ~/.cache/pip                       # consigliato dalla guida di PythonAnywhere
mv venv venv-<immagine>-<versione>        # es. venv-haggis-3.10
python3.12 -m venv venv
venv/bin/python -m pip install -q -r requirements.txt   # ~3 minuti
venv/bin/python scripts/requirements_check.py requirements.txt && echo OK
venv/bin/python migrations/runner.py --status           # importa app e modelli
```

**Con la web app disabilitata il tab Web nasconde la configurazione**,
compreso il menu *Python version*. Riabilitarla prima di cambiarla vorrebbe
dire farla ripartire col Python vecchio sul venv nuovo, cioè fallire a ogni
richiesta. La versione si cambia via API, con l'app ancora ferma
(`$API_TOKEN` c'è già nelle console):

```bash
U=https://www.pythonanywhere.com/api/v0/user/paolocoppola/webapps/www.torneibiliardo.it/
curl -s -H "Authorization: Token $API_TOKEN" $U; echo                        # prima
curl -s -X PATCH -H "Authorization: Token $API_TOKEN" -d "python_version=3.12" $U; echo
```

Poi **Re-enable webapp**. Nell'error log compare la riga «Logging del server
web…» una volta per processo, tre in tutto, e dopo nessun traceback. Gli
scheduled task usano `venv/bin/python` e passano da soli alla versione nuova:
il mattino dopo conviene guardare il log di `auto_deploy`.

**Per tornare indietro**: Disable, immagine vecchia se era cambiata, console
nuova, `rm -rf venv && mv venv-<…> venv`, `python_version` di nuovo alla
versione vecchia via API, Re-enable. Qualche giorno dopo un passaggio riuscito,
il venv vecchio si cancella.
