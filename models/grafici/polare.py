"""Punti, archi e spicchi attorno a un centro. L'angolo zero sta in alto."""

from __future__ import annotations

import math
from typing import Tuple

GIRO = 2 * math.pi


def punto(centro: float, raggio: float, angolo: float) -> Tuple[float, float]:
    """Le coordinate a ``raggio`` dal centro, in senso orario dall'alto."""
    return (
        centro + raggio * math.sin(angolo),
        centro - raggio * math.cos(angolo),
    )


def spicchio(centro: float, dentro: float, fuori: float, da: float, a: float) -> str:
    """Il tracciato di uno spicchio fra due raggi e due angoli."""
    grande = 1 if a - da > math.pi else 0
    return (
        f"M{_xy(centro, dentro, da)}L{_xy(centro, fuori, da)}"
        f"A{fuori:.1f} {fuori:.1f} 0 {grande} 1 {_xy(centro, fuori, a)}"
        f"L{_xy(centro, dentro, a)}"
        f"A{dentro:.1f} {dentro:.1f} 0 {grande} 0 {_xy(centro, dentro, da)}Z"
    )


def arco(centro: float, raggio: float, da: float, a: float) -> str:
    """Il tracciato di un arco solo, da disegnare con lo spessore del tratto."""
    grande = 1 if a - da > math.pi else 0
    return (
        f"M{_xy(centro, raggio, da)}"
        f"A{raggio:.1f} {raggio:.1f} 0 {grande} 1 {_xy(centro, raggio, a)}"
    )


def _xy(centro: float, raggio: float, angolo: float) -> str:
    x, y = punto(centro, raggio, angolo)
    return f"{x:.1f} {y:.1f}"
