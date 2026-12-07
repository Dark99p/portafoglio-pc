"""Client di Enable Banking (PSD2, sola lettura): firma JWT RS256 e richieste HTTPS.

La chiave privata .pem resta dove l'ha messa Leonardo: si legge solo per firmare e non esce mai da qui.
Documentazione: https://enablebanking.com/docs/api/reference/
"""

import base64
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from portafoglio import rete
from portafoglio.lettori import MovimentoGrezzo, _centesimi_col_punto

BASE = "https://api.enablebanking.com"
INDIRIZZO_RITORNO = "https://localhost:8443/enablebanking/callback"
APP_ID_SANDBOX = ""  # banche finte (non segreto)
APP_ID_PRODUZIONE = ""  # banche vere, solo i conti collegati da Leonardo (non segreto)
DURATA_JWT = 3600  # secondi (Enable Banking accetta fino a 24 ore)
MASSIMO_PAGINE = 50
_PREFERENZA_SALDO = ("CLBD", "ITAV", "XPCD", "ITBD")

Trasporto = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class ErroreBanca(Exception):
    """Enable Banking o la banca hanno risposto con un errore."""


class ChiaveMancante(ErroreBanca):
    """Il file .pem non c'è nel percorso atteso."""


def in_sandbox() -> bool:
    """Banche finte con il database di prova (PORTAFOGLIO_CHIAVE), banche vere con l'app vera.

    PORTAFOGLIO_EB_AMBIENTE ("sandbox" o "produzione") lo forza: i test usano sempre la sandbox.
    """
    scelta = os.environ.get("PORTAFOGLIO_EB_AMBIENTE", "").strip().casefold()
    if scelta in ("sandbox", "produzione"):
        return scelta == "sandbox"
    return bool(os.environ.get("PORTAFOGLIO_CHIAVE"))


def app_id() -> str:
    return os.environ.get("PORTAFOGLIO_EB_APP_ID") or (APP_ID_SANDBOX if in_sandbox() else APP_ID_PRODUZIONE)


def percorso_chiave() -> Path:
    scelta = os.environ.get("PORTAFOGLIO_EB_CHIAVE")
    if scelta:
        return Path(scelta)
    return Path.home() / "Documents" / "chiavi-enable-banking" / f"{app_id()}.pem"


def _b64(dati: bytes) -> str:
    return base64.urlsafe_b64encode(dati).rstrip(b"=").decode()


def firma_jwt(id_app: str, chiave_pem: bytes, adesso: int) -> str:
    chiave = serialization.load_pem_private_key(chiave_pem, password=None)
    if not isinstance(chiave, rsa.RSAPrivateKey):
        raise ErroreBanca("La chiave di Enable Banking non è una chiave RSA.")
    testa = _b64(json.dumps({"typ": "JWT", "alg": "RS256", "kid": id_app}, separators=(",", ":")).encode())
    corpo = _b64(json.dumps(
        {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": adesso, "exp": adesso + DURATA_JWT},
        separators=(",", ":"),
    ).encode())
    firma = chiave.sign(f"{testa}.{corpo}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{testa}.{corpo}.{_b64(firma)}"


def _https(metodo: str, url: str, intestazioni: dict[str, str], corpo: bytes | None) -> tuple[int, bytes]:
    if not url.startswith(BASE + "/"):
        raise ErroreBanca("Indirizzo non permesso.")
    richiesta = urllib.request.Request(url, data=corpo, headers=intestazioni, method=metodo)
    try:
        with rete.apri(richiesta, timeout=30) as risposta:  # solo https verso BASE, controllato sopra; niente redirect
            return risposta.status, risposta.read(20 * 1024 * 1024)
    except urllib.error.HTTPError as errore:
        if 300 <= errore.code < 400:  # la firma non deve seguire un redirect verso un altro server
            raise ErroreBanca("Risposta inattesa da Enable Banking (un rimando ad altro indirizzo): collegamento fermato.") from errore
        return errore.code, b""
    except (urllib.error.URLError, TimeoutError) as errore:
        raise ErroreBanca("Enable Banking non risponde: controlla la connessione.") from errore


class ClienteEB:
    def __init__(self, id_app: str, chiave: Path, trasporto: Trasporto = _https) -> None:
        self.id_app = id_app
        self.chiave = chiave
        self.trasporto = trasporto

    def pronta(self) -> bool:
        return self.chiave.is_file()

    def _richiesta(self, metodo: str, percorso: str, corpo: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            pem = self.chiave.read_bytes()
        except OSError as errore:
            raise ChiaveMancante(f"Manca la chiave di Enable Banking ({self.chiave.name}).") from errore
        intestazioni = {"Authorization": f"Bearer {firma_jwt(self.id_app, pem, int(time.time()))}", "Accept": "application/json"}
        dati = None
        if corpo is not None:
            intestazioni["Content-Type"] = "application/json"
            dati = json.dumps(corpo).encode()
        stato, risposta = self.trasporto(metodo, BASE + percorso, intestazioni, dati)
        if stato >= 400:
            # il corpo dell'errore può contenere dettagli della banca: non lo mostriamo
            raise ErroreBanca(f"Enable Banking ha risposto con un errore ({stato}).")
        try:
            return json.loads(risposta) if risposta else {}
        except ValueError as errore:
            raise ErroreBanca("Risposta di Enable Banking non leggibile.") from errore

    def banche(self, paese: str) -> list[str]:
        query = urllib.parse.urlencode({"country": paese, "psu_type": "personal"})
        risposta = self._richiesta("GET", f"/aspsps?{query}")
        return sorted({b["name"] for b in risposta.get("aspsps", []) if b.get("name")})

    def avvia(self, banca: str, paese: str, stato: str, valido_fino: str) -> str:
        risposta = self._richiesta("POST", "/auth", {
            "access": {"valid_until": valido_fino},
            "aspsp": {"name": banca, "country": paese},
            "state": stato,
            "redirect_url": INDIRIZZO_RITORNO,
            "psu_type": "personal",
        })
        url = risposta.get("url")
        # finisce in window.open e in un link dell'interfaccia: solo https (revisione 3/11)
        if not isinstance(url, str) or urllib.parse.urlsplit(url).scheme != "https":
            raise ErroreBanca("Enable Banking non ha dato un indirizzo sicuro (https) per l'autorizzazione.")
        return url

    def crea_sessione(self, codice: str) -> dict[str, Any]:
        return self._richiesta("POST", "/sessions", {"code": codice})

    def saldo(self, uid: str) -> int | None:
        saldi = self._richiesta("GET", f"/accounts/{urllib.parse.quote(uid)}/balances").get("balances", [])
        per_tipo = {s.get("balance_type"): s for s in saldi}
        scelto = next((per_tipo[t] for t in _PREFERENZA_SALDO if t in per_tipo), saldi[0] if saldi else None)
        try:
            return _centesimi_col_punto(str(scelto["balance_amount"]["amount"])) if scelto else None
        except (KeyError, TypeError, ValueError):
            return None  # saldo illeggibile: i movimenti si salvano lo stesso, il saldo resta quello di prima

    def movimenti(self, uid: str, dal: str, al: str) -> list[dict[str, Any]]:
        righe: list[dict[str, Any]] = []
        chiave: str | None = None
        for _ in range(MASSIMO_PAGINE):
            query = {"date_from": dal, "date_to": al} | ({"continuation_key": chiave} if chiave else {})
            pagina = self._richiesta("GET", f"/accounts/{urllib.parse.quote(uid)}/transactions?{urllib.parse.urlencode(query)}")
            righe.extend(pagina.get("transactions", []))
            chiave = pagina.get("continuation_key")
            if not chiave:
                break
        return righe

    def chiudi_sessione(self, sessione: str) -> None:
        self._richiesta("DELETE", f"/sessions/{urllib.parse.quote(sessione)}")


def descrizione_leggibile(descrizione: str) -> str:
    """ "Bar X · Bar X" (nome e causale uguali) diventa "Bar X"; il resto non cambia."""
    nome, separatore, causale = descrizione.partition(" · ")
    return nome.strip() if separatore and nome.strip().casefold() == causale.strip().casefold() else descrizione


def converti(t: dict[str, Any]) -> MovimentoGrezzo | None:
    """Un movimento di Enable Banking nel formato dei file; None se in attesa o illeggibile."""
    if t.get("status", "BOOK") != "BOOK":
        return None
    try:
        importo = _centesimi_col_punto(str(t["transaction_amount"]["amount"]))
        giorno = date.fromisoformat(str(t.get("booking_date") or t.get("value_date"))[:10]).isoformat()
    except (KeyError, TypeError, ValueError):
        return None
    uscita = t.get("credit_debit_indicator") == "DBIT"  # ISO 20022: CRDT entrata, DBIT uscita
    if uscita:
        importo = -abs(importo)
    controparte = ((t.get("creditor") if uscita else t.get("debtor")) or {}).get("name") or ""
    causale = " ".join(str(r) for r in (t.get("remittance_information") or []))
    descrizione = " · ".join(p for p in (controparte.strip(), causale.strip()) if p) or "Movimento della banca"
    return MovimentoGrezzo(giorno, descrizione, importo, str(t.get("entry_reference") or ""))
