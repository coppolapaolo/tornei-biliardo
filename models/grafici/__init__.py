"""I grafici dell'app: geometria calcolata qui, disegno nei template.

Ogni modulo prende numeri e restituisce coordinate pronte da stampare. I
colori e i tratti stanno in `theme-7c.css`, il markup nelle macro di
`templates/components/_grafici.html`. Nessun modulo conosce il database né
il biliardo: chi chiama sa che cosa sono i numeri (ADR-110).
"""
