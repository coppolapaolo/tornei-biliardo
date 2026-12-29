"""Genera la chiave con cui il server firma gli avvisi push (ADR-114).

Si lancia **una volta sola**: cambiare la chiave scollega tutti i telefoni, che
dovrebbero riattivare gli avvisi a mano. Stampa la riga da incollare nel file
WSGI, accanto alle altre variabili d'ambiente; poi Reload.

Usage:
    venv/bin/python scripts/genera_chiave_push.py
"""

import base64

from cryptography.hazmat.primitives.asymmetric import ec


def genera_chiave() -> str:
    """Una chiave privata P-256 nuova, in base64url."""
    numero = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    return base64.urlsafe_b64encode(numero.to_bytes(32, "big")).rstrip(b"=").decode()


if __name__ == "__main__":
    print(f'os.environ["VAPID_PRIVATE_KEY"] = "{genera_chiave()}"')
