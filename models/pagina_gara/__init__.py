"""Quello che la pagina di una gara mostra, composto per chi la apre (ADR-099).

Una pagina è fatta di **sezioni** (`sezione.py`), ognuna con i campi che i
template leggono. Le pagine sono due, perché due sono i template: quella di chi
dirige e quella di chi guarda (`pagine.py`). Chi sta leggendo lo dice
`Lettore`, che si chiede una volta sola.

Qui si legge soltanto: le regole stanno nei servizi del dominio, gli indirizzi
e i parametri della richiesta nella route.
"""

from .direzione import Categorie, Direzione, Squadre
from .giudizio import giudizio_in_sospeso
from .lettore import Lettore
from .pagine import pagina_del_direttore, pagina_di_chi_guarda

__all__ = [
    "Categorie",
    "Direzione",
    "Lettore",
    "Squadre",
    "giudizio_in_sospeso",
    "pagina_del_direttore",
    "pagina_di_chi_guarda",
]
