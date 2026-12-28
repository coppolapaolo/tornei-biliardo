"""Il registro dei percorsi e delle loro tappe (ADR-107).

Una tappa nuova è una voce qui: come si chiama, dove porta e quale fatto dice
che è raggiunta. Home, pagina dei percorsi e KPI la trovano da soli.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from flask_babel import lazy_gettext as _l

from models.percorsi import fatti


@dataclass(frozen=True)
class Tappa:
    """Un passo di un percorso, raggiunto quando il suo fatto esiste."""

    codice: str
    #: L'invito: «Registra una sfida».
    titolo: Any
    #: Che cosa ci si guadagna, in una riga.
    perche: Any
    #: Il pulsante, e dove porta.
    comando: Any
    endpoint: str
    raggiunta: fatti.Lettore
    #: Come si annuncia dopo «Fatto:». Vuoto se non è un'impresa.
    fatto: Optional[Any] = None
    #: Ha senso proporla solo con una gara aperta in zona.
    vuole_una_gara: bool = False


@dataclass(frozen=True)
class Percorso:
    codice: str
    nome: Any
    tappe: Tuple[Tappa, ...]
    #: L'interesse scelto all'iscrizione che porta qui.
    interesse: Optional[str] = None
    #: In home arriva solo a chi ne ha già finito un altro.
    per_esperti: bool = False


#: La città si dice iscrivendosi: da sola non vuol dire aver cominciato.
CITTA = "citta"

PERCORSI: Tuple[Percorso, ...] = (
    Percorso(
        codice="gioca",
        nome=_l("Gioca"),
        interesse="tornei",
        tappe=(
            Tappa(
                codice=CITTA,
                titolo=_l("Di' in che città giochi"),
                perche=_l("Così vedi le gare e le sale vicine a te."),
                comando=_l("Scrivi la tua città"),
                endpoint="player.edit_profile",
                raggiunta=fatti.citta_detta,
            ),
            Tappa(
                codice="iscrizione",
                titolo=_l("Iscriviti a una gara"),
                perche=_l("Nella tua zona ci sono iscrizioni aperte."),
                comando=_l("Guarda le gare"),
                endpoint="main.public_garas_list",
                raggiunta=fatti.iscrizione,
                fatto=_l("la tua prima iscrizione a una gara"),
                vuole_una_gara=True,
            ),
            Tappa(
                codice="gara_giocata",
                titolo=_l("Gioca la tua prima gara"),
                perche=_l("Turni, punteggi e classifica li trovi nella sua pagina."),
                comando=_l("Guarda le gare"),
                endpoint="main.public_garas_list",
                raggiunta=fatti.gara_giocata,
                fatto=_l("la tua prima gara"),
                vuole_una_gara=True,
            ),
        ),
    ),
    Percorso(
        codice="sfida",
        nome=_l("Sfida"),
        interesse="match",
        tappe=(
            Tappa(
                codice="sfida",
                titolo=_l("Registra una sfida"),
                perche=_l("Una partita con chi vuoi, segnata dal telefono."),
                comando=_l("Comincia una sfida"),
                endpoint="individual_match.quick_match",
                raggiunta=fatti.sfida_registrata,
                fatto=_l("la tua prima sfida"),
            ),
            Tappa(
                codice="sfida_confermata",
                titolo=_l("Fatti confermare una sfida"),
                perche=_l(
                    "Quando l'avversario conferma, il risultato conta per il tuo ELO."
                ),
                comando=_l("Apri le tue sfide"),
                endpoint="individual_match.dashboard",
                raggiunta=fatti.sfida_confermata,
                fatto=_l("la tua prima sfida confermata"),
            ),
            Tappa(
                codice="referto",
                titolo=_l("Tieni il referto TPA di una partita"),
                perche=_l("Segni ogni tiro, e alla fine sai quanto sei preciso."),
                comando=_l("Comincia una sfida"),
                endpoint="individual_match.quick_match",
                raggiunta=fatti.referto_tenuto,
                fatto=_l("il tuo primo referto TPA"),
            ),
        ),
    ),
    Percorso(
        codice="allenati",
        nome=_l("Allenati"),
        interesse="drill",
        tappe=(
            Tappa(
                codice="esercizio",
                titolo=_l("Prova un esercizio"),
                perche=_l("Hai un punteggio da battere la prossima volta."),
                comando=_l("Scegli un esercizio"),
                endpoint="challenge.challenge_catalog",
                raggiunta=fatti.esercizio_provato,
                fatto=_l("il tuo primo esercizio"),
            ),
            Tappa(
                codice="esercizio_rifatto",
                titolo=_l("Rifai un esercizio in un altro giorno"),
                perche=_l("Con due prove si comincia a vedere se migliori."),
                comando=_l("Apri gli esercizi"),
                endpoint="challenge.today",
                raggiunta=fatti.esercizio_rifatto,
                fatto=_l("un esercizio rifatto in un altro giorno"),
            ),
            Tappa(
                codice="scheda",
                titolo=_l("Segui una scheda di allenamento"),
                perche=_l("Più esercizi messi in fila, da ripetere ogni volta."),
                comando=_l("Apri le schede"),
                endpoint="sheet.index",
                raggiunta=fatti.scheda_seguita,
                fatto=_l("la tua prima scheda di allenamento"),
            ),
        ),
    ),
    Percorso(
        codice="organizza",
        nome=_l("Organizza gare"),
        tappe=(
            Tappa(
                codice="gara_creata",
                titolo=_l("Crea una gara"),
                perche=_l("Bastano una sala, una data e qualche amico."),
                comando=_l("Organizza una gara"),
                endpoint="admin.competition.create_gara_standalone",
                raggiunta=fatti.gara_creata,
                fatto=_l("la prima gara creata da te"),
            ),
            Tappa(
                codice="gara_conclusa",
                titolo=_l("Porta a termine una gara"),
                perche=_l("Si gioca, e all'ultimo turno la chiudi tu."),
                comando=_l("Apri le tue gare"),
                endpoint="main.public_garas_list",
                raggiunta=fatti.gara_conclusa,
                fatto=_l("la prima gara portata a termine da te"),
            ),
            Tappa(
                codice="giudizi",
                titolo=_l("Ricevi i primi 5 giudizi"),
                perche=_l("Dopo la gara chi ha giocato vota: da 5 voti in su si vede."),
                comando=_l("Apri il tuo profilo"),
                endpoint="player.profile",
                raggiunta=fatti.primi_giudizi,
                fatto=_l("i tuoi primi 5 giudizi"),
            ),
        ),
    ),
    Percorso(
        codice="insegna",
        nome=_l("Insegna"),
        per_esperti=True,
        tappe=(
            Tappa(
                codice="esercizio_creato",
                titolo=_l("Crea un esercizio"),
                perche=_l("Quello che fai fare sempre tu, col disegno del tavolo."),
                comando=_l("Crea un esercizio"),
                endpoint="challenge.create_challenge",
                raggiunta=fatti.esercizio_creato,
                fatto=_l("il primo esercizio creato da te"),
            ),
            Tappa(
                codice="provato_da_altri",
                titolo=_l("Fai provare un tuo esercizio"),
                perche=_l("È nel catalogo: mostralo a chi si allena con te."),
                comando=_l("Vedi gli esercizi"),
                endpoint="challenge.challenge_catalog",
                raggiunta=fatti.esercizio_provato_da_altri,
                fatto=_l("un tuo esercizio provato da altri"),
            ),
            Tappa(
                codice="istruttore",
                titolo=_l("Diventa istruttore"),
                perche=_l("Gli allievi ti aprono le loro schede e tu li segui."),
                comando=_l("Chiedi il ruolo"),
                endpoint="player.roles",
                raggiunta=fatti.istruttore,
                fatto=_l("il ruolo di istruttore"),
            ),
        ),
    ),
)

PER_CODICE: Dict[str, Percorso] = {p.codice: p for p in PERCORSI}
