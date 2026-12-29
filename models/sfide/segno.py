"""Un numero col suo segno, per scriverlo in una pagina."""


def col_segno(numero: int) -> str:
    """Col meno tipografico: «+3», «−1», «0»."""
    return f"{numero:+d}".replace("-", "−") if numero else "0"
