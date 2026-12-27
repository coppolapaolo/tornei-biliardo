"""Le regole numeriche del giudizio dopo la gara (ADR-091), in un posto solo.

Ognuna è citata in `SPECIFICHE.md` («Il giudizio dopo la gara») e verificata
in `tests/new/unit/test_specifiche_conformita.py`. Chi ne cambia una cambia
anche la specifica e il test, nello stesso commit.
"""

from __future__ import annotations

#: Il voto va da una a cinque bilie.
VOTO_MINIMO = 1
VOTO_MASSIMO = 5

#: Il voto di chi organizza si mostra da cinque giudizi in su: con meno, un
#: solo voto storto deciderebbe la reputazione di chi ha appena cominciato.
GIUDIZI_PER_MOSTRARE_IL_VOTO = 5

#: Quanti giocatori, come minimo, devono dire «la gara non si è giocata» perché
#: la gara sia **contesa** (`gara_contesa`). Con uno solo basterebbe un
#: giocatore indispettito.
SEGNALAZIONI_MINIME_PER_LA_CONTESA = 2

#: Una gara mai avviata conta come «non disputata» quando la sua data è
#: passata da più di tante ore. Scelta da confermare col committente.
ORE_PER_NON_DISPUTATA = 24


def gara_contesa(segnalazioni: int, registrati: int) -> bool:
    """Se le segnalazioni bastano a rendere la gara contesa.

    Almeno `SEGNALAZIONI_MINIME_PER_LA_CONTESA`, e più della metà dei
    ``registrati`` che erano in gara, senza chi la organizza o la dirige.
    Fino al 2026-12-27 ne bastavano due: due account qualsiasi, in pochi
    minuti, spegnevano la gara di chi aveva appena cominciato a organizzare.
    """
    return (
        segnalazioni >= SEGNALAZIONI_MINIME_PER_LA_CONTESA
        and 2 * segnalazioni > registrati
    )
