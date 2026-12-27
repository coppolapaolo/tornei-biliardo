# [105] Le funzioni sono aperte a chi è registrato

**Data**: 2026-12-27
**Stato**: Accepted. Sostituisce il gating dell'ADR-031 e la parte dell'ADR-044
che faceva del referto TPA una funzione da sbloccare
**Decisori**: Paolo Coppola, Claude

## Contesto

Sfide, esercizi, schede, esami, referto TPA e richieste di ruolo comparivano
solo dopo una soglia: cinque partite, il livello 5, tre o venti o trenta
esercizi. Le regole stavano nella tabella `feature_config`, lette da
`UnlockEngine` attraverso `User.can_access`.

- In produzione le pagine dei progressi le vedono solo i direttori: chi
  arrivava non vedeva la funzione **e** non sapeva che esisteva.
- La home gli proponeva «Prova un esercizio», e il menu non aveva gli esercizi.
- L'ADR-031 aveva deciso il 2026-06-05 di aprire sfide ed esercizi dal primo
  giorno. Non è mai stato attuato.
- Il motore apriva a tutti quando la regola mancava, quindi nel database di
  sviluppo i blocchi non si vedevano.

Il principio del committente (2026-12-27): nella prima fase fare le cose deve
essere facile, e una regola si aggiunge pesando quanto costa lo scherzo a chi lo
fa e cosa ci guadagna.

## Decisione

**Nessuna funzione si sblocca.** `can_access`, `feature_required`, il motore, la
console delle regole, gli avvisi «funzione sbloccata» e la deroga per utente
(`user.gamification_override`) non ci sono più.

Restano le difese che non dipendono dai punti:

| Cosa | Chi decide |
|---|---|
| Esaminatore e istruttore | chi ha già il ruolo, su richiesta (ADR-041) |
| Direttore | lo si prende organizzando una gara (ADR-089) |
| Campionato | un direttore; chi il ruolo l'ha preso da sé, dopo tre gare |
| Un esercizio altrui | solo l'autore e l'admin (`Challenge.modificabile_da`) |

**Un esercizio lo crea chiunque sia registrato**, disegno compreso. Prima serviva
anche il ruolo di direttore. Un esercizio brutto non fa danni a nessuno, e chi
insegna senza organizzare gare non aveva modo di scriverne uno.

**Chi non è ancora registrato** (ADR-085) non riceve proposte di sfida. Era un
effetto di `can_access`, ora lo dicono i due elenchi che propongono avversari e
`ProposalService`, che lo rifiutava già.

## Alternative

- **Abbassare le soglie.** Resta il difetto di fondo: chi arriva non sa che cosa
  gli manca. E ogni soglia va tarata su numeri che oggi sono piccoli.
- **Attuare l'ADR-031**, aprendo il giro di base e lasciando le altre soglie:
  un motore intero per proteggere la richiesta di un ruolo che qualcuno deve
  comunque approvare.

## Conseguenze

- Il menu di chi arriva si allunga: era il motivo dei blocchi. Da dove cominciare
  lo diranno i percorsi in home (PR successiva); se il menu confonde si riordina,
  non si nasconde.
- `feature_config` e `user_feature_usage` restano nel database senza lettori,
  fino alla PR che toglie le tabelle della vecchia gamification.
- Un esaminatore può sostenere un esame altrui senza soglie; il suo no, come
  prima.
