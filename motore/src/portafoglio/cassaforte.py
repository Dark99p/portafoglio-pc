"""Cassaforte delle chiavi: cifratura "a busta".

Il database è cifrato con una chiave dati casuale (32 byte). Su disco, in chiavi.json, la chiave dati c'è
solo chiusa in "buste" AES-256-GCM:
- busta_password: aperta con una chiave ricavata dalla password con Argon2id;
- busta_recupero: aperta con la chiave di recupero (mostrata una sola volta);
- busta_windows: solo senza password, protetta da Windows DPAPI (legata all'utente di Windows).
La password e la chiave di recupero non si salvano mai. Una chiave sbagliata non apre la busta (AES-GCM la rifiuta).
"""

import base64
import json
import re
import secrets
import sys
import threading
import time
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from portafoglio.scrittura import scrivi_atomico

PARAMETRI_PRODUZIONE = {"time_cost": 3, "memory_cost": 64 * 1024, "parallelism": 4}  # 64 MiB, come raccomandato da OWASP
PARAMETRI_ARGON2 = dict(PARAMETRI_PRODUZIONE)
ERRORI_PRIMA_DI_ASPETTARE = 5
ATTESA_MASSIMA = 60
_ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # niente 0/O e 1/I: si legge e si ricopia senza errori


# Un solo lucchetto per tutte le operazioni: leggi -> controlla l'attesa -> prova -> aggiorna il contatore avviene
# tutto insieme, così richieste in parallelo non possono superare il limite dei tentativi (c'è un solo motore).
_LUCCHETTO = threading.RLock()


def _in_esclusiva[**P, R](funzione: Callable[P, R]) -> Callable[P, R]:
    @wraps(funzione)
    def protetta(*argomenti: P.args, **opzioni: P.kwargs) -> R:
        with _LUCCHETTO:
            return funzione(*argomenti, **opzioni)

    return protetta


class PasswordErrata(Exception):
    """Password (o chiave di recupero) non corretta."""


class TroppiTentativi(Exception):
    def __init__(self, secondi: int):
        super().__init__(f"Troppi tentativi: riprova tra {secondi} secondi.")
        self.secondi = secondi


# 12 e non 8 (review 26/10, punto 5): se chiavi.json venisse rubato, Argon2 rallenta ogni tentativo ma 8 caratteri
# misti restano alla portata di un attacco offline. Vale per le password nuove: quelle già impostate aprono ancora.
LUNGHEZZA_MINIMA = 12


def controlla_password(password: str) -> list[str]:
    """I requisiti che mancano (vuota = password mista valida)."""
    mancano = []
    if len(password) < LUNGHEZZA_MINIMA:
        mancano.append(f"Almeno {LUNGHEZZA_MINIMA} caratteri")
    if not re.search(r"[^\W\d_]", password):
        mancano.append("Almeno una lettera")
    if not re.search(r"\d", password):
        mancano.append("Almeno un numero")
    if not re.search(r"[^\w\s]|_", password):
        mancano.append("Almeno un simbolo")
    return mancano


def _b64(dati: bytes) -> str:
    return base64.b64encode(dati).decode("ascii")


def _da_b64(testo: str) -> bytes:
    return base64.b64decode(testo)


def _kek(segreto: str, sale: bytes, parametri: dict[str, int]) -> bytes:
    return hash_secret_raw(secret=segreto.encode("utf-8"), salt=sale, hash_len=32, type=Type.ID, **parametri)


def _chiudi(kek: bytes, chiave_dati: bytes, tipo: str) -> dict[str, str]:
    nonce = secrets.token_bytes(12)
    return {"nonce": _b64(nonce), "cifrato": _b64(AESGCM(kek).encrypt(nonce, chiave_dati, tipo.encode()))}


def _apri(kek: bytes, busta: dict[str, str], tipo: str) -> bytes:
    try:
        return AESGCM(kek).decrypt(_da_b64(busta["nonce"]), _da_b64(busta["cifrato"]), tipo.encode())
    except InvalidTag as errore:
        raise PasswordErrata from errore


def _busta_con_segreto(segreto: str, chiave_dati: bytes, tipo: str) -> dict[str, Any]:
    sale = secrets.token_bytes(16)
    parametri = dict(PARAMETRI_ARGON2)
    return {"sale": _b64(sale), "argon2": parametri, **_chiudi(_kek(segreto, sale, parametri), chiave_dati, tipo)}


def _apri_con_segreto(segreto: str, busta: dict[str, Any], tipo: str) -> bytes:
    return _apri(_kek(segreto, _da_b64(busta["sale"]), busta["argon2"]), busta, tipo)


def _nuovo_recupero() -> str:
    lettere = "".join(secrets.choice(_ALFABETO) for _ in range(20))  # ~100 bit di casualità
    return "-".join(lettere[i : i + 4] for i in range(0, 20, 4))


def _normalizza_recupero(testo: str) -> str:
    pulito = re.sub(r"[\s-]", "", testo.upper())
    return "-".join(pulito[i : i + 4] for i in range(0, len(pulito), 4))


def _leggi(percorso: Path) -> dict[str, Any]:
    return json.loads(percorso.read_text(encoding="utf-8"))


def _scrivi(percorso: Path, dati: dict[str, Any]) -> None:
    """Atomica e durevole: un'interruzione lascia valido il file vecchio (qui c'è l'unica copia della chiave dati)."""
    scrivi_atomico(percorso, json.dumps(dati, indent=2).encode("utf-8"))


# Review 26/10, punto 6: errori e attesa stanno in chiavi.json, che chi gira con lo stesso utente può riscrivere.
# Cifrarli (anche con DPAPI) non servirebbe: quell'utente può usare DPAPI anche lui. Il motore acceso ricorda quindi
# il contatore anche in memoria e usa il più alto dei due; per il resto la protezione vera è Argon2 (lento per tentativo).
_IN_MEMORIA: dict[str, dict[str, float]] = {}


def _ricordato(percorso: Path, dati: dict[str, Any]) -> dict[str, Any]:
    """Errori e attesa: il più alto tra il file e quanto ricorda il motore."""
    memoria = _IN_MEMORIA.get(str(percorso.resolve()), {})
    for campo in ("errori", "bloccato_fino"):
        dati[campo] = max(dati.get(campo, 0), memoria.get(campo, 0))
    return dati


def _ricorda(percorso: Path, dati: dict[str, Any]) -> None:
    _IN_MEMORIA[str(percorso.resolve())] = {"errori": dati.get("errori", 0), "bloccato_fino": dati.get("bloccato_fino", 0)}


def _controlla_attesa(dati: dict[str, Any]) -> None:
    resta = dati.get("bloccato_fino", 0) - time.time()
    if resta > 0:
        raise TroppiTentativi(max(1, round(resta)))


def _segna_errore(percorso: Path, dati: dict[str, Any]) -> None:
    dati["errori"] = dati.get("errori", 0) + 1
    if dati["errori"] >= ERRORI_PRIMA_DI_ASPETTARE:
        attesa = min(ATTESA_MASSIMA, 2 ** (dati["errori"] - ERRORI_PRIMA_DI_ASPETTARE))
        dati["bloccato_fino"] = time.time() + attesa
    _ricorda(percorso, dati)
    _scrivi(percorso, dati)


def _azzera_errori(percorso: Path, dati: dict[str, Any]) -> None:
    _IN_MEMORIA.pop(str(percorso.resolve()), None)
    if dati.get("errori") or dati.get("bloccato_fino"):
        dati["errori"], dati["bloccato_fino"] = 0, 0
        _scrivi(percorso, dati)


def _con_tentativi(percorso: Path, dati: dict[str, Any], apri: Any) -> bytes:
    _controlla_attesa(_ricordato(percorso, dati))
    try:
        chiave = apri()
    except PasswordErrata:
        _segna_errore(percorso, dati)
        raise
    _azzera_errori(percorso, dati)
    return chiave


def stato(percorso: Path) -> dict[str, bool]:
    if not percorso.exists():
        return {"esiste": False, "con_password": False}
    return {"esiste": True, "con_password": "busta_password" in _leggi(percorso)}


@_in_esclusiva
def crea(percorso: Path, password: str) -> tuple[bytes, str]:
    if controlla_password(password):
        raise ValueError("La password deve essere mista: " + ", ".join(controlla_password(password)))
    if percorso.exists():
        raise FileExistsError(percorso)
    chiave_dati = secrets.token_bytes(32)
    recupero = _nuovo_recupero()
    _scrivi(percorso, {
        "versione": 1,
        "busta_password": _busta_con_segreto(password, chiave_dati, "password"),
        "busta_recupero": _busta_con_segreto(recupero, chiave_dati, "recupero"),
        "errori": 0,
        "bloccato_fino": 0,
    })
    return chiave_dati, recupero


@_in_esclusiva
def apri_con_password(percorso: Path, password: str) -> bytes:
    dati = _leggi(percorso)
    if "busta_password" not in dati:
        raise PasswordErrata("La password è disattivata.")
    return _con_tentativi(percorso, dati, lambda: _apri_con_segreto(password, dati["busta_password"], "password"))


@_in_esclusiva
def apri_con_recupero(percorso: Path, chiave_recupero: str, nuova_password: str) -> tuple[bytes, str]:
    if controlla_password(nuova_password):
        raise ValueError("La password deve essere mista: " + ", ".join(controlla_password(nuova_password)))
    dati = _leggi(percorso)
    normalizzata = _normalizza_recupero(chiave_recupero)
    chiave = _con_tentativi(percorso, dati, lambda: _apri_con_segreto(normalizzata, dati["busta_recupero"], "recupero"))
    nuovo = _nuovo_recupero()
    dati.pop("busta_windows", None)
    dati["busta_password"] = _busta_con_segreto(nuova_password, chiave, "password")
    dati["busta_recupero"] = _busta_con_segreto(nuovo, chiave, "recupero")
    _scrivi(percorso, dati)
    return chiave, nuovo


@_in_esclusiva
def cambia_password(percorso: Path, vecchia: str, nuova: str) -> None:
    if controlla_password(nuova):
        raise ValueError("La password deve essere mista: " + ", ".join(controlla_password(nuova)))
    chiave = apri_con_password(percorso, vecchia)
    dati = _leggi(percorso)
    dati["busta_password"] = _busta_con_segreto(nuova, chiave, "password")
    _scrivi(percorso, dati)


# --- Senza password: chiave protetta da Windows DPAPI (solo l'utente di Windows che l'ha creata può aprirla) ---

def _dpapi(dati: bytes, cifra: bool) -> bytes:
    if sys.platform != "win32":
        raise OSError("La protezione di Windows è disponibile solo su Windows.")
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32  # type: ignore[attr-defined]
    buffer = ctypes.create_string_buffer(dati, len(dati))
    entrata, uscita = Blob(len(dati), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), Blob()
    funzione = crypt32.CryptProtectData if cifra else crypt32.CryptUnprotectData
    if not funzione(ctypes.byref(entrata), None, None, None, None, 0x1, ctypes.byref(uscita)):  # 0x1 = nessuna finestra
        raise OSError("Windows non ha protetto o sbloccato la chiave.")
    try:
        return ctypes.string_at(uscita.pbData, uscita.cbData)
    finally:
        kernel32.LocalFree(uscita.pbData)


@_in_esclusiva
def disattiva_password(percorso: Path, password: str) -> None:
    chiave = apri_con_password(percorso, password)
    dati = _leggi(percorso)
    dati.pop("busta_password", None)
    dati["busta_windows"] = _b64(_dpapi(chiave, cifra=True))
    _scrivi(percorso, dati)


@_in_esclusiva
def apri_senza_password(percorso: Path) -> bytes:
    dati = _leggi(percorso)
    if "busta_windows" not in dati:
        raise PasswordErrata("Serve la password.")
    return _dpapi(_da_b64(dati["busta_windows"]), cifra=False)


@_in_esclusiva
def attiva_password(percorso: Path, nuova: str) -> None:
    if controlla_password(nuova):
        raise ValueError("La password deve essere mista: " + ", ".join(controlla_password(nuova)))
    chiave = apri_senza_password(percorso)
    dati = _leggi(percorso)
    dati.pop("busta_windows", None)
    dati["busta_password"] = _busta_con_segreto(nuova, chiave, "password")
    _scrivi(percorso, dati)
