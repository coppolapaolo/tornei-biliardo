# [109] «Segnala»: tre persone nascondono, chi ha scritto rimette in vista

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Chiunque crea sale, gare ed esercizi (ADR-089, ADR-102, ADR-105), e nessuno
controlla prima. Per togliere di mezzo una sala inventata, una foto fuori posto
o un nome offensivo c'era una strada sola: un'email all'amministratore. La
community deve potersela cavare da sé, con regole leggere: in questa fase fare
le cose deve restare facile, e un dispetto va pesato per quanto costa a chi lo
fa.

## Decisione

**Tre persone diverse con l'email verificata nascondono un contenuto.** Esce
dagli elenchi; chi ha il link lo apre ancora, gli iscritti vedono la loro gara e
chi ha provato un esercizio tiene le sue prove. Al posto di un nome compare
«Giocatore» con un numero.

**Chi lo cura lo rimette in vista** correggendolo, o con «È tutto a posto» se era
un dispetto. Riceve i motivi, mai i nomi di chi ha segnalato.

**La seconda volta decide un amministratore.** Servono altre tre persone: una
persona segnala un contenuto una volta sola, per sempre.

**«I dati sono sbagliati»**, per le sale, avvisa chi cura la scheda e non conta.
**«È illegale»** arriva subito agli amministratori, da chiunque, anche senza un
account. Senza un account però non conta fra le tre.

Come è fatto (`models/segnalazione/`):

- Una tabella, `segnalazione_contenuto`: che cosa, chi, motivo, quando, e quando
  è stata chiusa. L'unicità «una persona, un contenuto» è nello schema.
- «Nascosto» **si calcola**: tre segnalazioni aperte che contano. Lo chiede una
  condizione sola, `visibilita.in_elenco`, usata da tutti gli elenchi. Quel
  modulo conosce solo la sua tabella, così sale, gare ed esercizi lo usano senza
  dipendere gli uni dagli altri.
- Chi salva una correzione chiama `segna_corretto`. Se il contenuto non è
  nascosto le segnalazioni restano: altrimenti basterebbe salvare di continuo
  per azzerarle.
- **Il nome si riscrive nell'account** (`User.nome_nascosto` tiene quello vero):
  ogni pagina è corretta senza toccarle una per una. Perché la persona non resti
  fuori, al login vanno bene anche l'email e il nome nascosto.

## Alternative considerate

- **Un moderatore, o gradi di fiducia.** Più regole, e qualcuno che deve esserci
  sempre. Un dispetto costa tre account verificati e dura finché chi ha scritto
  non tocca un pulsante.
- **Nascondere alla prima segnalazione.** Un tocco basterebbe a far sparire la
  gara di un altro.
- **Un campo «nascosto» sul contenuto.** Quattro tabelle da tenere allineate con
  la quinta.
- **Usare la pagina «Segnalazioni».** Quello che si scrive lì diventa una issue
  pubblica: una lamentela su una persona non deve finirci.

## Conseguenze

- In una zona con meno di tre utenti un contenuto finto resta. Fa poco danno:
  una sala compare fra le vicine solo se ci si è giocato.
- Sei persone d'accordo tengono nascosto un contenuto onesto finché non lo guarda
  un amministratore.
- I KPI contano segnalazioni e contenuti nascosti: se crescono, si stringe.
- Il regolamento europeo sui servizi digitali sembra chiedere una strada per
  segnalare i contenuti illegali (articolo 16). Non è stato verificato sul testo:
  lo guarda chi se ne intende.
- **Un elenco nuovo** di sale, gare o esercizi usa `sale_attive`,
  `gara_in_elenco` o `esercizi_in_elenco`.
