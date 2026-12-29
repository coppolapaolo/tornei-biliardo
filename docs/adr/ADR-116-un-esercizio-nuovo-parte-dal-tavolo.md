# [116] Un esercizio nuovo parte dal tavolo

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Il disegno di un esercizio stava in fondo a un modulo lungo, su un'altra pagina,
e si portava dietro quello che era già scritto passando per l'indirizzo. Le due
pagine salvavano campi diversi: abilità, livello e varianti si perdevano. Per un
esercizio colpo per colpo bisognava salvare, riaprire e cambiare il modo. Chi
chiudeva la pagina a metà perdeva tutto.

## Decisione

**Una pagina sola, tre passi: «Disegna», «Racconta», «Come si conta».**

- **Un modulo solo.** I passi mostrano e nascondono; all'invio parte una
  richiesta sola a `challenge.create_challenge`, con la scena e l'immagine fatta
  dal browser. I pezzi del modulo (`_racconta.html`, `_come_si_conta.html`) sono
  gli stessi di «Modifica l'esercizio».
- **La bozza vive nel browser**, in `localStorage`, divisa per utente. La foto
  non ci entra: pesa troppo.
- **«Provalo» non registra niente.** Gira tutto nella pagina; la regola dei
  punti del bersaglio è riscritta in `esercizio-prova.js` e un test la tiene
  uguale a `models/challenge/target.py`.
- **«Modifica il disegno» tocca solo il disegno**
  (`ChallengeAuthoringService.redraw`). Il massimo si ricalcola solo colpo per
  colpo, dove lo dà il bersaglio, e non cambia se ci sono già delle prove.

## Alternative considerate

- **Bozze sul server**: si ritroverebbero su un altro dispositivo, ma servono
  una tabella, una pulizia periodica e una regola su chi le vede, per un lavoro
  che di solito dura pochi minuti.
- **Tre pagine**: il disegno andrebbe salvato fra l'una e l'altra, ed è il
  difetto da cui si parte.
- **Il punteggio di «Provalo» chiesto al server**: una sola regola, ma una
  richiesta a ogni tocco per un esercizio che non esiste ancora.

## Conseguenze

- `/challenges/builder` resta come rimando a `/challenges/create`.
- Senza JavaScript non si crea un esercizio disegnato, com'era già prima.
- Una bozza cominciata sul telefono non si ritrova sul computer: la pagina lo
  dice («Bozza salvata sul telefono»).
