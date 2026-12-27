# [108] Via punti, livelli e badge: al loro posto i fatti

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

L'app assegnava XP, livelli, badge, missioni e serie di giorni, e ne faceva
classifiche. Tolti i blocchi (ADR-105), a che servivano?

- In produzione li vedevano solo i direttori, e quasi nessuno li guardava.
- Premiavano la quantità: chi registra dieci esercizi facili sale più di chi si
  allena bene. E una classifica di punti invita a inventarsi le partite.
- Ogni azione doveva assegnarli e ogni correzione toglierli. Cancellare una
  prova, correggere un risultato, unire due account: ciascuno aveva il suo
  ricalcolo, e ogni ricalcolo i suoi errori.
- Una serie che si azzera punisce chi va in vacanza.

## Decisione

**XP, livelli, badge, missioni, serie e le loro classifiche spariscono**: codice,
pagine, eventi, messaggi a schermo. Le classifiche delle gare e l'ELO non
cambiano.

Restano due letture dei fatti, senza eventi né tabelle, come i percorsi
(ADR-107) e i KPI (ADR-100):

1. **Settimane attive** (`models/percorsi/settimane.py`): in quante delle ultime
   12 settimane una persona ha giocato o si è allenata. Chi salta una settimana
   scende di uno e quella dopo può risalire.
2. **Per la community** (`models/percorsi/comunita.py`), nel profilo: quanti
   hanno fatto la prima gara in una diretta da lei, quanti altri hanno provato i
   suoi esercizi, quante sue sale sono state usate. Nessuna soglia, nessuna
   graduatoria: è un ringraziamento, non una gara.

La mascotte resta, come saluto al login.

**Le tabelle restano nel database**, senza modelli. Le toglie una migration in
una PR sua: cancellare dati non si annulla, togliere codice sì.

## Alternative

- **Ricalibrare i punti.** Il difetto non sono i valori: è pagare qualcosa che
  ha già il suo gusto.
- **Tenere i badge come ricordi.** Vanno assegnati da eventi, e un passo
  dimenticato resta falso per sempre. Un fatto si ricalcola.
- **Una classifica di chi aiuta di più.** Appena c'è una graduatoria conviene
  gonfiare i numeri, e qui basterebbe registrare amici finti.

## Conseguenze

- Cancellare una prova, correggere un risultato o unire due account non deve più
  sistemare niente oltre a classifiche ed ELO. Correggere una gara conclusa
  (ADR-104) non sposta più premi: chi entra o esce dal podio riceve ancora la
  notifica.
- Le notifiche vecchie su livelli e badge restano leggibili: i loro tipi e testi
  non si tolgono finché le righe esistono.
- L'archivio dei dati personali non contiene più punti e badge, che l'app non
  usa. Le righe si cancellano con le tabelle.
- Le settimane attive e i tre conti fanno qualche query in più su home e
  profilo, tutte sulle righe di una persona.
