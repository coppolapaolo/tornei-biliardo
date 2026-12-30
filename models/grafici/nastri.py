"""Nastri da sinistra a destra: larghi quanto quello che passa."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Sequence, Tuple

LARGHEZZA = 340
ALTEZZA = 300
SPONDA = 10.0
#: Fra una sponda e l'altra: abbastanza per una riga di testo.
_STACCO = 20.0


@dataclass(frozen=True)
class Sponda:
    """Un'origine o una destinazione, col suo totale."""

    cosa: Any
    quanti: int
    y: float
    altezza: float


@dataclass(frozen=True)
class Nastro:
    da: Any
    a: Any
    quanti: int
    tracciato: str
    #: La posizione dell'origine: ne decide il colore.
    tono: int


@dataclass(frozen=True)
class Nastri:
    origini: List[Sponda]
    destinazioni: List[Sponda]
    nastri: List[Nastro]
    larghezza: int = LARGHEZZA
    altezza: int = ALTEZZA
    sponda: float = SPONDA


def nastri(flussi: Mapping[Tuple[Any, Any], int], ordine: Sequence[Any]) -> Nastri:
    """``flussi`` dice quanti vanno da un'origine a una destinazione.

    Le origini vanno dalla più grande; le destinazioni nell'ordine dato.
    """
    per_origine: Dict[Any, int] = {}
    per_destinazione = {a: 0 for a in ordine}
    for (da, a), n in flussi.items():
        per_origine[da] = per_origine.get(da, 0) + n
        per_destinazione[a] += n
    origini = sorted(per_origine.items(), key=lambda voce: -voce[1])
    arrivi = [(a, n) for a, n in per_destinazione.items() if n]
    vuoto = _STACCO * (max(len(origini), len(arrivi), 1) - 1)
    unita = (ALTEZZA - vuoto) / max(1, sum(per_origine.values()))

    sinistra, destra = _in_fila(origini, unita), _in_fila(arrivi, unita)
    libero_a = {s.cosa: s.y for s in destra}
    disegnati: List[Nastro] = []
    for tono, sponda in enumerate(sinistra):
        libero_da = sponda.y
        for arrivo in destra:
            n = flussi.get((sponda.cosa, arrivo.cosa), 0)
            if n:
                disegnati.append(
                    Nastro(
                        da=sponda.cosa,
                        a=arrivo.cosa,
                        quanti=n,
                        tracciato=_tracciato(
                            libero_da, libero_a[arrivo.cosa], n * unita
                        ),
                        tono=tono,
                    )
                )
                libero_da += n * unita
                libero_a[arrivo.cosa] += n * unita
    return Nastri(origini=sinistra, destinazioni=destra, nastri=disegnati)


def _in_fila(voci: Sequence[Tuple[Any, int]], unita: float) -> List[Sponda]:
    """Le sponde una sotto l'altra, a distanza uguale, su tutta l'altezza."""
    pieno = sum(n for _cosa, n in voci) * unita
    stacco = (ALTEZZA - pieno) / max(1, len(voci) - 1)
    y, sponde = 0.0, []
    for cosa, n in voci:
        sponde.append(Sponda(cosa, n, y, n * unita))
        y += n * unita + min(stacco, 2 * _STACCO)
    return sponde


def _tracciato(sopra: float, arrivo: float, alto: float) -> str:
    da, a = SPONDA, LARGHEZZA - SPONDA
    mezzo = LARGHEZZA / 2
    return (
        f"M{da} {sopra:.1f}C{mezzo} {sopra:.1f} {mezzo} {arrivo:.1f} {a} {arrivo:.1f}"
        f"V{arrivo + alto:.1f}C{mezzo} {arrivo + alto:.1f} "
        f"{mezzo} {sopra + alto:.1f} {da} {sopra + alto:.1f}Z"
    )
