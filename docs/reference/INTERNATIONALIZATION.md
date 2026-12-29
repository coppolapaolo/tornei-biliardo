# Internazionalizzazione (i18n)

**Versione**: 1.0  
**Data**: 2025-12-23

## Architettura

La piattaforma utilizza **Flask-Babel** per l'internazionalizzazione.

### Stack Tecnologico
- **Flask-Babel**: Gestione traduzioni e locale
- **Jinja2**: Funzione `_()` nelle templates
- **pybabel CLI**: Estrazione e compilazione cataloghi

---

## Convenzioni

### Templates Jinja2

```jinja2
{# Testo statico #}
<h1>{{ _("Benvenuto") }}</h1>

{# Con interpolazione #}
<p>{{ _("Ciao, %(name)s!") % {'name': user.name} }}</p>
```

### JavaScript

Per stringhe e dati in JavaScript nelle templates, **è fortemente raccomandato** l'uso di un blocco di configurazione JSON per separare la logica Jinja2 dal codice JavaScript (vedi [ADR-018](adr/ADR-018-jinja2-js-separation.md)).

#### ✅ Metodo Raccomandato: JSON Configuration
Centralizza variabili e traduzioni in un unico punto:

```html
<script type="application/json" id="gara-config">
  {
    "i18n": {
      "confirm": {{ _("Sei sicuro?") | tojson }}
    }
  }
</script>

<script>
  const CONFIG = JSON.parse(document.getElementById('gara-config').textContent);
  if (confirm(CONFIG.i18n.confirm)) { ... }
</script>
```

#### ⚠️ Metodo Deprecato: Inline Jinja2
L'uso di Jinja2 direttamente nel codice JS è scoraggiato perché rende difficile la formattazione e può causare errori di sintassi negli IDE.

```javascript
// ❌ Deprecato (difficile da formattare)
if (confirm('{{ _("Sei sicuro?") }}')) { ... }

// ❌ Deprecato
alert({{ _("Messaggio") | tojson }});
```

> [!IMPORTANT]
> Se una stringa tradotta richiede variabili Jinja2, l'interpolazione deve avvenire **dentro** il comando `_()` di Jinja2 nel blocco JSON: `{{ _("Testo %(var)s", var=valore) | tojson }}`.

### Python/Flask

```python
from flask_babel import gettext as _

flash(_("Operazione completata"))
```

---

## Struttura File

```
translations/
├── en/
│   └── LC_MESSAGES/
│       ├── messages.po  # Traduzioni inglesi
│       └── messages.mo  # Compilato dall'app all'avvio, non versionato
├── it/
│   └── LC_MESSAGES/
│       ├── messages.po  # Traduzioni italiane
│       └── messages.mo  # Compilato dall'app all'avvio, non versionato
babel.cfg                  # Configurazione estrazione
```

---

## Workflow Traduzioni

1. **Sviluppo**: Usare `_()` per tutte le stringhe user-facing
2. **Aggiornamento dei cataloghi**: `python scripts/aggiorna_traduzioni.py`
3. **Traduzione**: la skill `translate`, che scrive con `scripts/po_set.py`
4. **Compilazione**: la fa l'app quando parte (`utils/cataloghi.py`, ADR-123)

---

## Rilevamento Lingua

La lingua viene rilevata automaticamente dall'header `Accept-Language` del browser. La configurazione è in `app.py`:

```python
@babel.localeselector
def get_locale():
    return request.accept_languages.best_match(['it', 'en'])
```

---

## Aggiungere una Nuova Lingua

```bash
# 1. Inizializzare (es. Spagnolo)
pybabel extract -F babel.cfg --no-location --sort-output -o /tmp/messages.pot .
pybabel init -i /tmp/messages.pot -d translations -l es
python scripts/aggiorna_traduzioni.py

# 2. Tradurre translations/es/LC_MESSAGES/messages.po

# 3. Aggiungere 'es' alla lista in get_locale()
```
