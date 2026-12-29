# Le voci del changelog, una per file

Una modifica da raccontare è un file nuovo qui, non una riga in
[`CHANGELOG.md`](../CHANGELOG.md): lì tutte le PR scrivevano nello stesso punto
e andavano in conflitto fra loro.

La cartella dice la sezione, il nome del file di cosa si parla:

```
changelog/
  aggiunto/pagina-sfide.md
  corretto/triangolo-perso.md
  modificato/pari-merito.md
```

Il contenuto è la voce com'è nel changelog, punto elenco compreso: cosa cambia
per chi usa l'app, e perché è stata fatta così.

```markdown
- **La pagina Sfide, rifatta attorno a quello che devi fare.** In cima gli
  avversari di sempre: un tocco e la partita comincia.
```

`python scripts/raccogli_changelog.py` porta le voci in cima alle sezioni di
«Non rilasciato» e toglie i file. Si lancia quando si vuole, in una PR a parte.
