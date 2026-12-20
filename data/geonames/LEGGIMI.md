# Città italiane (GeoNames)

`citta_it.tsv` è l'elenco **offline** dei comuni italiani con le coordinate,
usato per la zona di chi guarda l'app (ADR-088): la ricerca mentre si scrive e
la città più vicina alla posizione del telefono. Lo carica nel DB la migration
`migrations/20261220_citta_e_zona.py`; a runtime nessun servizio esterno.

## Provenienza e licenza

- Fonte: [GeoNames](https://www.geonames.org), dump `cities500`
  (https://download.geonames.org/export/dump/cities500.zip) e nomi alternativi
  dell'Italia (https://download.geonames.org/export/dump/alternatenames/IT.zip),
  scaricati il 2026-12-20.
- Licenza: [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/).
  L'attribuzione sta nel footer dell'app («Città: GeoNames»).
- Modifiche rispetto alla fonte: solo l'Italia, solo i comuni (codici
  PPLA, PPLA2, PPLA3, PPLA4, PPLC), il nome italiano al posto di quello del
  dump quando GeoNames ne ha uno (il dump scrive «Rome», «Milan», «Turin»),
  regioni col nome italiano, chiave di ricerca normalizzata, coordinate
  arrotondate a cinque decimali.

## Colonne

`id` (geonameid, stabile fra un dump e l'altro), `nome`, `chiave` (minuscolo,
senza accenti né apostrofi: `utils.geo.normalizza_nome_citta`), `provincia`
(sigla), `regione`, `latitudine`, `longitudine`, `popolazione`.

## Rigenerarlo

```bash
python scripts/genera_citta_it.py /percorso/cities500.txt /percorso/IT.txt
```

La migration è idempotente e aggiorna le righe per `id`: rigenerato il file,
basta una migration nuova che richiami il caricamento.
