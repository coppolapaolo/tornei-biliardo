# [110] Le prove che aspettano la rete

**Data**: 2026-12-28
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Ci si allena in sale dove il segnale va e viene. Una prova segnata senza rete
dava un errore e andava persa: chi si allenava doveva ricordarsi il punteggio e
riprovare. E una richiesta fallita non dice se il server l'aveva già ricevuta,
quindi anche «riprova» poteva registrarla due volte.

## Decisione

**Ogni prova del catalogo entra prima in una coda del browser**
(`static/js/prove-in-attesa.js`, in `localStorage`, una per persona) e ne esce
quando il server ha risposto. Con la rete la coda si svuota subito e la pagina
si comporta come prima. Senza, la pagina dice quante prove aspettano e lascia
segnare la successiva.

- **La chiave.** Il browser dà a ogni prova una `client_key`, unica nello
  schema (`challenge_attempt.client_key`). Ricevuta due volte, la prova è una.
- **L'età, non l'ora.** Con la prova viaggia quanto tempo fa è stata giocata:
  l'orologio del telefono può essere sbagliato. Il tetto è di trenta giorni.
- **Annullare** una prova mai partita la toglie dalla coda. Se era partita senza
  risposta, si chiede al server di togliere quella con la sua chiave.
- **Si riparte** quando il browser dice che la rete è tornata, ogni venti
  secondi, e a ogni pagina aperta: per questo il modulo sta in `base.html`.
- **Un no del server è definitivo** e si mostra. Un errore 5xx, una sessione
  scaduta o un token non più buono lasciano la prova in coda.

## Alternative considerate

- **Service worker con Background Sync**: spedisce anche a sito chiuso, ma
  Safari non lo ha, ed è il browser di ogni iPhone.
- **Riprovare senza chiave**: più semplice, e sbaglia proprio nel caso che si
  vuole coprire.

## Conseguenze

- A sito chiuso non parte niente: le prove partono alla prima pagina aperta.
- La coda non apre le pagine: senza rete si continua dove si è già, non si passa
  a un altro esercizio.
- Colpo per colpo e sedute non passano ancora di qui. Lì ogni risposta dice
  anche che cosa viene dopo, e la pagina senza server non lo sa.
