# ADR-121 Livelli di privacy: una scala di cerchi al posto degli interruttori

**Data**: 2026-12-29
**Stato**: Accepted
**Decisori**: PaCo, con Claude
**Issue**: #303 · **Emenda**: [ADR-003](ADR-003-user-privacy-system.md)

## Contesto

Ogni campo del profilo aveva un interruttore, visibile o nascosto, che non
diceva **a chi**. Chi aveva un dubbio sceglieva «nascosto», e quasi tutti i
profili erano vuoti. Finché non si distingue chi ha un account da chi passa, il
profilo non si può nemmeno aprire agli anonimi (#302): un campo acceso pensando
agli altri giocatori diventerebbe pubblico.

La regola, poi, era scritta in quattro posti: `can_view_field`, la route del
profilo, il suo template e la card di chi organizza. L'eccezione
dell'amministratore era ripetuta in ognuno tranne il tabellone.

## Decisione

1. **Una scala ordinata di cerchi**, `Visibilita` in `models/user/visibilita.py`:
   solo io, registrati, tutti. Lo stesso enum dice fin dove è aperto un campo e
   in quale cerchio sta chi guarda, e la regola è un confronto solo:
   `aperto_a.comprende(chi_guarda)`. La persona stessa e l'amministratore stanno
   nel cerchio più stretto, quindi vedono tutto senza un'eccezione a parte.
   Nell'interfaccia «registrati» si chiama **Giocatori**: «Registrati» è già il
   pulsante per iscriversi al sito.
2. **L'ordine sta nell'enum, il database tiene il nome.** Le colonne
   `<campo>_visibility` contengono `solo_io`, `registrati`, `tutti`. Un cerchio
   nuovo in mezzo (gli amici, #304) è una voce in più, senza riscrivere i dati.
3. **Predefinito e massimo di ogni campo stanno in `CAMPI`.** Nascono tutti
   chiusi, tranne l'Elo, aperto ai registrati. Email e telefono non arrivano a
   «tutti»: li raccoglierebbero i programmi che mandano spam.
4. **Decide solo `PrivacyService`.** `sguardo(lettore, user_id)` risponde per un
   profilo intero con una lettura sola, `can_view_field` per un campo.
5. **Leggere non scrive.** Chi non ha mai scelto non ha una riga e valgono i
   predefiniti. Prima bastava aprire il profilo di un altro per scrivergli le
   impostazioni.

**I dati esistenti**: spento diventa «solo io», acceso diventa «registrati». La
#303 temeva che così gli anonimi perdessero qualcosa in silenzio. Perdono una
cosa sola, il numero di partite sulla card di chi organizza una gara: il profilo
e le pagine delle partite chiedevano già un account.

## Alternative considerate

- **Livelli numerici nel database.** Il confronto si farebbe in SQL, ma nessuna
  query lo chiede, e un livello nuovo in mezzo vorrebbe dire rinumerare i dati o
  lasciare buchi nella numerazione.
- **Una riga per ogni campo scelto** (`user_id`, `campo`, `livello`). Un campo
  nuovo non chiederebbe una migration, ma il database non saprebbe più quali
  campi esistono. I campi cambiano di rado.
- **Acceso diventa «tutti».** È la lettura letterale di «visibile», ma apre a
  chiunque una scelta fatta quando il profilo lo vedeva solo chi aveva un
  account.
- **Un campo sconosciuto risponde «nascosto»**, come prima. Un nome sbagliato
  nel codice spegnerebbe un dato senza dirlo a nessuno: ora è un `KeyError`.

## Conseguenze

- Un campo nuovo è una voce di `CAMPI`, una colonna e una riga nella pagina.
- L'amministratore vede l'Elo nascosto anche sul tabellone, come già sul profilo.
- Il profilo si apre a chi non ha un account (#302), e con i predefiniti non
  mostra dati di gioco. La pagina chiede ai motori di ricerca di non elencarla:
  chi sceglie «tutti» parla a chi arriva da una gara, non a chi cerca il suo
  nome.

## Presidi

`test_privacy_service.py` (la scala per esteso, predefiniti e massimi),
`test_livelli_di_privacy_migration.py` (le scelte già fatte),
`test_profilo_pubblico.py` (ospite, registrato e amministratore sulla pagina vera).
