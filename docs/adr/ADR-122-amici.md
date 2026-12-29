# ADR-122 Amici: una richiesta, una risposta, un cerchio della privacy

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: PaCo, con Claude
**Issue**: #304 · **Si appoggia a**: [ADR-121](ADR-121-livelli-di-privacy.md)

## Contesto

Fra «solo io» e «giocatori» manca il livello che si userebbe più spesso: le
persone con cui gioco. Senza, il telefono lo vedono tutti quelli che hanno un
account o nessuno.

## Decisione

1. **Si chiede e si accetta, e vale nei due versi.** La richiesta non porta un
   messaggio: un testo libero mandato a chi non ti conosce è un canale per
   infastidire.
2. **Un sì si annuncia, un no e un'amicizia tolta no.** Chi ha chiesto e si è
   sentito dire di no continua a vedere «Richiesta inviata», e la guida lo dice.
3. **Dopo un no può richiedere solo chi ha rifiutato.** Fa da blocco senza
   essere una funzione a parte. Chi invece *toglie* un amico cancella la riga, e
   tutti e due possono ricominciare.
4. **Chiedersi a vicenda è accettare.** Una riga per coppia, imposta dal database
   con un indice unico su minimo e massimo dei due id.
5. **Le partite insieme suggeriscono soltanto.** Da tre in su la pagina propone
   la persona, al massimo cinque; chi ha già una riga non si propone più,
   qualunque sia stata la risposta. Farle diventare amicizie da sole aprirebbe
   il telefono a un avversario di torneo.
6. **Per ora serve solo alla privacy**: il cerchio `AMICI` in `Visibilita`. Non
   apre le schede di allenamento, che hanno i loro lettori
   ([ADR-069](ADR-069-istruttore-e-allievo.md)), e un istruttore non diventa un
   amico.

**Dove sta**: la relazione e le sue regole in `models/user/`, perché la legge
`PrivacyService`. I suggerimenti leggono le partite, che gli utenti non
conoscono ([ADR-098](ADR-098-utenti-ed-esercizi-non-conoscono-le-gare.md)):
stanno in `models/player/amici.py`, insieme alla composizione della pagina.

**Unione di due account**: la coppia non si può spostare una colonna alla volta.
`AmiciziaService.fondi` toglie prima l'amicizia fra i due account e, dove tutti e
due hanno una riga con la stessa persona, tiene quella più avanti. Chi elimina
l'account sparisce dagli elenchi degli altri.

## Alternative considerate

- **Seguire** senza chiedere. Per la privacy non serve: chi mi segue non l'ho
  scelto io.
- **Due righe per amicizia**, una per verso. Le letture si semplificano, ma le
  due righe possono dire cose diverse.
- **Dire «richiesta rifiutata»** a chi ha chiesto. È più trasparente, ma rende il
  no più difficile da dire, e chi rifiuta è spesso quello più a disagio.
- **Ritirare una richiesta.** O si comporta in modo diverso dopo un no, e allora
  lo rivela, o permette di richiedere all'infinito.

## Conseguenze

- Il livello «amici» vale per tutti i campi, email e telefono compresi.
- Le proposte di sfida potranno partire dagli amici, come chiede SPECIFICHE.md:
  la relazione c'è, l'uso è un'altra decisione.

## Presidi

`test_amicizia.py` (le regole, l'indice, l'unione, la migration) e
`test_amici.py` (le pagine, i suggerimenti, l'export).
