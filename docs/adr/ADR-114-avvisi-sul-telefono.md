# [114] Gli avvisi arrivano sul telefono, senza un'app negli store

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Le notifiche vivevano solo nell'app: chi non apriva il sito non sapeva di essere
stato sfidato. Con le sfide individuali diventa un difetto vero, perché una
proposta scade.

## Decisione

**Ogni notifica va anche sul telefono con il web push**, lo standard dei browser.
Il sito resta uno solo e chi vuole lo installa dalla pagina.

- **Parte da sola.** `create_notification` la affida a `push_sending.accoda`:
  chi crea una notifica non deve ricordarsene. Restano nell'app quelle delle
  competizioni di prova (ADR-058).
- **Dopo il commit, in un thread.** Prima potrebbe ancora essere annullata, e
  la rete dentro la transazione fermerebbe le altre scritture (ADR-106). Il
  thread riceve solo gli id: ciò che un savepoint ha annullato non lo trova.
- **Non si ritenta.** La notifica è già nell'app.
- **Si salva ciò che si toglie** (`push_exclusion`), per gruppi definiti in
  `push_kinds.py`. Chi non ha scelto riceve tutto, e un tipo di notifica nuovo
  segue la scelta già fatta per il suo gruppo.
- **Fra le sfide si toglie per tratto**: sala, giorno, disciplina, giocatore.
  I tratti stanno sulla notifica, scritti da chi la crea
  (`models/individual_match/avvisi.py`), e `PushService.vuole` li confronta con
  le esclusioni senza sapere cosa siano. Sono esclusioni e non filtri: una sala
  o un gioco nuovo arrivano da soli. Un invito diretto porta un tratto solo,
  chi lo manda.
- **La domanda arriva sulla proposta aperta da un avviso**, «Vuoi continuare a
  ricevere avvisi come questo?», perché è lì che uno sa cosa non vuole. Una
  volta per dispositivo; poi resta una riga che apre le scelte.
- **Il turno si annuncia quando la partita riceve il tavolo**
  (`models/match/avvisi_turno.py`), perché è lì che si comincia; all'inizio del
  turno si avvisa solo chi non l'ha ancora. Lo chiamano i servizi che assegnano
  i tavoli e creano i turni, e non un evento: la notifica viaggia con la
  transazione, e un turno annullato si porta via i suoi avvisi.
- **Il permesso si chiede dopo un tocco**, nella pagina degli avvisi e in quelle
  delle sfide. Chiesto all'apertura si rifiuta d'istinto, e non si può
  richiedere.
- **Il dispositivo è di chi lo sta usando.** L'uscita dall'account lo toglie; chi
  entra dopo, con il permesso già dato, lo riprende.
- **Il server chiama solo i servizi di push dei browser**, da un elenco:
  l'indirizzo lo manda il client, e senza elenco potrebbe essere qualunque cosa.
- **Il service worker non tiene pagine in memoria.** Un punteggio vecchio è
  peggio di nessuna pagina.
- **Senza `VAPID_PRIVATE_KEY` è tutto spento** e nessuna pagina ne parla.

## Alternative considerate

- **Un'app nativa.** Una seconda interfaccia e un'API da mantenere, per una
  persona sola.
- **Il sito dentro un'app negli store.** Apple chiede 99 dollari l'anno e rifiuta
  i siti reimpacchettati (regola 4.2); Google chiede una prova con 12 persone
  per 14 giorni e aggiornamenti periodici. Resta il rimedio se pochi iPhone
  attivano gli avvisi: il lato server servirebbe comunque.
- **Le email.** Scartate dal committente: non le legge nessuno.
- **`NotificationPreference.push_enabled`**, che c'era già. Una riga per tipo:
  un tipo nuovo ignorerebbe la scelta fatta, e la riga degli annunci porta
  anche la cancellazione automatica, che crearla vuota spegnerebbe.
- **Una coda nel database con un processo sempre acceso.** Reggerebbe un riavvio
  a metà spedizione, ma è un processo in più da sorvegliare. Se gli avvisi
  persi si vedranno, è il passo successivo.

## Conseguenze

- Su **iPhone** gli avvisi arrivano solo se il sito è stato aggiunto alla
  schermata Home. È il limite più grosso.
- Cambiare la chiave del server scollega tutti i telefoni.
- `pywebpush` entra fra le dipendenze, con `aiohttp` e `requests`.
- Un riavvio dell'app durante la spedizione perde gli avvisi non ancora partiti.
