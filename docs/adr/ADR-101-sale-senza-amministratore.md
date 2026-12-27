# [101] Le sale crescono senza l'amministratore

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Una gara si organizza da sé (ADR-089), ma la sala no. Chi scriveva una sala
nuova nel modulo della gara la aggiungeva **spenta** e senza città, in attesa
che l'amministratore la verificasse:

- la gara non aveva un posto sulla mappa, quindi non compariva a nessuno in
  «Vicino a te», cioè proprio a chi la doveva trovare;
- nessun altro poteva scegliere quella sala;
- la sala si cercava per solo nome: un «Bar Sport» di Milano finiva in quello
  di Udine.

La domanda «quali sale si possono scegliere?» aveva poi un filtro copiato in
una dozzina di punti, in tre versioni diverse.

Il principio, del committente (2026-12-27): nella prima fase fare le cose deve
essere facile, e una regola contro chi vuole rovinarle si aggiunge pesando
quanto gli costa lo scherzo e cosa ci guadagna. Una sala inventata costa poco,
non rende niente, e si vede solo nella pagina di chi l'ha inventata.

## Decisione

Le regole stanno in `models/location/sale.py`.

1. **La sala nuova nasce con la città**, scelta dall'elenco dei comuni accanto
   al nome e proposta dalla zona di chi scrive. La città non è obbligatoria:
   fuori dall'Italia l'elenco non arriva. Senza, l'app dice cosa si perde.
2. **È attiva da subito** e la può scegliere chiunque. Il numero dei tavoli non
   serve più per crearla.
3. **Fra le sale vicine compare quando ci si è giocato**: una gara conclusa,
   non di prova, o una sfida confermata (ADR-083). Prima si vede solo la sua
   gara. Restano dove sono le sale verificate e quelle aggiunte
   dall'amministratore (`added_by_id` vuoto).
4. **Una sala è un nome più una città.** Maiuscole e spazi non ne fanno
   un'altra. Una sala che non aveva la città prende quella indicata da chi la
   sceglie. Due omonime si distinguono negli elenchi con la città fra
   parentesi, che `trova_sala` sa rileggere.
5. **La scheda la corregge chi ha aggiunto la sala**, finché non ha un gestore
   (`User.can_edit_venue`). Verificarla, accenderla e spegnerla resta
   dell'amministratore.

Una **gara di prova** (ADR-058) non aggiunge la sala: la prova la vede solo chi
la crea, la sala la vedrebbero tutti.

## Alternative considerate

- **Un'etichetta «da confermare»** finché altri non dicono che la sala esiste.
  Scartata: chiede lavoro a tutti per un danno che non si è ancora visto, e
  giocarci è già una conferma.
- **Lasciare la verifica, ma avvisare meglio l'amministratore.** Scartata: la
  gara di stasera non aspetta, e la community deve crescere da sola.
- **Un vincolo di unicità su nome e città nel database.** Scartata per ora: in
  produzione possono esserci doppioni nati prima, e unirli è una decisione da
  prendere guardandoli. La regola la applicano il modulo della gara e la scheda.

## Conseguenze

- Sale inventate e doppioni con nomi diversi possono nascere: li spegne o li
  unisce l'amministratore, e i KPI contano quante volte serve (ADR-100).
- Le sale già in attesa e spente restano spente: l'amministratore le trova
  nell'elenco delle sale.
- Una regola nuova sulle sale si scrive in `sale.py`, non in una query di una
  pagina.
