"""Modello locale (Ollama, solo su questo PC) per le email d'ordine senza dati schema.org.

Riceve solo il testo pulito dell'email (niente link né immagini) e risponde con un JSON che qui si controlla
campo per campo: una risposta strana non diventa mai un ordine.
"""

import json
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from email.utils import parseaddr
from typing import Any

from portafoglio import rete
from portafoglio.ordini import LUNGHEZZA_ARTICOLO, MASSIMO_ARTICOLI, OrdineGrezzo, _centesimi

INDIRIZZO = "http://127.0.0.1:11434/api/generate"
TOTALE_MASSIMO = 5_000_000  # 50.000 €: oltre, la lettura è quasi certamente sbagliata

Trasporto = Callable[[str, bytes], bytes]

# Niente segnaposti copiabili nell'esempio: il modello tende a ricopiarli (visto nella prova vera del 26/10).
_ISTRUZIONI = (
    "Leggi questa email di un negozio online. Se è la conferma di un ordine o la ricevuta di un acquisto, rispondi SOLO "
    'con un JSON con queste chiavi: "ordine" (true), "negozio" (come si chiama chi vende, preso dall\'email o dal mittente), '
    '"data" (giorno dell\'ordine, formato AAAA-MM-GG), "totale" (totale pagato, numero con il punto decimale), '
    '"valuta" (codice di tre lettere, di solito EUR), "articoli" (elenco dei nomi brevi degli articoli). '
    'Se non è un ordine (pubblicità, spedizione senza importo, newsletter) rispondi {"ordine": false}. '
    "Non inventare niente: usa solo quello che c'è nell'email."
)
_GENERICI = {"", "nome del negozio", "negozio", "nome", "store", "shop", "unknown", "sconosciuto", "n/a"}


def negozio_dal_mittente(mittente: str) -> str:
    """ "Amazon Prova <a@b.example>" -> "Amazon Prova"; senza nome, il dominio: "a@shop.amazon.it" -> "amazon"."""
    nome, indirizzo = parseaddr(mittente)
    if nome.strip():
        return nome.strip()[:LUNGHEZZA_ARTICOLO]
    parti = indirizzo.rsplit("@", 1)[-1].split(".") if "@" in indirizzo else []
    return parti[-2][:LUNGHEZZA_ARTICOLO] if len(parti) >= 2 else ""


def modello() -> str:
    return os.environ.get("PORTAFOGLIO_MODELLO") or "qwen2.5:7b-instruct"


def _http(url: str, corpo: bytes) -> bytes:
    if not url.startswith("http://127.0.0.1:"):
        raise OSError("Il modello si usa solo su questo PC.")
    richiesta = urllib.request.Request(url, data=corpo, headers={"Content-Type": "application/json"}, method="POST")
    with rete.apri(richiesta, timeout=180) as risposta:  # modello locale (può essere lento); un redirect è un errore
        return risposta.read(1_000_000)


def _valida(dati: Any, data_email: str, mittente: str = "") -> OrdineGrezzo | None:
    if not isinstance(dati, dict) or dati.get("ordine") is not True:
        return None
    negozio = dati.get("negozio")
    articoli = dati.get("articoli", [])
    if not isinstance(negozio, str) or negozio.strip().casefold() in _GENERICI:
        negozio = negozio_dal_mittente(mittente)
    if not negozio.strip() or not isinstance(articoli, list):
        return None
    try:
        giorno = date.fromisoformat(str(dati.get("data"))[:10])
        riferimento = date.fromisoformat(data_email)
    except ValueError:
        return None
    if not riferimento - timedelta(days=60) <= giorno <= riferimento + timedelta(days=1):
        return None  # un ordine non è di molto prima della sua email, né dopo
    totale = _centesimi(dati.get("totale"))
    if totale is None or totale > TOTALE_MASSIMO:
        return None
    nomi = [str(a).strip()[:LUNGHEZZA_ARTICOLO] for a in articoli if isinstance(a, (str, int, float)) and str(a).strip()]
    valuta = str(dati.get("valuta") or "EUR").upper()[:3]
    return OrdineGrezzo(negozio.strip()[:LUNGHEZZA_ARTICOLO], giorno.isoformat(), totale, nomi[:MASSIMO_ARTICOLI], valuta)


def estrai_con_modello(testo: str, data_email: str, mittente: str = "", trasporto: Trasporto = _http) -> OrdineGrezzo | None:
    """L'ordine letto dal modello locale; None se non è un ordine, se la risposta non convince o se Ollama è spento."""
    richiesta = {
        "model": modello(),
        "prompt": f"{_ISTRUZIONI}\n\nMittente: {mittente[:200]}\nData dell'email: {data_email}\n\nEMAIL:\n{testo}",
        "format": "json",
        "stream": False,
        "options": {"temperature": 0},
    }
    try:
        risposta = json.loads(trasporto(INDIRIZZO, json.dumps(richiesta).encode()))
        dati = json.loads(risposta.get("response", ""))
    except (OSError, urllib.error.URLError, ValueError, AttributeError):
        return None
    return _valida(dati, data_email, mittente)
