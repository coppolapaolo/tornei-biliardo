# Architecture Decision Records (ADR)

Questa directory contiene le decisioni architetturali significative del progetto.

## Cos'e un ADR?

Un Architecture Decision Record (ADR) cattura una decisione architetturale importante insieme al suo contesto e alle conseguenze. E un documento che spiega **perche** abbiamo fatto una scelta, non solo **cosa** abbiamo scelto.

## Quando Creare un ADR

Crea un ADR quando:
- Scegli un pattern architetturale
- Introduci una nuova libreria/dipendenza
- Definisci una convenzione di codice significativa
- Prendi una decisione con trade-off importanti
- Modifichi un comportamento fondamentale del sistema

## Indice Decisioni

| # | Titolo | Stato | Data |
|---|--------|-------|------|
| ADR-001 | [Amalfi Strategy Pattern Unification](ADR-001-Amalfi-Strategy-Pattern-Unification.md) | Accepted | 2025-09 |
| ADR-002 | [Fix Anti-Rematch Encounter Cleanup](ADR-002-fix-anti-rematch-encounter-cleanup.md) | Accepted | 2025-12-28 |
| ADR-003 | [User Privacy System](ADR-003-user-privacy-system.md) | Accepted | 2025-12-28 |
| ADR-004 | [Challenge/Gara Decoupling](ADR-004-challenge-gara-decoupling.md) | Accepted | 2025-12-29 |
| ADR-005 | [Regole Distanza, Classifica e Trio](ADR-005-distance-classification-trio-rules.md) | Accepted | 2025-12 |
| ADR-006 | [SSE Event Bridge Architecture](ADR-006-sse-event-bridge.md) | Superseded | 2025-12 |
| ADR-007 | [Revisione Gestione SSR](ADR-007-ssr-management-revision.md) | Accepted | 2025-12 |
| ADR-012 | [Fix Circular Import in @transactional](ADR-012-transactional-circular-import-fix.md) | Accepted | 2025-12 |
| ADR-013 | [Redesign Sistema di Classificazione](ADR-013-classification-system-redesign.md) | Accepted | 2025-12 |
| ADR-014 | [Mobile-First Card Layout per Vista Gara](ADR-014-mobile-first-card-layout.md) | Accepted | 2025-12 |
| ADR-015 | [Table Assignment - PLAYING Status Fix](ADR-015-table-assignment-playing-status-fix.md) | Accepted | 2026-01 |
| ADR-016 | [Validazione Sequenziale Date Gare](ADR-016-gara-sequential-date-validation.md) | Accepted | 2026-01 |
| ADR-017 | [Campo Mancante racks_won nel Modello Classification](ADR-017-classification-model-missing-racks-won.md) | Accepted | 2026-01 |
| ADR-018 | [Separazione Jinja2 e JavaScript](ADR-018-jinja2-js-separation.md) | Accepted | 2026-01-25 |
| ADR-019 | [Gamification ABAC Migration](ADR-019-gamification-abac-migration.md) | Sostituito dagli ADR-105 e 107 | 2026-01 |
| ADR-020 | [Gamification System v2](ADR-020-gamification-system-v2.md) | Sostituito dall'ADR-108 | 2026-01 |
| ADR-021 | [SSE to Polling Migration](ADR-021-sse-to-polling-migration.md) | Accepted | 2026-01 |
| ADR-023 | [Match Status and Polling Fixes](ADR-023-match-status-and-polling-fixes.md) | Accepted | 2026-01 |
| ADR-024 | [Wizard Campionato e Sistema Playoff](ADR-024-wizard-campionato-e-sistema-playoff.md) | Accepted | 2026-01-07 |
| ADR-025 | [Savepoint + Flush per tradurre IntegrityError in ValueError](ADR-025-savepoint-integrity-error-translation.md) | Accepted | 2026-04-05 |
| ADR-026 | [Reset Match Preserves Pair Semantics](ADR-026-reset-match-preserves-pair-semantics.md) | Accepted | 2026-04 |
| ADR-027 | [Round-level Configuration Enforcement](ADR-027-round-level-configuration-enforcement.md) | Accepted | 2026-05 |
| ADR-028 | [Production Endpoint Allowlist](ADR-028-production-endpoint-allowlist.md) | Accepted | 2026-05-09 |
| ADR-029 | [Amalfi: garanzia zero-rematch nel caso pari](ADR-029-amalfi-zero-rematch-guarantee.md) | Accepted | 2026-05-10 |
| ADR-030 | [`Campionato.is_active` non implica "in corso"](ADR-030-campionato-is-active-vs-derived-status.md) | Accepted | 2026-05-12 |
| ADR-031 | [Modello di gating della gamification](ADR-031-gamification-gating-model.md) | Sostituito dagli ADR-105 e 107 | 2026-06-05 |
| ADR-032 | [Consolidamento della superficie di disponibilità](ADR-032-availability-surface-consolidation.md) | Accepted | 2026-06-06 |
| ADR-033 | [Rimozione della disponibilità "località" a testo libero](ADR-033-remove-free-text-locality-availability.md) | Accepted | 2026-06 |
| ADR-034 | [Modello geografico / di prossimità](ADR-034-geo-proximity-model.md) | Accepted | 2026-06 |
| ADR-035 | [Onboarding obbligatorio + backfill](ADR-035-mandatory-onboarding.md) | Accepted | 2026-06 |
| ADR-036 | [Segnale-domanda → director](ADR-036-demand-signal-to-director.md) | Accepted | 2026-06 |
| ADR-037 | [Leaderboard locale + contributo](ADR-037-local-contribution-leaderboard.md) | Sostituito dall'ADR-108 | 2026-06 |
| ADR-038 | [Il tabellone è un dato, non una ricostruzione](ADR-038-bracket-persistence.md) | Accepted | 2026-08-15 |
| ADR-039 | [Squadre: due livelli, e un sorteggio che rinvia i derby](ADR-039-team-separation-in-the-draw.md) | Accepted | 2026-08-15 |
| ADR-040 | [Classifica per posizione: pari merito voluti](ADR-040-position-classification-ties.md) | Accepted | 2026-08-15 |
| ADR-041 | [Ruoli concedibili: ortogonali a `user.role`, e delegabili a catena](ADR-041-grantable-roles-and-delegation.md) | Accepted | 2026-08-15 |
| ADR-042 | [L'esame e' un evento di persona, e l'esito e' un si' o un no](ADR-042-certified-exam.md) | Accepted | 2026-08-15 |
| ADR-043 | [L'orario e' quello di chi legge, e il fuso si deduce senza chiederlo](ADR-043-reader-timezone.md) | Accepted | 2026-08-15 |
| ADR-044 | [Il referto TPA: si annota il gioco, non il punteggio](ADR-044-tpa-scoresheet.md) | Accepted | 2026-08-16 |
| ADR-045 | [Niente WAL: SQLite sta su storage di rete](ADR-045-no-wal-on-network-storage.md) | Accepted | 2026-08-17 |
| ADR-046 | [Il beta tester vede in anticipo, non vede di più](ADR-046-beta-tester-visibility.md) | Accepted | 2026-08-18 |
| ADR-047 | [La classifica la decide il sistema di classifica, non il tipo di campionato](ADR-047-classification-system-drives-the-standings.md) | Accepted | 2026-08-18 |
| ADR-048 | [Spostare la partecipazione a una gara: fatti riassegnati, derivati ricalcolati](ADR-048-gara-scoped-participant-reassignment.md) | Accepted | 2026-08-19 |
| ADR-049 | [L'handicap non spegne l'Elo: lo spegne la differenza di categoria](ADR-049-same-category-restores-elo-in-handicap-events.md) | Accepted | 2026-08-19 |
| ADR-050 | [Il CSRF si difende con l'Origin, non con il referrer](ADR-050-csrf-origin-instead-of-referrer.md) | Accepted | 2026-08-19 |
| ADR-051 | [L'avvio rapido non toglie l'accettazione: la sposta alla fine](ADR-051-quick-start-moves-the-acceptance-to-the-end.md) | Accepted | 2026-08-20 |
| ADR-052 | [Fra Elo iterativo a rack e rifit globale si decide misurando](ADR-052-rating-model-decided-by-measurement.md) | Accepted | 2026-08-21 |
| ADR-053 | [Il peso della prova, e chi decide la classifica finale](ADR-053-playoff-weight-and-final-ranking-mode.md) | Accepted | 2026-08-23 |
| ADR-054 | [La versione la decidono i titoli delle PR](ADR-054-version-from-pull-request-titles.md) | Accepted | 2026-08-26 |
| ADR-055 | [La sessione è legata alla credenziale](ADR-055-session-bound-to-credential.md) | Accepted | 2026-08-26 |
| ADR-056 | [Apertura e runout sul segnapunti](ADR-056-apertura-e-runout-sul-segnapunti.md) | Accepted | 2026-08-28 |
| ADR-057 | [Gli aggiornamenti live passano da una tabella condivisa fra i worker](ADR-057-live-events-shared-across-workers.md) | Accepted | 2026-09-02 |
| ADR-058 | [La competizione di prova è invisibile per default e si cancella fisicamente](ADR-058-competizione-di-prova.md) | Accepted | 2026-09-04 |
| ADR-059 | [La pagina gara del direttore è la fase in corso](ADR-059-pagina-gara-del-direttore-per-fasi.md) | Accepted | 2026-09-13 |
| ADR-060 | [I tavoli della gara si scelgono in ogni stato](ADR-060-tavoli-scelti-in-ogni-stato.md) | Accepted | 2026-09-13 |
| ADR-061 | [Un `@transactional` annidato rilascia il proprio savepoint: salva solo il più esterno](ADR-061-transactional-annidato-salva-solo-il-piu-esterno.md) | Accepted | 2026-09-13 |
| ADR-062 | [Le notifiche si scrivono nella lingua di chi le riceve](ADR-062-notifiche-nella-lingua-di-chi-riceve.md) | Accepted | 2026-09-13 |
| ADR-063 | [L'admin viene scollegato dopo 30 minuti di inattività](ADR-063-admin-scollegato-dopo-inattivita.md) | Accepted | 2026-09-14 |
| ADR-064 | [Chi accede resta collegato su quel dispositivo per trenta giorni](ADR-064-sessione-che-dura-trenta-giorni.md) | Accepted | 2026-09-17 |
| ADR-065 | [Il profilo dell'esercizio: due vocabolari fissi, livello dichiarato, varianti, voto](ADR-065-profilo-dell-esercizio.md) | Accepted | 2026-09-19 |
| ADR-066 | [La prova fatta di colpi: il punteggio discende dai colpi, il bersaglio è un dato del disegno](ADR-066-prova-fatta-di-colpi.md) | Accepted | 2026-09-20 | *(emendata il 2026-09-20: la modalità con estrazione)*
| ADR-067 | [La scheda di allenamento: una forma sola, e un registro che non si riscrive](ADR-067-scheda-di-allenamento.md) | Accepted | 2026-09-20 | *(emendata il 2026-09-22: ADR-072)*
| ADR-068 | [L'andamento mette insieme catalogo e schede su una scala sola, senza sommarli](ADR-068-andamento-una-scala-sola.md) | Accepted | 2026-09-20 | *(emendata il 2026-09-22: ADR-072)*
| ADR-069 | [Istruttore e allievo: il legame passa dalla scheda](ADR-069-istruttore-e-allievo.md) | Accepted | 2026-09-20 |
| ADR-070 | [I gruppi ordinano, e «I miei allievi» dice fatti](ADR-070-gruppi-di-allievi-e-triage.md) | Accepted | 2026-09-20 |
| ADR-071 | [Una scheda si propone, non si assegna](ADR-071-una-scheda-si-propone.md) | Accepted | 2026-09-20 |
| ADR-072 | [Le prove fatte in scheda sono prove: la misura discende dall'esercizio, e ogni tentativo entra nel catalogo](ADR-072-le-prove-in-scheda-sono-prove.md) | Accepted | 2026-09-22 |
| ADR-073 | [La classifica generale si calcola in un posto solo](ADR-073-classifica-generale-un-calcolo-solo.md) | Accepted | 2026-09-24 |
| ADR-074 | [Le conferme seguono cosa fa l'azione](ADR-074-le-conferme-seguono-cosa-fa-l-azione.md) | Accepted | 2026-09-27 |
| ADR-075 | [Le impostazioni si correggono e restano scritte, invece di bloccarsi](ADR-075-modifiche-tracciate-invece-che-impedite.md) | Accepted | 2026-09-29 |
| ADR-076 | [L'appartenenza al girone sta sull'iscrizione](ADR-076-appartenenza-al-girone-sull-iscrizione.md) | Accepted | 2026-10-11 |
| ADR-077 | [Il limite di tempo è un riferimento visivo: interrompe il direttore](ADR-077-limite-di-tempo-visivo-interrompe-il-direttore.md) | Accepted | 2026-10-06 |
| ADR-078 | [La catena degli spareggi: un motore solo, tre classifiche, tre catene](ADR-078-catena-degli-spareggi-motore-unico.md) | Accepted | 2026-10-07 |
| ADR-079 | [Il listino delle quote: categorie anche senza handicap, solo informazione](ADR-079-listino-quote-categorie-senza-handicap.md) | Accepted | 2026-10-06 |
| ADR-080 | [Il campionato a piazzamenti ammette gare di ogni formato](ADR-080-campionato-a-piazzamenti-con-gare-di-ogni-formato.md) | Accepted | 2026-10-11 |
| ADR-081 | [Il tabellone dopo i gironi](ADR-081-tabellone-dopo-i-gironi.md) | Accepted | 2026-10-11 |
| ADR-082 | [I preset dei direttori](ADR-082-preset-dei-direttori.md) | Accepted | 2026-10-12 |
| ADR-083 | [Le prestazioni hanno livelli di certificazione](ADR-083-livelli-di-certificazione.md) | Accepted | 2026-10-17 |
| ADR-084 | [Istruttori e direttori tengono il TPA della partita di altri due](ADR-084-tpa-tenuto-da-un-terzo.md) | Accepted | 2026-10-17 |
| ADR-085 | [Direttori e istruttori creano giocatori non ancora registrati](ADR-085-giocatori-non-ancora-registrati.md) | Accepted | 2026-10-17 |
| ADR-086 | [Chi si registra riscatta il proprio giocatore non registrato](ADR-086-riscatto-dei-giocatori-non-registrati.md) | Accepted | 2026-10-17 |
| ADR-087 | [L'immagine di un drill è un diagramma, e un diagramma non si taglia](ADR-087-drill-diagram-is-never-cropped.md) | Accepted | 2026-08-16 |
| ADR-088 | [La zona è una città più un raggio, con l'elenco delle città offline](ADR-088-zona-citta-piu-raggio.md) | Accepted | 2026-12-20 |
| ADR-089 | [Chiunque organizza una gara singola: il ruolo si prende da sé, la prima gara fa da freno](ADR-089-chiunque-organizza-una-gara.md) | Accepted | 2026-12-20 |
| ADR-090 | [Il modulo della gara singola: Semplice o Completa](ADR-090-modulo-semplice-o-completo.md) | Accepted | 2026-12-20 |
| ADR-091 | [Il giudizio dopo la gara](ADR-091-giudizio-dopo-la-gara.md) | Accepted | 2026-12-20 |
| ADR-092 | [La home pubblica è «vicino a te», con una mappa ferma di OpenStreetMap](ADR-092-home-pubblica-vicino-a-te-con-mappa-osm.md) | Proposed | 2026-12-20 |
| ADR-093 | [La gara di chi non è ancora garante: l'ELO aspetta sette giorni, la contestazione agisce da sola](ADR-093-la-gara-di-chi-non-e-ancora-garante.md) | Accepted | 2026-12-20 |
| ADR-094 | [Le impostazioni di gara si descrivono una volta, in un registro](ADR-094-registro-delle-impostazioni-di-gara.md) | Accepted | 2026-12-24 |
| ADR-095 | [L'handicap in triangoli: chi è di categoria inferiore parte in vantaggio](ADR-095-handicap-in-triangoli-per-categoria.md) | Accepted | 2026-12-24 |
| ADR-096 | [Le partite di un giocatore le legge un posto solo](ADR-096-un-solo-lettore-per-le-partite-di-un-giocatore.md) | Accepted | 2026-12-24 |
| ADR-097 | [La classifica di turno la scrive chi cambia il risultato](ADR-097-la-classifica-di-turno-la-scrive-chi-cambia-il-risultato.md) | Accepted | 2026-12-25 |
| ADR-098 | [Utenti ed esercizi non conoscono le gare](ADR-098-utenti-ed-esercizi-non-conoscono-le-gare.md) | Accepted | 2026-12-25 |
| ADR-099 | [La pagina della gara la compone un pacchetto di sola lettura](ADR-099-la-pagina-della-gara-la-compone-un-pacchetto-di-sola-lettura.md) | Accepted | 2026-12-25 |
| ADR-100 | [I KPI si calcolano dai fatti, non da contatori](ADR-100-i-kpi-si-calcolano-dai-fatti.md) | Accepted | 2026-12-27 |
| ADR-101 | [Un risultato si corregge in ogni turno, e il resto si ricalcola](ADR-101-correggere-un-risultato-in-ogni-turno.md) | Accepted | 2026-12-27 |
| ADR-102 | [Le sale crescono senza l'amministratore](ADR-102-sale-senza-amministratore.md) | Accepted | 2026-12-27 |
| ADR-103 | [La traccia di un risultato vale anche senza la sua partita](ADR-103-la-traccia-di-un-risultato-vale-senza-la-sua-partita.md) | Accepted | 2026-12-27 |
| ADR-104 | [A gara conclusa si corregge guardando prima che cosa cambia](ADR-104-correggere-un-risultato-a-gara-conclusa.md) | Accepted | 2026-12-27 |
| ADR-105 | [Le funzioni sono aperte a chi è registrato](ADR-105-funzioni-aperte-a-tutti.md) | Accepted | 2026-12-27 |
| ADR-106 | [Il turno di scrittura si prende all'inizio, e poi si rilegge](ADR-106-il-turno-di-scrittura-si-prende-all-inizio.md) | Accepted | 2026-12-27 |
| ADR-107 | [I percorsi di scoperta: un passo alla volta, letto dai fatti](ADR-107-percorsi-di-scoperta.md) | Accepted | 2026-12-27 |
| ADR-108 | [Via punti, livelli e badge: al loro posto i fatti](ADR-108-via-punti-livelli-e-badge.md) | Accepted | 2026-12-27 |
| ADR-109 | [«Segnala»: tre persone nascondono, chi ha scritto rimette in vista](ADR-109-segnala-un-contenuto.md) | Accepted | 2026-12-27 |
| ADR-110 | [Le prove che aspettano la rete](ADR-110-prove-che-aspettano-la-rete.md) | Accepted | 2026-12-28 |
| ADR-111 | [Le statistiche personali: una pagina letta dai fatti, grafici disegnati dal server](ADR-111-statistiche-personali-lette-dai-fatti.md) | Accepted | 2026-12-28 |
| ADR-112 | [L'allenamento si confronta sugli stessi esercizi](ADR-112-l-allenamento-si-confronta-sugli-stessi-esercizi.md) | Accepted | 2026-12-28 |
| ADR-113 | [La seduta preparata: una scheda che può durare un giorno solo](ADR-113-la-seduta-preparata.md) | Accepted | 2026-12-28 |
| ADR-114 | [Gli avvisi arrivano sul telefono, senza un'app negli store](ADR-114-avvisi-sul-telefono.md) | Accepted | 2026-12-29 |
| ADR-115 | [Il disegno visto da vicino](ADR-115-il-disegno-visto-da-vicino.md) | Accepted | 2026-12-29 |
| ADR-116 | [Un esercizio nuovo parte dal tavolo](ADR-116-un-esercizio-nuovo-parte-dal-tavolo.md) | Accepted | 2026-12-29 |
| ADR-117 | [Una scheda si legge in quota, con una bilia per voce](ADR-117-una-scheda-si-legge-in-quota.md) | Accepted | 2026-12-29 |
| ADR-118 | [Le pagine delle sfide le compone un pacchetto di sola lettura](ADR-118-le-pagine-delle-sfide.md) | Accepted | 2026-12-29 |
| ADR-119 | [Gli esami sono una scala di livelli facoltativi](ADR-119-gli-esami-sono-una-scala.md) | Accepted | 2026-12-29 |
| ADR-120 | [Un allievo ha una pagina, e l'elenco comincia da chi ha bisogno](ADR-120-la-pagina-di-un-allievo.md) | Accepted | 2026-12-29 |
| ADR-121 | [Livelli di privacy: una scala di cerchi al posto degli interruttori](ADR-121-livelli-di-privacy.md) | Accepted | 2026-12-29 |
| ADR-122 | [Amici: una richiesta, una risposta, un cerchio della privacy](ADR-122-amici.md) | Accepted | 2026-12-29 |
| ADR-131 | [L'handicap in triangoli per ELO: la forza parte dalla categoria](ADR-131-handicap-in-triangoli-per-elo.md) | Accepted | 2027-01-01 |

## Come Creare un Nuovo ADR

1. Copia `TEMPLATE.md`
2. Rinomina in `ADR-NNN-titolo-kebab-case.md` (es. `ADR-004-use-transactional-decorator.md`)
3. Compila tutte le sezioni
4. Aggiorna questo README con il nuovo ADR

## Stati

| Stato | Significato |
|-------|-------------|
| **Proposed** | In discussione |
| **Accepted** | Approvato e in uso |
| **Deprecated** | Non piu raccomandato |
| **Superseded** | Sostituito (link al nuovo) |

## Riferimenti

- [ADR GitHub](https://adr.github.io/)
- [Michael Nygard - Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions)
