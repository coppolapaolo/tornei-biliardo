# TPA ed esercizi — stato del canvas

Canvas: <https://claude.ai/artifact/SM1jiBNtVU9z1ATTvSTwqi> (disegnato e
congelato il 19/09/2026, versionato lo stesso giorno). **46 schermate in 8
pagine**: referto TPA, esercizi (trovare, eseguire, andamento e creazione),
schede di allenamento e istruttori, esami, disegnatore, decisioni.

Il lavoro si esegue a fasi, una per sessione: il piano è in
[`PIANO.md`](PIANO.md). Questo file dice **a che punto è ogni schermata**.

## Come si rigenera

```bash
cd docs/redesign-7c/canvas-tpa-esercizi/sorgenti
python3 gen.py                  # scrive root/project/*.dc.html e canvas.json
../../../../venv/bin/python measure.py   # screenshot in shots/, segna chi «SBORDA»
```

| File | Cosa contiene |
|---|---|
| `kit.py` | gusci (telefono, desktop), icone, tavolo, bersagli, grafici. Token e classi di base li **importa** dal kit del canvas accanto (`../canvas-gara-direttore/sorgenti/gen_gara_direttore.py`), copiati alla lettera da `tokens-7c.css` e `theme-7c.css`; qui si aggiungono le classi `.tpa-*` e i pezzi nuovi |
| `tpa.py` | pagina 1 |
| `esercizi.py` | pagine 2, 3, 4 |
| `schede.py` · `esami.py` · `disegnatore.py` | pagine 5, 6, 7 |
| `boards_extra.py` | l'elenco degli artboard delle pagine 5–7, coi bigliettini |
| `decisioni.py` | pagina 8 |
| `gen.py` | l'elenco delle pagine 1–4 e 8, e la scrittura dell'indice |
| `measure.py` | misura con Playwright: senza `support.js` un `.dc.html` si apre lo stesso in Chromium, e layout e CSS sono quelli veri |
| `canvas.json` | **l'indice pubblicato**, scaricato dal canvas il 19/09. Non è quello che scrive `gen.py` (che finisce in `root/`, non versionato): l'editor del canvas salva da sé — toglie `size` dai bigliettini, aggiunge `w` ai titoli, tiene `attachments` e le posizioni che l'utente sposta a mano. **Una ripubblicazione parte da questo, non da quello generato** |

Ciò che il generatore produce (`sorgenti/root/`, circa 2 MB, e `sorgenti/shots/`)
non è versionato: si rifà in un secondo. Verificato il 19/09: dai sorgenti di
questa cartella escono 46 artboard **identici byte per byte** a quelli che
uscivano dalla cartella di lavoro fuori dal repo, e i sette del TPA coincidono
con quelli pubblicati. Gli altri 39 pubblicati differiscono dai generati per
due sole regole CSS del kit (`.kickrow`, `.ntk`), aggiunte con l'ultima
correzione del TPA e usate solo lì: alla vista non cambia niente, e si
riallineano alla prima ripubblicazione.

**Per ripubblicare** vale la procedura di `PIANO.md` («Ripubblicare il
canvas»): l'utente modifica gli artboard a mano, quindi prima si rilegge il
canvas dal vivo e si portano qui le sue modifiche. Mai `force`.

## Da dove viene

Tre giri sullo stesso canvas, il 19/09/2026, col metodo degli altri due
redesign ([gara del direttore](../canvas-gara-direttore/STATO.md),
[dashboard](../canvas-dashboard/STATO.md)): direzioni a confronto, poi percorsi
completi, poi una pagina di decisioni.

* **Il referto TPA non era mai passato dal redesign 7c**: nessuna schermata nel
  prototipo, JavaScript tutto dentro il template, tastierino che su desktop si
  stira su sei colonne e rompe la disposizione del foglio cartaceo. Tre
  direzioni (A · Ordine, B · Tavolo, C · Foglio vivo): **scelta B**.
* **Per chi usa l'app «esercizi» comprende schede ed esami.** Il primo giro si
  era fermato al catalogo; l'area ha quattro stanze — Esercizi, Schede, Esami,
  Andamento.
* **Una scheda di allenamento e un esame sono la stessa forma**: una sequenza
  ordinata di esercizi con «quanto farne». Il componente che la compone nasce
  con gli esami (fase 3) e lo riusano le schede (fase 6).
* **Generico, con opzioni.** Il materiale di chi insegna davvero serve a capire
  il dominio, non a diventarne la struttura: le differenze fra una scuola e
  l'altra sono opzioni della scheda (livello, soglia, giorni, durata), non
  forme diverse. Nei test della fase 6 si compongono due schede molto diverse
  con lo stesso oggetto.

Le venti decisioni (D1–D20) sono congelate: stanno nella pagina 8 del canvas e,
con le motivazioni, in `PIANO.md`. Cambiano solo con una nota datata.

## Le schermate

Stato: **da fare** · **in corso** · **fatto** · **scartato**. La colonna
«Template» dice cosa c'è oggi; «nuovo» vuol dire che la schermata non ha un
antenato nell'app.

### 1 · Referto TPA — fase 2

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `Main` | A · Ordine | — | — | scartato (D1) |
| `TpaTavolo` | B · Tavolo: tastierino unico, tavolo passato toccando il riquadro, TPA alla pari del punteggio | `individual_match/tpa_referto.html` + `static/js/tpa-referto.js` | #475, #478 | **fatto** |
| `TpaIndietro` | B · Indietro nel referto, in sola lettura | `individual_match/tpa_referto.html` | #479 | **fatto** — è una vista del browser, nessun cursore salvato |
| `TpaRiparti` | B · Ripartire da un turno del passato (D16) | foglio `#tpaRipartiModal` | #479 | **fatto** |
| `TpaFoglio` | C · Foglio vivo | — | — | scartato (D1); l'idea sopravvive su desktop |
| `TpaDesktop` | Desktop a tre colonne | `individual_match/tpa_referto.html` | #481 | **fatto** — tre colonne da 1400px, due da lg: a 1024px le tre non ci stanno |
| `TpaChiuso` | Referto chiuso, come racconto | `individual_match/tpa_referto.html` | #482 | **fatto** — i numeri per giocatore, non sommati |

**Fase 2 chiusa il 19/09/2026.** Oltre alle schermate: il JavaScript è uscito
dal template ed è provato in jsdom (#475); il primo tiro di calcio è il numero
del giocatore cerchiato sopra la casella, non più la freccia `↺` (#478, D20
bis); in tutta l'app si dice «turno» e non «visita» (#482); guida e schermate
rifatte (#483). Tre difetti trovati strada facendo e corretti a parte: #476
(triangolo vinto senza G mostrato come non vinto), #477 e #480 (due test che
dipendevano dall'ambiente).

**Due scarti dal canvas, voluti.** La 2c non ha il cursore salvato che il piano
prevedeva: l'ha superato la D16, e i motivi stanno nell'emendamento
all'ADR-044. Nella casella resta il solo suggerimento «bilie?»: «perché finisce
il turno?» andava a capo e rompeva l'allineamento delle caselle.

### 2 · Esercizi: trovare — fase 4 (e 7)

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `TrovareOggi` | B · Oggi, la porta d'ingresso (D3). Nasce in 4c con ciò che c'è, si riempie in 6 e 7 | `challenge/today.html` | #494 (4c), 7e | **fatta il 20/09** per ciò che esiste: riprendi, preferiti, i più provati. Scheda in corso in 6, obiettivi e «per oggi» in 7 |
| `TrovareCatalogo` | A · Catalogo che si filtra, dietro «Apri il catalogo» | `challenge/catalog.html` | #494 (4c) | **fatta il 20/09** — senza le quattro linguette delle stanze: Schede e Andamento non esistono ancora |
| `SchedaEsercizio` | La scheda di un esercizio | `player/challenge_detail.html` | #494 (4c), #496 (4d) | **fatta il 20/09** — il voto si dà con cinque bilie, non con le stelle. «Quelli come te» in 7d, «Nella scheda» in 6 |

### 3 · Esercizi: eseguire — fase 5

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `EseguiPunteggio` | A punteggio, con l'avanzamento dal vivo | `challenge/training.html` + `_run_progress.html` + `_run_chart.html` | #501 (5a) | **fatta il 20/09** — la cornice ha tre posti fissi; il grafico e la frase li disegna il server |
| `EseguiColpo` | Colpo per colpo (#183) | `challenge/_run_shots.html`, `_run_cloth.html`, `_run_shots_dock.html` + `static/js/exercise-shots.js` | #503, #504 (5b) | **fatta il 20/09** — il bersaglio è una voce della scena del disegnatore, i punti si persistono sul colpo (ADR-066) |
| `EseguiZoom` | Il punto preciso (#183) | `challenge/_run_cloth.html` | #504 (5b) | **fatta il 20/09** — il tocco apre, il trascinamento corregge, «Conferma» registra |
| `EseguiCasuale` | Con estrazione (#452) | `challenge/_run_draw.html` | #507 (5c) | **fatta il 20/09** — consegna a parole e persistita; fuori da esami e gare (#506 per il seme fissato) |
| `EseguiFine` | Fine sessione | `challenge/summary.html` + `models/challenge/summary_view.py` | #508 (5d) | **fatta il 20/09** — la nuvola dei punti d'arrivo, letta in una frase quando dice qualcosa |

**Fase 5 chiusa il 20/09/2026.** Sei PR: #501, #503, #504, #507, #508 e #509
(guida IT/EN, cinque schermate nuove, seed con un esercizio colpo per colpo e
uno con estrazione). Chiuse #183, #452 e — con una risposta per area — #326;
aperte #500 (esame di prova) e #506 (estrazione anche in esami e gare).
L'ADR nuovo è l'**ADR-066**: la prova è una sequenza di colpi, il punteggio
**discende** dai colpi e i punti si scrivono sul colpo. Nato qui e da riusare:
la cornice a tre posti dei `_run_*.html`, `run_view.py` e `summary_view.py`
come forma delle viste di una prova, `dispersion.py` per l'andamento (fase 7),
e nel manifest delle schermate il campo `tap:` — il tocco vero, che serve a chi
ascolta `pointerdown`.

### 4 · Andamento e creazione — fasi 4 e 7

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `Andamento` | Il tuo allenamento, radar per abilità | `challenge/andamento.html` + `models/andamento/` | 7a | **fatta il 20/09** — pagina nuova, non la sezione del profilo: quella resta lo storico di chi guarda un profilo |

| `AndamentoGesto` | Lo stesso, radar per gesto | la stessa pagina, `?asse=gesto` | 7a | **fatta il 20/09** — due artboard, una pagina: l'asse è un collegamento, come i filtri del catalogo |
| `Obiettivo` | Imposta un obiettivo (#316) | `challenge/obiettivo.html` + `models/obiettivo/` | 7b | **fatta il 20/09** — il tipo è un collegamento; la stima «a questo ritmo» sta sulla barra dell'obiettivo aperto, non nel modulo |
| `CreaModulo` | Crea, modifica, duplica: un modulo solo (#168 #252 #253) | `challenge/form.html` | #492 (4b) | **fatta il 19/09** — «Come si registra» ha due voci: colpo per colpo ed estrazione in fase 5 |
| `CreaCopia` | «Ha già delle prove» (#252) | foglio in `challenge/form.html` | #492 (4b) | **fatta il 19/09** — la decisione sta nel servizio (409), non nel JS |

**Fase 7 chiusa il 20/09/2026.** Cinque PR invece di sei — la 7d e la 7e
viaggiano insieme, perché il consiglio «alla tua portata» è costruito sulla
difficoltà misurata. L'ADR nuovo è l'**ADR-068**: nell'andamento catalogo e
schede entrano **insieme**, ridotti entrambi alla quota di ciò che era
ottenibile, e non si fondono mai su un esercizio. Nate qui e da riusare: le
quattro stanze (`components/_training_rooms.html`), `models/andamento/`,
`models/obiettivo/`, e `difficulty.expected_for`, che è l'ingrediente di ogni
consiglio futuro. Chiuse #181, #316, #184, #174, #175.

### 5 · Schede di allenamento e istruttori — fasi 6 e 8

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `SchedeElenco` | Le tue schede | `sheet/index.html` | #513 (6b), #514 (6c) | **fatta il 20/09** — «Comincia» riprende la seduta aperta; archiviare e registro come azioni minori |
| `SchedaComponi` | Comporre | `sheet/compose.html` | #513 (6b) | **fatta il 20/09** — il componente di 3a ha retto senza modifiche; «+ Sezione» non c'è: la sezione è un campo della voce |
| `SchedaVoce` | Quanto farne (D19: niente serie × ripetizioni) | foglio in `sheet/compose.html` | #513 (6b) | **fatta il 20/09** — un foglio per pagina, non uno per voce; col punteggio il «quanto farne» sparisce |
| `SchedaInCorso` | La seduta, una voce con varianti | `sheet/run.html` | #514 (6c) | **fatta il 20/09** — due disegni (il secondo specchiato) e due file di tasti |
| `SedutaPalestra` | La stessa seduta, una voce lunga | `sheet/_run_dock.html` | #514 (6c) | **fatta il 20/09** — oltre dieci tiri si conta tiro per tiro, con «scrivi il totale» |
| `SchedaRegistro` | Il registro | `sheet/detail.html` | #515 (6d) | **fatta il 20/09** — le osservazioni tacciono sotto tre sedute e sotto il tiro di scarto |
| `SchedaFine` | Fine seduta | `sheet/summary.html` | #514 (6c) | **fatta il 20/09** — ha un indirizzo suo e si riapre; il passaggio di livello si **chiede**, chi conferma è della fase 8 |
| `SchedaLettori` | Chi la legge (D11: il legame è allievo–scheda–istruttore) | `sheet/readers.html` | #525 (8b) | **fatta il 20/09** — la tabella era nata in #511; qui la ricerca (solo istruttori, per nome utente o scuola) e le note, chiuse per default |
| `IstruttoreConsenso` | Chi legge le mie schede | `sheet/instructors.html` | #525 (8b) | **fatta il 20/09** — non è un elenco a parte: è la stessa riga di `training_sheet_reader` letta dall'altro lato (ADR-069) |
| `IstruttoreAggiungi` | Aprire una scheda a un istruttore (D18: vale subito) | `sheet/readers.html` | #525 (8b) | **fatta il 20/09** — vale subito, senza stato «in attesa»; chi apre avvisa, chi toglie no |
| `IstruttoreDiventa` | Diventare istruttore: lo stesso percorso di «Diventa esaminatore» (D10) | `player/roles.html` + `roles/request_form.html` + `roles/holders.html` | #523 (8a), #526 | **fatta il 20/09** — pagina «Ruoli» nel profilo, soglia a 5 esercizi, e la catena delle nomine visibile ai titolari (#526) |
| `IstruttoreAllievi` | I miei allievi | `istruttore/allievi.html` + `models/istruttore/allievi_view.py` | #528 (8c), #530 #531 (8d) | **fatta il 20/09** — tre sezioni definite per esteso, «Tutto bene» è il resto; «Dai una scheda» e i due gesti del gradino |
| `IstruttoreGruppo` | Un gruppo, e lo storico (D12) | `istruttore/gruppi.html`, `gruppo.html`, `scheda_gruppo.html` | #528 (8c), #532 (8d₃) | **fatta il 20/09** — i gruppi ordinano e non aprono niente; la scheda comune è ciò che rende confrontabile la media |

**Fase 8 chiusa il 20/09/2026.** Sette PR: #523 (8a), #525 (8b), #526 (fuori
piano, chiesta dall'utente), #528 (8c), #530 #531 #532 (la 8d, troppa per una
PR sola) e #534 (8e: guida IT/EN, quattro pagine nuove — una lato giocatore e
una sezione «Insegnare» con tre — undici schermate, cinque micro-aiuti, il seed
con un istruttore vero). **Chiude #173.** Tre ADR: **ADR-069** (il legame è
allievo–scheda–istruttore, non c'è nessuna tabella dei legami), **ADR-070** (i
gruppi ordinano e non aprono niente) e **ADR-071** (una scheda si **propone**:
nasce quando l'allievo accetta, e nasce sua). Più un emendamento all'ADR-041:
chi può nominare deve poter vedere chi è già stato nominato, e da chi.

Due difetti pregressi trovati **guardando le schermate catturate**, non dai
test: la riga di «I miei allievi» con due pillole lasciava al nome settanta
pixel a 390px («non / ha / ancora / chiuso / una / seduta»), e
`roles/holders.html` era rimasta una tabella Bootstrap di quattro colonne —
scritta quando la leggeva solo l'admin, e aperta ai titolari dalla #526. La
sua conferma di revoca, per giunta, parlava di esami e certificazioni anche
mentre si toglieva il ruolo di istruttore: ora viene da `role_copy`.

### 6 · Esami — fase 3

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `EsamiCatalogo` | Gli esami | `exam/catalog.html` + `models/exam/overview.py` | #486 | **fatto** — cosa sei tu per ogni esame, e il prossimo appuntamento in cima |
| `EsameDettaglio` | Un esame | `exam/detail.html` | #486 | **fatto** — via le quattro statistiche globali, «Le tue volte» al loro posto |
| `EsameAppuntamento` | L'appuntamento | `exam/request_detail.html`, `exam/request_form.html`, `exam/requests.html` | #487 | **fatto** — «Accetto» dentro la card della proposta (come l'artboard), non in una barra d'azione |
| `EsameSessione` | La sessione dell'esaminatore | `exam/session.html` + `models/exam/session_view.py` + `static/js/exam-session.js` | #488 | **fatto** — meno · cifra · più come l'artboard, e la cifra si può anche scrivere |
| `EsameChiusura` | L'esito | `exam/session.html` | #488 | **fatto** — conferme in un foglio 7c |
| `EsameComponi` | Comporre un esame | `exam/compose.html` + `components/_sequence_editor.html` + `static/js/sequence-editor.js` | #484 | **fatto** — il componente lo riusa la fase 6 |

**Fase 3 chiusa il 19/09/2026.** Cinque PR più una trovata strada facendo
(#485, invitato inesistente in una sfida). Cose nate qui che servono dopo: il
filtro `day_friendly` («sab 26 set · 18:30») per ogni data che è un
appuntamento; `.c7-duo`, `.c7-slot__*`, `.c7-tl` e `.c7-facts` nel tema;
`scripts/po_set.py` per scrivere traduzioni senza riformattare il catalogo.
Due scelte scritte nell'ADR-042: con una sessione certificata aperta la
composizione aspetta (#484), e **rinunciare a una prova non si persiste** — è
un indirizzo, non una colonna (#488). Negli `exam/*.html` gli stati si
confrontano con gli enum: presidio in
`test_exam_templates_no_status_literals.py`. `exam/manage.html` ed
`exam/examiners.html` non erano sul canvas e non sono stati toccati. Guida e
schermate rifatte (#489); il seed dimostrativo ha un secondo esame, perché la
sessione aperta sul primo ne blocca la composizione.

### 7 · Disegnatore — fase 9

| Artboard | Schermata | Template | PR | Stato |
|---|---|---|---|---|
| `DisegnatoreDesktop` | Desktop, pannello ai token 7c (D13) | `challenge/builder.html`, `static/css/drill-builder.css` | #536 (9a) | **fatta il 20/09** — nessun colore scritto a mano nel foglio, tavolo scuro |
| `DisegnatoreMobile` | Telefono: strumenti in una striscia | `challenge/builder.html` | #536 (9a) | **fatta il 20/09** — tavolo in cima, striscia che scorre, proprietà del solo strumento acceso |
| `DisegnatoreCerchi` | Il bersaglio come dato, misure in quarti di diamante (D14, #179) | `models/challenge/target.py`, `challenge/builder.html`, `_run_cloth.html` | #538 (9b) | **fatta il 20/09** — due forme, cerchi e riquadro; più posizioni numerate, richiami e marcatori |
| `DisegnatoreInquadratura` | L'inquadratura: una cornice salvata accanto alla scena | `static/js/drill-builder.js`, `challenge/builder.html` | #540 (9c) | **fatta il 20/09** — ritaglia l'immagine, non il tavolo su cui si lavora |
| `DisegnatoreVarianti` | Variante specchiata, tratto di sponda evidenziato | `challenge/form.html`, `models/challenge/profile_service.py` | #540 (9c) | **fatta il 20/09** — col bersaglio si gira anche il panno dal 27/12 (#539) |

### 8 · Decisioni

`Decisioni` e `DecisioniAperte` non diventano schermate: sono la memoria di
cosa si è scelto, cosa si è scartato e perché.

## Le fasi

| Fase | Cosa | PR | Stato |
|---|---|---|---|
| 0 | Canvas, tre giri, pagina di decisioni | — | chiusa il 19/09 |
| 1 | Sorgenti e questo file nel repo | #473 | fatta il 19/09 |
| 2 | Referto TPA | #475 #478 #479 #481 #482 #483 (più #476 #477 #480) | chiusa il 19/09 |
| 3 | Esami | #484 #486 #487 #488 #489 (più #485) | chiusa il 19/09 |
| 4 | Il modello dell'esercizio (#168 #252 #253), «Oggi», voto | #490 #492 #494 #496 #498 | chiusa il 20/09 |
| 5 | Eseguire un esercizio (#183 #452 #326) | #501 #503 #504 #507 #508 #509 | chiusa il 20/09 |
| 6 | Schede di allenamento (#172) | #511 #513 #514 #515 #516 | **chiusa il 20/09** |
| 7 | Andamento, obiettivi, consigli (#181 #316 #184 #174 #175) | #517 #519 #520 #521 #522 | **chiusa il 20/09** |
| 8 | Istruttori (#173) | #523 #525 #526 #528 #530 #531 #532 #534 | **chiusa il 20/09** |
| 9 | Disegnatore (#179) | #536 #538 #540 #541 | **chiusa il 20/09** |
| 10 | Chiusura: racconto, ROADMAP, issue | #542 | **chiusa il 21/09** |

**Il piano è finito.** Dei 46 artboard, 44 sono schermate: **42 fatte** e 2
scartate per una decisione scritta — `Main` e `TpaFoglio`, le direzioni A e C
del referto, chiuse dalla D1. Gli altri due, `Decisioni` e `DecisioniAperte`,
non dovevano diventare schermate. Nessuna riga resta «da fare».

Restano aperte, come issue a sé, le cinque cose che si è deciso di **non** fare
adesso — ciascuna con scritto cosa andrebbe deciso prima di scrivere codice:

| Issue | Cosa | Da dove nasce |
|---|---|---|
| **#471** | un TPA semplificato per gli allievi | fase 0: deciso di non disegnarlo |
| **#472** | giochi di allenamento a due o più giocatori | fase 0: «non ora» |
| **#500** | sessione d'esame di prova, per l'esaminatore | fase 5, chiudendo la #326 |
| **#506** | esercizi con estrazione anche in esami e gare, col seme fissato | fase 5c |
| ~~#539~~ | la variante ribaltata su un esercizio col bersaglio — fatta il 27/12/2026 | fase 9c |

Fuori dal perimetro fin dall'inizio, e ancora nella fase 2 della ROADMAP,
le due issue del **segnapunti**: **#208** (segnare il break and run dal
tabellone) e **#241** (acchito e runout nella vista verticale). Il redesign ha
rifatto il **referto**, che è un'altra pagina.

## Che cosa ha lasciato, oltre alle schermate

Otto ADR nuovi — [065](../../adr/ADR-065-profilo-dell-esercizio.md) profilo
dell'esercizio, [066](../../adr/ADR-066-prova-fatta-di-colpi.md) prova fatta di
colpi, [067](../../adr/ADR-067-scheda-di-allenamento.md) scheda di allenamento,
[068](../../adr/ADR-068-andamento-una-scala-sola.md) andamento su una scala
sola, [069](../../adr/ADR-069-istruttore-e-allievo.md) istruttore e allievo,
[070](../../adr/ADR-070-gruppi-di-allievi-e-triage.md) gruppi e triage,
[071](../../adr/ADR-071-una-scheda-si-propone.md) una scheda si propone — più
gli emendamenti a 041, 042, 044, 065 e 066.

Tre forme che si ripetono, e che conviene riconoscere la prossima volta:

* **il dato che discende da un altro dato** — il punteggio dal referto TPA, il
  punteggio di una prova dai colpi, il break and run da chi ha aperto. Non si
  tiene un secondo numero allineato a mano;
* **ciò che si persiste al momento del fatto** — chi ha aperto il triangolo, i
  punti di un colpo, la misura e il «su quanto» di una casella. Se domani la
  regola cambia, quello che è già successo continua a dire la stessa cosa;
* **la prima mossa è sempre dell'altro** — un istruttore vede una scheda solo
  se l'allievo gliela apre, e una scheda si propone e nasce quando lui accetta.

E un utensile: `scripts/po_set.py`, che scrive le traduzioni nel catalogo senza
riformattarlo (la skill `translate` lo indica).

## Materiale di terzi

I sei esercizi che compaiono nelle schermate delle schede (linea tangente,
ghost ball, stop, follow, draw, angolo naturale) e la loro disposizione in
«riusciti su cinque tiri, destra e sinistra» vengono dalla *Scheda di
allenamento* di Rōnin ASD (<https://roninasd.it>, v0.6, licenza **CC BY**),
vista il 19/09/2026. Qui sono un **esempio di contenuto** dentro un mockup: la
struttura dell'app non dipende da quel foglio, e nessuna tabella o colonna
nasce per un'associazione sola.

Il tastierino del referto segue quello dell'app Accu-Stats TPA da cui è stato
portato il motore (`models/tpa/`, ADR-044).
