"""Da dove arrivano le visite, contate dal registro degli accessi (ADR-126).

Il registro lo scrive il server web, non l'app. Un lavoro giornaliero ne ricava
solo conteggi: giorno, provenienza, pagina d'ingresso, quante. Gli indirizzi IP
servono in memoria, per non contare due volte la stessa visita, e non si
salvano. Niente cookie, niente codice di altri nelle pagine.
"""
