"""Cassetta notturna: di notte i movimenti scaricati si chiudono con la chiave pubblica, senza poterli riaprire.

La chiave privata sta dentro il database cifrato: la cassetta si svuota solo dopo lo sblocco con la password.
Schema (ECIES): X25519 effimera + HKDF-SHA256 + AES-256-GCM. Formato: "PFC1" | pubblica effimera (32) | nonce (12) | dati.
"""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_INTESTAZIONE = b"PFC1"
_INFO = b"portafoglio-cassetta-v1"
_GREZZO = serialization.Encoding.Raw


class CassettaNonValida(Exception):
    """Busta rovinata, alterata o chiusa con un'altra chiave."""


def genera_coppia() -> tuple[bytes, bytes]:
    """(privata, pubblica), 32 byte ciascuna."""
    privata = X25519PrivateKey.generate()
    return (
        privata.private_bytes(_GREZZO, serialization.PrivateFormat.Raw, serialization.NoEncryption()),
        privata.public_key().public_bytes(_GREZZO, serialization.PublicFormat.Raw),
    )


def _chiave(segreto: bytes, effimera: bytes, destinatario: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=effimera + destinatario, info=_INFO).derive(segreto)


def chiudi(dati: bytes, pubblica: bytes) -> bytes:
    effimera = X25519PrivateKey.generate()
    effimera_pub = effimera.public_key().public_bytes(_GREZZO, serialization.PublicFormat.Raw)
    segreto = effimera.exchange(X25519PublicKey.from_public_bytes(pubblica))
    nonce = os.urandom(12)
    testa = _INTESTAZIONE + effimera_pub + nonce
    return testa + AESGCM(_chiave(segreto, effimera_pub, pubblica)).encrypt(nonce, dati, testa)


def apri(busta: bytes, privata: bytes) -> bytes:
    if len(busta) < 4 + 32 + 12 + 16 or not busta.startswith(_INTESTAZIONE):
        raise CassettaNonValida("Busta della cassetta non riconosciuta.")
    effimera_pub, nonce, cifrato = busta[4:36], busta[36:48], busta[48:]
    chiave = X25519PrivateKey.from_private_bytes(privata)
    destinatario = chiave.public_key().public_bytes(_GREZZO, serialization.PublicFormat.Raw)
    try:
        segreto = chiave.exchange(X25519PublicKey.from_public_bytes(effimera_pub))
        return AESGCM(_chiave(segreto, effimera_pub, destinatario)).decrypt(nonce, cifrato, busta[:48])
    except (InvalidTag, ValueError) as errore:
        raise CassettaNonValida("La busta non si apre con questa chiave o è stata alterata.") from errore
