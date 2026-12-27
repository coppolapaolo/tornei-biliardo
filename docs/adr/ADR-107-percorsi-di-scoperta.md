# [107] I percorsi di scoperta: un passo alla volta, letto dai fatti

**Data**: 2026-12-27
**Stato**: Accepted
**Decisori**: Paolo Coppola, Claude

## Contesto

Tolti i blocchi (ADR-105), chi arriva trova tutto aperto e un menu più lungo.
Serve qualcosa che dica da dove cominciare. La home lo faceva con «Il tuo
profilo è pronto», tre passi uguali per tutti che sparivano alla prima attività.
Punti, livelli e missioni dicono quanto si è fatto, non che cosa provare.

## Decisione

**Cinque percorsi di tre tappe** (Gioca, Sfida, Allenati, Organizza gare, Insegna), e
in home **un passo solo**.

**Una tappa è una voce di `models/percorsi/registro.py`**: come si chiama, dove
porta, e la domanda ai dati che dice quando è raggiunta (`fatti.py`). Come per i
KPI (ADR-100) non c'è un contatore, un evento o una tabella: chi usa già l'app
trova le sue tappe fatte, e una tappa nuova vale anche per il passato.

La stessa domanda risponde **per una persona** (home e pagina) e **per tutte**
(KPI): è scritta una volta, e un test controlla che le due risposte coincidano.

**La scelta è una funzione pura** (`scelta.py`):

1. prima i percorsi già cominciati, dall'ultimo toccato;
2. poi quelli degli interessi scelti all'iscrizione, poi gli altri;
3. mai una gara se in zona non ce n'è una con le iscrizioni aperte;
4. «Insegna» solo a chi ha finito un altro percorso;
5. mai un percorso a cui si è detto «Non mi interessa».

La città la chiede l'iscrizione, quindi da sola non vuol dire aver cominciato.

**Si salva una cosa sola**, `User.percorsi_nascosti`: è una scelta, non un fatto.

Una tappa appena raggiunta si legge per una settimana sulla stessa scheda.
Nessun messaggio a schermo.

## Alternative

- **Una tabella delle tappe raggiunte.** Va riempita da eventi in ogni punto che
  le fa scattare, e un passo dimenticato resta falso per sempre. Era il difetto
  dei badge.
- **Tutti i percorsi in home.** Cinque elenchi davanti a chi arriva sono lo
  stesso problema del menu.
- **Un premio alla fine.** Un premio dice che la cosa da sola non vale la pena.

## Conseguenze

- La home di chi non ha finito fa una quindicina di query piccole in più, tutte
  sulle righe di quella persona. La gara in zona si cerca solo quando serve.
- Il giorno in cui si è scritta la città non è salvato: vale quello
  dell'iscrizione, e nei KPI quella tappa risulta un po' più rapida del vero.
- Chi ha finito tutto non vede più la scheda.
- Se una tappa non la raggiunge nessuno, la pagina dei KPI lo mostra e si cambia
  la voce.
