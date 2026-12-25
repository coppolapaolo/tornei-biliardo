# [094] Le impostazioni di gara si descrivono una volta, in un registro

**Data**: 2026-12-24
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Un'impostazione di gara (la distanza della finale, chi spacca, i gironi) è
nominata a mano in molti moduli: il parser del modulo, le fasce di ciò che si
può cambiare, le proposte del campionato, i preset, la storia delle modifiche,
il Regolamento pubblico. Ogni elenco è giusto per il suo scopo, ma nessuno
dice **che cos'è** l'impostazione: da dove viene, che cosa vuol dire lasciarla
vuota, per quali formati ha senso. Quella conoscenza stava in catene di `if`
sul nome del campo.

Aggiungerne una vuol dire ricordarsi di tutti gli elenchi, e una dimenticanza
non dà errore. È successo col Regolamento, che per una gara a set mostrava
solo i triangoli (PR #799).

## Decisione

1. **Un registro nel dominio**, `models/competition/impostazioni.py`: un
   oggetto immutabile `Impostazione` per ogni impostazione, con il campo della
   gara, la colonna del campionato da cui viene, la funzione che la rilegge
   dal testo della storia, il significato del vuoto (`Vuoto`), le gare a cui
   ha senso proporla (`vale_se`) e la forma che la strategia ammette
   (`per_strategia`).
2. **Le regole di formato di una singola impostazione stanno nella
   descrizione**, come funzioni con un nome del dominio (`ha_piu_gironi`). I
   controlli che legano più impostazioni e le frasi che le combinano restano
   nei servizi: il registro descrive, non è un motore di regole.
3. **Si comincia dalle 25 impostazioni che il campionato propone alle gare**
   (ADR-075). Dal registro si ricavano la mappa campionato–gara, la rilettura
   dei valori e i formati in `models/campionato/proposte.py`, e gli otto campi
   che un preset scrive espliciti in `models/preset/payload.py`.
4. **L'allineamento con le colonne lo controlla un test**
   (`test_impostazioni_di_gara.py`): ogni `default_*` del campionato è
   descritta o dichiarata esclusa, i tipi combaciano, il vuoto dichiarato è
   quello che applicano le `effective_*`.

## Alternative Considerate

### Metadati sulle colonne (`db.Column(info={...})`)

- **Pro**: niente da allineare, la descrizione è accanto alla colonna.
- **Contro**: lega lo schema a preset e presentazione, e `Gara` ha già più di
  settanta colonne. `info` è un dizionario senza tipi, che pyright non
  controlla.

### Un value object «Regolamento» con tutte le impostazioni

- **Pro**: un tipo ricco, sul modello di `Distance`.
- **Contro**: con tutte le impostazioni insieme diventerebbe una seconda
  `Gara`. `Distance` funziona perché tiene insieme pochi valori che hanno
  senso solo insieme.

### Una classe per ogni tipo di valore (`Intero()`, `Minuti()`)

- **Pro**: un posto dove aggiungere etichette e formati di stampa.
- **Contro**: oggi il tipo avrebbe un solo comportamento, rileggere un testo:
  basta una funzione. Si riconsidera se i passi successivi ne portano altri.

## Conseguenze

### Positive

- Un'impostazione nuova proposta dal campionato si aggiunge in un punto, e il
  test fallisce se manca.
- Le eccezioni per formato si leggono accanto all'impostazione che riguardano.

### Negative

- Un posto in più da tenere allineato alle colonne: è il prezzo del registro
  separato, e lo paga il test.
- Le etichette restano un elenco proprio.

### Rischi

- Che `vale_se` cresca fino a decidere combinazioni di campi. Il confine è il
  punto 2: se una regola guarda due impostazioni, non sta qui.

## Note Implementative

`Vuoto.COME_IL_CAMPIONATO` vale per gli otto campi in cui «come il campionato»
è una risposta possibile. Punti e catene hanno anch'essi un ripiego in lettura
sul campionato, ma solo per le gare nate prima che si scrivessero alla
nascita: per loro il vuoto è `NON_PREVISTO`.

`proposte.py` tiene un'eccezione che dipende dal contesto e non dalla singola
impostazione: a una gara a girone unico la fase finale si propone quando la
stessa modifica propone anche più gironi.

**La nascita della gara** (secondo passo, 2026-12-24).
`GaraService._copia_dal_campionato` scorre il registro: `alla_nascita` dice se
il servizio scrive il valore, `letto_con` come si legge quando non basta
copiare la colonna. Un NULL che la gara risolve da sé («come i gironi», «come
la fase finale») è una scelta e non si sovrascrive. Nel servizio restano le
tre regole che guardano più di un'impostazione: fase finale e gironi, finalina
e formato, primo abbinamento della finale dei playoff. Sei impostazioni hanno
`alla_nascita=False` perché le propone il modulo di creazione: sala, quota,
turni, dispari, anti-reincontro e sistema di classifica.

**Il registro completo** (terzo passo, 2026-12-24). `IMPOSTAZIONI` contiene
tutte le impostazioni della gara: quelle che il campionato propone
(`ImpostazioneProposta`) e quelle che la gara decide da sé. Ognuna dice la sua
`Fascia`, e le fasce di `campi_modificabili` (ADR-075) si ricavano da lì.

Il Regolamento pubblico dichiara accanto alla pagina, in
`models/storia/regolamento.py`, dove si legge ogni impostazione: una riga sua
(`CAMPI_IN_VIGORE`), dentro la frase di un'altra (`SI_LEGGONO_CON`), oppure
fuori con un motivo (`FUORI_DAL_REGOLAMENTO`). Non sta nel registro perché è
presentazione, come le etichette. Un test fallisce se una impostazione del
registro non compare in nessuno dei tre.

**Preset e modulo** (2026-12-25). Dal registro vengono anche i campi di un
preset (ADR-082) e i campi del modulo di modifica
(`GaraFormParser.CAMPI_DEL_MODULO`), che erano un terzo elenco scritto a mano.

Le etichette restano in `models/storia/etichette.py`: sono già una tabella
sola, e nel registro mescolerebbero dominio e testi.

## Riferimenti

- ADR-075 (il campionato propone), ADR-076, ADR-080, ADR-081, ADR-082
- `models/competition/impostazioni.py`
- `tests/new/unit/test_impostazioni_di_gara.py`,
  `tests/new/unit/test_proposte_del_campionato.py`,
  `tests/new/unit/test_la_gara_nasce_dal_campionato.py`
