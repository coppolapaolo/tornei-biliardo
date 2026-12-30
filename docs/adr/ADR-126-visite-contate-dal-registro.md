# [0126] Le visite si contano dal registro degli accessi

**Data**: 2026-12-30
**Stato**: Accepted
**Decisori**: PaCo, Claude

## Contesto

Tolto Google Analytics, resta la domanda che i dati dell'app non sanno
rispondere: da dove arriva chi non ha ancora un account, e su che pagina. Il
server web tiene già un registro degli accessi, leggibile dal nostro account, e
ne conserva circa dieci giorni.

## Decisione

1. **Un lavoro giornaliero legge il registro e salva solo conteggi**
   (`visite_del_giorno`: giorno, provenienza, pagina, quante). Indirizzi IP e
   browser restano in memoria il tempo della lettura. Niente cookie, niente
   JavaScript, nessun servizio esterno.
2. **Si salva l'endpoint, mai l'indirizzo**: dentro un indirizzo può esserci un
   codice segreto, come quello per cambiare la password.
3. **Una visita** sono le richieste dello stesso IP e dello stesso browser senza
   mezz'ora di silenzio in mezzo. Vale la prima pagina in cui si può entrare.
4. **Chi ha un account non conta.** Il registro non dice chi è entrato: lo si
   capisce dalle pagine che `ENDPOINT_ROLES` non apre agli anonimi. Chi passa
   dalla registrazione conta lo stesso, perché è l'arrivo che interessa.
5. **Ogni giro riconta tutti i giorni coperti per intero**: un giro saltato si
   recupera da solo, e rifarlo non raddoppia niente.
6. **I link del sito portano un segno**: `?da=condiviso` su quelli dei pulsanti
   Condividi, `?da=qr` aggiunto a mano su un QR da stampare. Senza, un link
   aperto da WhatsApp non si distingue da un indirizzo scritto a mano.

## Alternative scartate

- **Contare nell'app a ogni richiesta**: una scrittura per pagina vista, su un
  database con un solo scrittore (ADR-106).
- **Un altro servizio di statistiche**: porta fuori i dati dei visitatori, e
  quasi sempre chiede un consenso.
- **Un identificativo nel browser** per riconoscere chi torna: è un cookie, con
  il banner che ne segue.

## Conseguenze

- È una stima: due telefoni sulla stessa rete con lo stesso browser sono una
  visita, e i programmi che si fingono persone passano. La pagina lo dice.
- La storia comincia circa dieci giorni prima del primo giro.
- Una pagina pubblica nuova entra nei conteggi con una voce in
  `models/visite/pagine.py`.
