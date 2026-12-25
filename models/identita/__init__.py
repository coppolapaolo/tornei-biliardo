"""Quando due account sono la stessa persona (ADR-098).

L'unione di due account e il riscatto di un giocatore non registrato spostano
iscrizioni, partite, classifiche ed ELO: attraversano tutti i domini. Stanno
quindi sopra di loro, e non in ``models/user``, da cui tutti dipendono.

Le richieste di riscatto (``ClaimRequest``) restano in ``models/user``: sono
righe che parlano di utenti, e le leggono anche le sfide individuali.
"""
