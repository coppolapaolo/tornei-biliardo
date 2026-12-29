# [0123] Traduzioni e changelog che due PR possono toccare insieme

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: PaCo, Claude

## Contesto

Quasi ogni PR aggiunge frasi e una voce al changelog. Delle ultime sessanta, 49
toccavano `CHANGELOG.md` e 40 i cataloghi, e in venticinque PR ci sono stati 21
riallineamenti a `main`: ognuno è un altro giro di CI. I conflitti non venivano
dal contenuto:

- i `.mo` sono binari, quindi due PR che traducono frasi diverse sono sempre in
  conflitto;
- il 62% delle righe cambiate nei `.po` erano i riferimenti al codice
  (`#: app.py:320`), che si spostano tutti quando si aggiunge una riga in cima a
  un file;
- le voci del changelog si scrivevano tutte nello stesso punto.

## Decisione

1. **I `.mo` non si versionano: li compila l'app quando parte**
   (`utils/cataloghi.py`), se mancano o sono più vecchi del `.po`. Costa due
   decimi di secondo dopo un cambio e niente le altre volte.
2. **I `.po` sono in ordine alfabetico, senza riferimenti al codice e senza la
   data del modello.** Li aggiorna `scripts/aggiorna_traduzioni.py`, che tiene i
   flag di `pybabel` in un posto solo; `messages.pot` è temporaneo.
3. **Una voce del changelog è un file in `changelog/`.**
   `scripts/raccogli_changelog.py` le porta in `CHANGELOG.md`.

## Alternative Considerate

### Compilare nel deploy e nella CI

- **Pro**: nessuna scrittura all'avvio dell'app.
- **Contro**: `auto_deploy.py` esegue la versione di sé che aveva **prima** del
  pull, quindi il primo deploy avrebbe tolto i `.mo` dal disco senza compilarli,
  e l'inglese sarebbe sparito fino al rilascio seguente. E chiunque altro prenda
  il codice dovrebbe ricordarsi di compilare: sviluppo, prove, pull a mano.

### Un merge driver di git per i `.mo`

- **Contro**: GitHub non lo esegue, e i conflitti nascono lì.

### Towncrier per il changelog

- **Contro**: una dipendenza e un formato di configurazione per spostare qualche
  file di testo.

## Conseguenze

### Positive

- Due PR che traducono frasi diverse si uniscono senza conflitti, salvo che le
  frasi siano vicine in ordine alfabetico.

### Negative

- Dal `.po` non si vede più dove sta una frase: si cerca nel codice.
- Le voci recenti si leggono in `changelog/` finché qualcuno non le raccoglie.

### Rischi

- Se in produzione il disco è pieno, il catalogo non si compila: l'app parte lo
  stesso, l'errore va nel log e chi legge in inglese vede le frasi in italiano.
